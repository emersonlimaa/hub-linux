from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field, fields
from pathlib import Path

from mylinux.phone.device import NAMESPACE, PhoneError, component, installed_package, usb_device

SERVICE = "automation.HandsService"
ACTION = f"{NAMESPACE}.HANDS"
REPLY = re.compile(r'Broadcast completed: result=(-?\d+)(?:, data="([^"]*)")?')
STARTUP_ATTEMPTS = 10
STARTUP_PAUSE_S = 0.5
TAP_ATTEMPTS = 2
TAP_RETRY_PAUSE_S = 0.8
LAUNCHER_CATEGORY = "android.intent.category.LAUNCHER"
PACKAGE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
START_FAILED = re.compile(r"^(Error|Exception|Security exception)", re.M)
BUTTON_NAMES = {"back": "Voltar", "home": "Início"}
NODE_WIRE_FIELDS = {
    "t": "text", "d": "description", "h": "hint", "id": "resource_id", "c": "class_name", "pkg": "package",
    "b": "bounds", "k": "clickable", "e": "editable", "s": "scrollable", "sel": "selected", "chk": "checked",
    "f": "focused", "on": "enabled",
}
NOT_ANSWERING = "o serviço de acessibilidade do MyLinux não respondeu (ele está ligado no celular?)"


class HandsError(PhoneError):
    pass


class NoReply(HandsError):
    pass


@dataclass
class Node:
    text: str = ""
    description: str = ""
    hint: str = ""
    resource_id: str = ""
    class_name: str = ""
    package: str = ""
    bounds: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    clickable: bool = False
    editable: bool = False
    scrollable: bool = False
    selected: bool = False
    checked: bool = False
    focused: bool = False
    enabled: bool = True

    @classmethod
    def from_wire(cls, data: dict) -> "Node":
        return cls(**{NODE_WIRE_FIELDS[k]: v for k, v in data.items() if k in NODE_WIRE_FIELDS})

    @property
    def center(self) -> tuple[int, int]:
        return (self.bounds[0] + self.bounds[2]) // 2, (self.bounds[1] + self.bounds[3]) // 2

    def __str__(self) -> str:
        parts = [f"{self.class_name[:14]:14}", "C" if self.clickable else " ", "E" if self.editable else " ",
                 str(self.bounds)]
        for label, value in (("t", self.text), ("d", self.description), ("h", self.hint), ("id", self.resource_id)):
            if value:
                parts.append(f"{label}={value[:60]!r}")
        return " ".join(parts)


def _matches(pattern: str | None, value: str) -> bool:
    return pattern is None or re.search(pattern, value or "", re.I) is not None


@dataclass(frozen=True)
class Target:
    text: str | None = None
    desc: str | None = None
    any_text: str | None = None
    resource_id: str | None = None
    hint: str | None = None
    editable: bool = False

    def matches(self, node: Node) -> bool:
        return (_matches(self.text, node.text) and _matches(self.desc, node.description)
                and _matches(self.resource_id, node.resource_id) and _matches(self.hint, node.hint)
                and (self.any_text is None or _matches(self.any_text, node.text)
                     or _matches(self.any_text, node.description))
                and (not self.editable or node.editable))

    def wire(self) -> dict:
        values = {"text": self.text, "desc": self.desc, "anyText": self.any_text, "id": self.resource_id,
                  "hint": self.hint, "editable": self.editable}
        return {k: v for k, v in values.items() if v}

    def __str__(self) -> str:
        return ", ".join(f"{f.name}={getattr(self, f.name)!r}" for f in fields(self) if getattr(self, f.name))


