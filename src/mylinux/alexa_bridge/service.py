from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from mylinux.alexa_bridge.actions import Actions, failure, failure_reason
from mylinux.alexa_bridge.commands import (
    DIMMER, SOUND, SOUND_TYPES, Command, available_routines, level_to_percent, parse, percent_to_level,
)
from mylinux.alexa_bridge.installer import (
    BRIDGE_DIR, NODE_MIN, PACKAGE, SCRIPT, is_ready, node_binary, prepare, ready_after_copy,
)
from mylinux.alexa_bridge.settings import (
    MATTER_DIR, SETTINGS_FILE, Settings, add, commands, forget, remove, save_commands, set_enabled,
)
from mylinux.paths import CACHE_DIR

__all__ = [
    "PACKAGE", "SETTINGS_FILE", "MATTER_DIR", "STATE_FILE", "Settings", "State", "AlexaBridge", "set_enabled",
    "forget", "commands", "save_commands", "add", "remove", "is_ready", "prepare", "summary", "home_interface",
    "firewall_command", "format_code", "bridge_devices",
]

log = logging.getLogger("mylinux")

STATE_FILE = CACHE_DIR / "alexa_bridge.json"
LOG_FILE = CACHE_DIR / "alexa_bridge.log"
PORT = 5540
RETRY_S = (5, 15, 60)
WATCH_EVERY_S = 2
AMAZON = 0x1217
DEFAULT_LEVEL_PERCENT = 50

READY = "ready"
COMMISSIONING = "commissioning"
COMMAND = "command"
LEVEL = "level"
ERROR = "error"

NOT_PREPARED = "A ponte não está preparada: na página PC na Alexa, clique em Preparar."
SERVICE_DOWN = "O serviço do MyLinux não está rodando: a ponte abre quando ele voltar."


def format_code(code: str) -> str:
    digits = re.sub(r"\D", "", code or "")
    if len(digits) == 11:
        return f"{digits[:4]}-{digits[4:7]}-{digits[7:]}"
    return digits


def home_interface(run=subprocess.run) -> str | None:
    try:
        out = run(["ip", "-j", "route", "show", "default"], capture_output=True, text=True, timeout=5).stdout
        routes = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    routes = [r for r in routes if r.get("dev")]
    if not routes:
        return None
    return min(routes, key=lambda r: r.get("metric", 0))["dev"]


def firewall_command(interface: str | None, port: int = PORT) -> str:
    device = f"in on {interface} " if interface else ""
    return f"sudo ufw allow {device}to any port {port} proto udp comment 'MyLinux: Alexa'"


@dataclass
class State:
    pid: int = 0
    opening: bool = False
    running: bool = False
    paired: bool = False
    alexa: bool = False
    qr: str = ""
    qr_matrix: list = field(default_factory=list)
    code: str = ""
    fabrics: list = field(default_factory=list)
    muted: bool | None = None
    last: str = ""
    last_at: int = 0
    interface: str = ""
    error: str = ""

    def save(self, path: Path | None = None) -> None:
        target = path or STATE_FILE
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, target)

    @classmethod
    def load(cls, path: Path | None = None) -> State:
        try:
            raw = json.loads((path or STATE_FILE).read_text(encoding="utf-8"))
            return cls(**{k: v for k, v in raw.items() if k in cls.__dataclass_fields__})
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def apply_commissioning(self, event: dict) -> None:
        fabrics = event.get("fabrics") or []
        self.paired = bool(event.get("paired"))
        self.fabrics = fabrics
        self.alexa = any(int(f.get("vendor") or 0) == AMAZON for f in fabrics)
        self.qr = str(event.get("qr") or "")
        self.qr_matrix = list(event.get("qrMatrix") or [])
        self.code = str(event.get("code") or "")


def _alive(pid: int) -> bool:
    return pid > 0 and Path(f"/proc/{pid}").exists()


def summary(settings_path: Path | None = None, state_path: Path | None = None) -> dict:
    settings = Settings.load(settings_path)
    state = State.load(state_path)
    alive = settings.on and _alive(state.pid)
    interface = state.interface or home_interface() or ""
    data = {
        "on": settings.on,
        "ready": is_ready(),
        "opening": alive and state.opening,
        "running": alive and state.running,
        "paired": alive and state.paired,
        "alexa": alive and state.alexa,
        "qr": state.qr if alive else "",
        "qrMatrix": state.qr_matrix if alive else [],
        "code": format_code(state.code) if alive else "",
        "fabrics": len(state.fabrics) if alive else 0,
        "muted": state.muted,
        "last": state.last,
        "lastAt": state.last_at,
        "interface": interface,
        "firewall": firewall_command(interface or None),
        "error": state.error if settings.on else "",
    }
    if settings.on and not alive and not data["error"]:
        data["error"] = SERVICE_DOWN
    return data


