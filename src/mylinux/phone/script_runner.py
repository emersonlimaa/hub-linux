from __future__ import annotations

import fcntl
import re
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from mylinux.paths import CACHE_DIR
from mylinux.phone.control import Hands, HandsError, NoReply
from mylinux.phone.device import PhoneError, installed_package, usb_device
from mylinux.phone.scripts import (TAP_TARGETS, WAIT_TYPES, Script, ScriptError, parse, seconds_text, steps_text,
                                   summary, target_text)

LOCK_FILE = CACHE_DIR / "phone-script.lock"
TAP_PATIENCE_S = 5
POLL_S = 0.8
SETTLE_S = 0.6
HELLO_TIMEOUT_S = 10
SWIPE_NEAR = 0.2
SWIPE_FAR = 0.8
SWIPE_TOP = 0.25
SWIPE_BOTTOM = 0.75
TARGET_ARGUMENTS = {"text": "text", "description": "desc", "resource_id": "resource_id"}
SERVICE_OFF = ("as Mãos do MyLinux não responderam: no app do celular, abra Acesso › Mãos do MyLinux › Ligar "
               "e deixe a tela desbloqueada")


class _Cancelled(Exception):
    pass


def swipe_points(direction: str, width: int, height: int) -> tuple[int, int, int, int]:
    middle_x, middle_y = width // 2, height // 2
    near, far = round(width * SWIPE_NEAR), round(width * SWIPE_FAR)
    top, bottom = round(height * SWIPE_TOP), round(height * SWIPE_BOTTOM)
    return {
        "up": (middle_x, bottom, middle_x, top),
        "down": (middle_x, top, middle_x, bottom),
        "left": (far, middle_y, near, middle_y),
        "right": (near, middle_y, far, middle_y),
    }[direction]


def literal(text: str) -> str:
    return re.escape(text)


def ready_hands(run=subprocess.run) -> Hands:
    try:
        device = usb_device(run)
        package = installed_package(device.serial, run)
    except OSError:
        raise ScriptError("o adb não está instalado (sudo apt install adb)") from None
    except subprocess.SubprocessError:
        raise ScriptError("o celular não respondeu pelo cabo") from None
    if package is None:
        raise ScriptError("o app MyLinux não está instalado no celular")
    hands = Hands(device.serial, run, package=package)
    try:
        hands.call({"a": "hello"}, timeout=HELLO_TIMEOUT_S)
    except (HandsError, subprocess.SubprocessError):
        raise ScriptError(SERVICE_OFF) from None
    return hands


@contextmanager
def exclusive() -> Iterator[None]:
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ScriptError("já tem um roteiro rodando no celular: espere ele terminar ou pare ele") from None
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


@dataclass(frozen=True)
class Outcome:
    total: int
    done: int
    error: str = ""
    cancelled: bool = False
    step: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and not self.cancelled

    def message(self, name: str) -> str:
        if self.cancelled:
            return f"“{name}” parado no passo {self.done + 1} de {self.total}"
        if self.error:
            return f"“{name}” parou no passo {self.done + 1} ({self.step}): {self.error}"
        return f"“{name}” terminou: {steps_text(self.total)}"


def _reason(exc: Exception) -> str:
    if isinstance(exc, subprocess.TimeoutExpired):
        return "o celular demorou demais para responder"
    if isinstance(exc, (OSError, subprocess.SubprocessError)):
        return "o adb parou de responder"
    if isinstance(exc, ValueError):
        return "o celular mandou uma resposta que não deu para ler"
    return str(exc)


class Runner:
    def __init__(self, connect: Callable[[], Hands] | None = None,
                 on_step: Callable[[int, int, dict], None] | None = None,
                 sleep: Callable[[float], None] | None = None, clock: Callable[[], float] = time.monotonic) -> None:
        self._connect = connect or ready_hands
        self._on_step = on_step
        self._sleep = sleep
        self._clock = clock
        self._stop = threading.Event()
        self._actions: dict[str, Callable[[Hands, dict], None]] = {
            "open_app": lambda hands, step: hands.open_app(step["package"]),
            "tap": self._tap,
            "type_text": lambda hands, step: hands.type_text(step["text"]),
            "wait": lambda _hands, step: self._pause(step["seconds"]),
            "wait_for": self._wait_for,
            "swipe": lambda hands, step: hands.swipe(*swipe_points(step["direction"], *hands.screen_size())),
            "back": lambda hands, _step: hands.back(),
            "home": lambda hands, _step: hands.home(),
        }

    def cancel(self) -> None:
        self._stop.set()

    def run(self, script: Script) -> Outcome:
        steps = parse(script.to_dict()).steps
        with exclusive():
            hands = self._connect()
            return self._run_steps(hands, steps)

    def _run_steps(self, hands: Hands, steps: list[dict]) -> Outcome:
        total = len(steps)
        for done, step in enumerate(steps):
            if self._stop.is_set():
                return Outcome(total, done, cancelled=True)
            if self._on_step is not None:
                self._on_step(done + 1, total, step)
            try:
                self._actions[step["type"]](hands, step)
            except _Cancelled:
                return Outcome(total, done, cancelled=True)
            except (PhoneError, OSError, subprocess.SubprocessError, ValueError) as exc:
                return Outcome(total, done, error=_reason(exc), step=summary(step))
            if step["type"] not in WAIT_TYPES and done + 1 < total:
                self._rest(SETTLE_S)
        return Outcome(total, total)

    def _rest(self, seconds: float) -> bool:
        if self._sleep is None:
            return self._stop.wait(seconds)
        self._sleep(seconds)
        return self._stop.is_set()

    def _pause(self, seconds: float) -> None:
        if self._rest(seconds):
            raise _Cancelled

    def _until(self, seconds: float, attempt: Callable[[], None]) -> None:
        deadline = self._clock() + seconds
        while True:
            try:
                attempt()
                return
            except NoReply:
                raise
            except HandsError:
                if self._clock() >= deadline:
                    raise
            self._pause(POLL_S)

    def _tap(self, hands: Hands, step: dict) -> None:
        key = next(k for k in TAP_TARGETS if k in step)
        target = {TARGET_ARGUMENTS[key]: literal(step[key])}
        try:
            self._until(TAP_PATIENCE_S, lambda: hands.tap(index=step.get("index", 0), **target))
        except NoReply:
            raise
        except HandsError:
            raise HandsError(f"não consegui tocar {target_text(step)} (está na tela?)") from None

    def _wait_for(self, hands: Hands, step: dict) -> None:
        def visible() -> None:
            if not hands.has(any_text=literal(step["text"])):
                raise HandsError(f"“{step['text']}” não apareceu na tela em {seconds_text(step['timeout'])}")

        self._until(step["timeout"], visible)