class Hands:
    def __init__(self, serial: str, run=subprocess.run, sleep=time.sleep, package: str = NAMESPACE) -> None:
        self.serial = serial
        self.run = run
        self.sleep = sleep
        self.package = package
        self.service = component(package, SERVICE)

    def adb(self, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
        return self.run(["adb", "-s", self.serial, *args], capture_output=True, text=True, timeout=timeout)

    def turn_on(self) -> None:
        current = self.adb("shell", "settings get secure enabled_accessibility_services").stdout.strip()
        services = [s for s in current.split(":") if s and s != "null"]
        if self.service not in services:
            services.append(self.service)
            self.adb("shell", "settings put secure enabled_accessibility_services " + ":".join(services))
            self.adb("shell", "settings put secure accessibility_enabled 1")
        for _ in range(STARTUP_ATTEMPTS):
            try:
                if self.call({"a": "hello"}).get("ok"):
                    return
            except HandsError:
                pass
            self.sleep(STARTUP_PAUSE_S)
        raise HandsError(NOT_ANSWERING + ": instale o app MyLinux no celular")

    def call(self, request: dict, timeout: int = 30) -> dict:
        encoded = base64.b64encode(json.dumps(request, ensure_ascii=False).encode()).decode()
        result = self.adb("shell", f"am broadcast -a {ACTION} -p {self.package} --es b64 {encoded}", timeout=timeout)
        match = REPLY.search(result.stdout or "")
        if not match or match.group(1) != "1" or not match.group(2):
            raise NoReply(NOT_ANSWERING)
        return json.loads(base64.b64decode(match.group(2)).decode())

    def screen(self) -> tuple[str, list[Node]]:
        reply = self.call({"a": "screen"})
        return reply.get("packageName", ""), [Node.from_wire(n) for n in reply.get("nodes", [])]

    def find(self, nodes: list[Node] | None = None, **target) -> list[Node]:
        wanted = Target(**target)
        if nodes is None:
            nodes = self.screen()[1]
        return [n for n in nodes if wanted.matches(n)]

    def wait_for(self, seconds: float = 15, interval: float = 0.8, **target) -> Node:
        deadline = time.monotonic() + seconds
        while True:
            found = self.find(**target)
            if found:
                return found[0]
            if time.monotonic() > deadline:
                raise HandsError(f"não apareceu na tela: {Target(**target)}")
            self.sleep(interval)

    def has(self, **target) -> bool:
        return bool(self.find(**target))

    def tap(self, *, index: int = 0, long: bool = False, gesture: bool = False, **target) -> dict:
        wanted = Target(**target)
        reply = self.call({"a": "tap", "n": index, "long": long, "gesture": gesture, **wanted.wire()})
        if not reply.get("ok"):
            raise HandsError(f"não consegui tocar em {wanted}: {reply.get('error', '')}")
        return reply

    def tap_at(self, x: int, y: int, long: bool = False) -> None:
        for _ in range(TAP_ATTEMPTS):
            if self.call({"a": "tap", "x": x, "y": y, "long": long}).get("ok"):
                return
            self.sleep(TAP_RETRY_PAUSE_S)
        raise HandsError(f"o toque em {x},{y} não foi aceito")

    def type_text(self, value: str, **target) -> dict:
        reply = self.call({"a": "type_text", "value": value, **Target(**target).wire()})
        if not reply.get("ok"):
            raise HandsError(f"não consegui escrever: {reply.get('error', '')}")
        return reply

    def back(self) -> None:
        self._press("back")

    def home(self) -> None:
        self._press("home")

    def _press(self, which: str) -> None:
        if not self.call({"a": "global", "which": which}).get("ok"):
            raise HandsError(f"o celular não aceitou o botão {BUTTON_NAMES[which]}")

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 350) -> None:
        if not self.call({"a": "swipe", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "ms": ms}).get("ok"):
            raise HandsError("o celular não aceitou o deslize")

    def screen_size(self) -> tuple[int, int]:
        nodes = self.screen()[1]
        width = max((node.bounds[2] for node in nodes), default=0)
        height = max((node.bounds[3] for node in nodes), default=0)
        if width <= 0 or height <= 0:
            raise HandsError("não consegui ler a tela do celular (ela está ligada e desbloqueada?)")
        return width, height

    def open_app(self, package: str) -> None:
        if not PACKAGE_NAME.match(package):
            raise HandsError(f"nome de pacote inválido: {package}")
        result = self.adb("shell", f"cmd package resolve-activity --brief -c {LAUNCHER_CATEGORY} {package}")
        lines = (result.stdout or "").strip().splitlines()
        activity = lines[-1] if lines else ""
        if "/" not in activity:
            raise HandsError(f"o app {package} não está instalado no celular (ou não abre pela tela inicial)")
        started = self.adb("shell", f"am start -n {activity} -a android.intent.action.MAIN -c {LAUNCHER_CATEGORY}")
        if started.returncode != 0 or START_FAILED.search((started.stdout or "") + (started.stderr or "")):
            raise HandsError(f"o celular não abriu o app {package}")

    def wake(self) -> None:
        self.adb("shell", "input keyevent KEYCODE_WAKEUP")

    def screenshot(self, target: Path) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        result = self.run(["adb", "-s", self.serial, "exec-out", "screencap", "-p"], capture_output=True, timeout=30)
        target.write_bytes(result.stdout)
        return target


def connect(run=subprocess.run) -> Hands:
    serial = usb_device(run).serial
    return Hands(serial, run, package=installed_package(serial, run) or NAMESPACE)


def _print_screen(hands: Hands) -> None:
    package, nodes = hands.screen()
    print("app:", package)
    for node in nodes:
        if node.text or node.description or node.hint or node.editable:
            print(node)


COMMANDS = {
    "turn-on": lambda hands, args: hands.turn_on() or print("ligado"),
    "screen": lambda hands, args: _print_screen(hands),
    "tap": lambda hands, args: print(hands.tap(any_text=args[0], index=int(args[1]) if len(args) > 1 else 0)),
    "tap-at": lambda hands, args: hands.tap_at(int(args[0]), int(args[1])),
    "type": lambda hands, args: print(hands.type_text(args[0])),
    "back": lambda hands, args: hands.back(),
    "home": lambda hands, args: hands.home(),
    "swipe": lambda hands, args: hands.swipe(*map(int, args[:4])),
}


def main(argv: list[str]) -> int:
    command = argv[0] if argv else "screen"
    if command not in COMMANDS:
        print(f"comandos: {', '.join(COMMANDS)}", file=sys.stderr)
        return 2
    COMMANDS[command](connect(), argv[1:])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