def bridge_devices(items: list[Command], on: dict[str, bool], levels: dict[str, int]) -> list[dict]:
    devices = []
    for c in items:
        device = {"id": c.id, "name": c.name, "type": c.info.device, "momentary": c.info.momentary,
                  "on": on.get(c.id, not c.info.momentary)}
        if c.info.device == DIMMER:
            device["level"] = percent_to_level(levels.get(c.id, DEFAULT_LEVEL_PERCENT))
        devices.append(device)
    return devices


def _signature(items: list[Command]) -> tuple:
    return tuple((c.id, c.name, c.type) for c in items)


def _stop_process(proc, timeout: float) -> None:
    try:
        proc.terminate()
        proc.wait(timeout=timeout)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


@dataclass
class AlexaBridge:
    spawn: object = subprocess.Popen
    clock: object = time.monotonic
    actions: object = None
    ready_check: object = None
    node: object = None
    routines: object = None
    threaded: bool = True
    settings_path: Path | None = None
    state_path: Path | None = None
    matter_dir: Path | None = None
    state: State = field(default_factory=State)
    _proc: object = None
    _generation: int | None = None
    _commands: list = field(default_factory=list)
    _failures: int = 0
    _retry_at: float = 0.0
    _sent: dict = field(default_factory=dict)
    _sent_levels: dict = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        if self.actions is None:
            self.actions = Actions()

    def start(self) -> None:
        from gi.repository import GLib

        self._replace_state(State(pid=os.getpid()))
        self.tick()
        GLib.timeout_add(1000, lambda: self.tick() or True)
        GLib.timeout_add_seconds(WATCH_EVERY_S, lambda: self.watch_pc() or True)

    def stop(self) -> None:
        self._close()

    def _command_list(self) -> list[Command]:
        return commands(self.settings_path, self.routines or available_routines)

    def tick(self) -> None:
        settings = Settings.load(self.settings_path)
        if self._generation is None:
            self._generation = settings.generation
        if settings.generation != self._generation:
            self._restart_unpaired(settings.generation)
        if self._proc is not None and not settings.on:
            self._close()
            self._reset_failures()
            self._replace_state(State(pid=os.getpid(), muted=self.state.muted))
            return
        if not settings.on:
            self._clear_error()
            return
        if self._proc is not None and self._commands_changed(settings):
            log.info("pc na alexa: comandos mudaram, abrindo a ponte de novo")
            self._close()
            self._reset_failures()
        if self._proc is None and self._failures <= len(RETRY_S) and self.clock() >= self._retry_at:
            self._open(settings)

    def _restart_unpaired(self, generation: int) -> None:
        self._generation = generation
        self._close()
        shutil.rmtree(self.matter_dir or MATTER_DIR, ignore_errors=True)
        self._reset_failures()
        self._replace_state(State(pid=os.getpid()))

    def _commands_changed(self, settings: Settings) -> bool:
        saved = parse(settings.commands)
        return saved is not None and _signature(saved) != _signature(self._commands)

    def _reset_failures(self) -> None:
        self._failures, self._retry_at = 0, 0.0

    def _clear_error(self) -> None:
        if not (self._failures or self.state.error):
            return
        self._reset_failures()
        with self._lock:
            self.state.error = ""
        self._save()

    def _replace_state(self, state: State) -> None:
        with self._lock:
            self.state = state
        self._save()

    def _argv(self, node, settings: Settings, devices: list[dict], interface: str) -> list[str]:
        from mylinux import __version__

        argv = [
            str(node), str(BRIDGE_DIR / SCRIPT),
            "--data", str(self.matter_dir or MATTER_DIR),
            "--port", str(PORT),
            "--passcode", str(settings.passcode),
            "--discriminator", str(settings.discriminator),
            "--serial", settings.serial,
            "--version", __version__,
            "--devices", json.dumps(devices, ensure_ascii=False),
        ]
        return argv + (["--interface", interface] if interface else [])

    def _open(self, settings: Settings) -> None:
        if not settings.passcode or not settings.serial:
            settings = set_enabled(True, self.settings_path)
        if not (self.ready_check or ready_after_copy)():
            self._fail(NOT_PREPARED, permanent=True)
            return
        node = self.node or node_binary()
        if node is None:
            self._fail(f"Falta o Node {NODE_MIN} ou mais novo.", permanent=True)
            return
        interface = home_interface() or ""
        items = self._command_list()
        on, levels = self.actions.state(items)
        argv = self._argv(node, settings, bridge_devices(items, on, levels), interface)
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(LOG_FILE, "ab") as errors:
                proc = self.spawn(argv, stdout=subprocess.PIPE, stdin=subprocess.PIPE, stderr=errors, text=True,
                                  bufsize=1, cwd=str(BRIDGE_DIR))
        except OSError as exc:
            self._fail(f"não consegui abrir a ponte: {exc}")
            return
        self._proc, self._commands = proc, items
        self._sent, self._sent_levels = dict(on), dict(levels)
        muted = None if SOUND not in on else not on[SOUND]
        with self._lock:
            last, last_at = self.state.last, self.state.last_at
            self.state = State(pid=os.getpid(), opening=True, muted=muted, interface=interface, last=last,
                               last_at=last_at)
        self._save()
        log.info("pc na alexa: ponte aberta (%s, %d aparelhos)", interface or "todas as placas", len(items))
        threading.Thread(target=self._read, args=(proc,), name="mylinux-alexa-bridge", daemon=True).start()

    def _close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None:
            return
        log.info("pc na alexa: ponte fechada")
        _stop_process(proc, timeout=5)

    def _fail(self, message: str, permanent: bool = False) -> None:
        self._failures = len(RETRY_S) + 1 if permanent else self._failures + 1
        if self._failures <= len(RETRY_S):
            self._retry_at = self.clock() + RETRY_S[self._failures - 1]
        self._replace_state(State(pid=os.getpid(), error=message, muted=self.state.muted))
        log.warning("pc na alexa: %s", message)

    def _read(self, proc) -> None:
        error = ""
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("event") == ERROR:
                error = str(event.get("message", ""))
                log.warning("pc na alexa: %s", error)
            else:
                self.on_event(event)
        code = proc.wait()
        if self._proc is proc:
            self._proc = None
            self._fail(error or f"a ponte parou (código {code}); veja {LOG_FILE}")

    def on_event(self, event: dict) -> None:
        kind = event.get("event")
        if kind in (READY, COMMISSIONING):
            self._commissioning(kind, event)
        elif kind == COMMAND:
            self._work(self.run_command, str(event.get("device", "")), bool(event.get("on")))
        elif kind == LEVEL:
            self._work(self.set_level, str(event.get("device", "")), int(event.get("level") or 0))

    def _commissioning(self, kind: str, event: dict) -> None:
        with self._lock:
            if kind == READY:
                self.state.opening, self.state.running, self.state.error = False, True, ""
                self._failures = 0
            self.state.apply_commissioning(event)
        if kind == COMMISSIONING:
            log.info("pc na alexa: %s", "pareado" if event.get("paired") else "sem pareamento")
        self._save()

    def _work(self, function, *args) -> None:
        if self.threaded:
            threading.Thread(target=function, args=args, name="mylinux-alexa-command", daemon=True).start()
        else:
            function(*args)

    def _find(self, command_id: str) -> Command | None:
        return next((c for c in self._commands if c.id == command_id), None)

    def run_command(self, command_id: str, on: bool) -> None:
        command = self._find(command_id)
        if command is None:
            return
        if not command.info.momentary:
            self._sent[command_id] = on
        try:
            outcome = self.actions.run(command, on)
        except Exception as exc:
            log.exception("pc na alexa: %s", command.name)
            outcome = failure(str(exc))
        if outcome is None:
            return
        self._record(command, outcome)
        if command.type in SOUND_TYPES and failure_reason(outcome) is None:
            self.watch_pc()

    def set_level(self, command_id: str, matter_level: int) -> None:
        command = self._find(command_id)
        if command is None:
            return
        percent = level_to_percent(matter_level)
        self._sent_levels[command_id] = percent
        outcome = self.actions.set_level(command, percent)
        if outcome:
            self._record(command, outcome)

    def _record(self, command: Command, outcome: str) -> None:
        reason = failure_reason(outcome)
        with self._lock:
            self.state.error = f"{command.name}: {reason}" if reason is not None else ""
            self.state.last = f"{command.name}: {outcome}"
            self.state.last_at = int(time.time() * 1000)
        log.info("pc na alexa: %s: %s", command.name, outcome)
        self._save()

    def watch_pc(self) -> None:
        if self._proc is None:
            return
        on, levels = self.actions.state(self._commands)
        changed = {i: v for i, v in on.items() if self._sent.get(i) != v}
        changed_levels = {i: v for i, v in levels.items() if self._sent_levels.get(i) != v}
        if changed or changed_levels:
            self._sent.update(changed)
            self._sent_levels.update(changed_levels)
            update: dict = {}
            if changed:
                update["state"] = changed
            if changed_levels:
                update["level"] = {i: percent_to_level(v) for i, v in changed_levels.items()}
            self._send(update)
        if SOUND in on and self.state.muted != (not on[SOUND]):
            with self._lock:
                self.state.muted = not on[SOUND]
            self._save()

    def _send(self, update: dict) -> None:
        proc = self._proc
        if proc is None or proc.stdin is None:
            return
        try:
            proc.stdin.write(json.dumps(update) + "\n")
            proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        with self._lock:
            state = State(**asdict(self.state))
        try:
            state.save(self.state_path)
        except OSError as exc:
            log.warning("pc na alexa: não consegui gravar o estado: %s", exc)
