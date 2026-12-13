from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

try:
    gi.require_version("GioUnix", "2.0")
    from gi.repository import GioUnix  # noqa: E402

    DesktopAppInfo = GioUnix.DesktopAppInfo
except (ImportError, ValueError):
    DesktopAppInfo = Gio.DesktopAppInfo

from mylinux.paths import DATA_DIR  # noqa: E402
from mylinux.routines.model import PLACES, POWER, Item, Routine, SmarthomeAction, smarthome_parts  # noqa: E402
from mylinux.smarthome.providers.base import (  # noqa: E402
    BRIGHTNESS,
    COLOR,
    LIGHT,
    MODE,
    TEMPERATURE,
    TURN_OFF,
    TURN_ON,
    WHITE,
)

ACTIVE = DATA_DIR / "routine-active.json"
NOTIFICATIONS = "org.gnome.desktop.notifications"
HTTPS_HANDLER = "x-scheme-handler/https"
BUS_NAME = "org.gnome.Shell"
BUS_PATH = "/io/github/emersonlimaa/MyLinux"
BUS_INTERFACE = "io.github.emersonlimaa.MyLinux"
CHROMIUM = ("chrome", "chromium", "brave", "edge", "vivaldi", "opera")
APP_NAME = "MyLinux"
WAIT_SECONDS = 90
HOLD_SECONDS = 12
BROWSER_GAP_SECONDS = 0.6
NEXT_WINDOW_SECONDS = 45
THEN_DELAY_SECONDS = 3.0
BLIND_WAIT_SECONDS = 6
POLL_SECONDS = 0.5
COLOR_STEPS = (COLOR, WHITE, BRIGHTNESS)

_SMARTHOME_QUEUE = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mylinux-routine-smarthome")
_ACTIVE_LOCK = threading.Lock()

PROFILE_DIRS = {
    "google-chrome": "~/.config/google-chrome",
    "com.google.Chrome": "~/.var/app/com.google.Chrome/config/google-chrome",
    "chromium": "~/.config/chromium",
    "brave": "~/.config/BraveSoftware/Brave-Browser",
    "microsoft-edge": "~/.config/microsoft-edge",
    "vivaldi": "~/.config/vivaldi",
}


def smarthome_registry():
    from mylinux.smarthome import shared

    return shared()


def desktop_info(app_id: str):
    if not app_id:
        return None
    try:
        return DesktopAppInfo.new(app_id)
    except TypeError:
        return None


def default_browser_info():
    return Gio.AppInfo.get_default_for_type(HTTPS_HANDLER, False)


def default_browser_id() -> str:
    default = default_browser_info()
    return default.get_id() if default else ""


def strip_field_codes(commandline: str) -> list[str]:
    return [a for a in shlex.split(commandline) if not re.fullmatch(r"%[a-zA-Z]|@@u?", a)]


def is_chromium(desktop_id: str) -> bool:
    return any(name in desktop_id.lower() for name in CHROMIUM)


def browser_commands(item: Item, desktop_id: str, base: list[str]) -> list[list[str]]:
    chromium = is_chromium(desktop_id)
    profile = [f"--profile-directory={item.profile}"] if item.profile and chromium else []
    if item.as_app and chromium and item.urls:
        return [[*base, *profile, f"--app={url}"] for url in item.urls]
    return [[*base, *profile, "--new-window", *item.urls]]


def _profile_cache(desktop_id: str) -> dict:
    folder = next((path for key, path in PROFILE_DIRS.items() if key in desktop_id), None)
    if folder is None:
        return {}
    try:
        state = json.loads((Path(folder).expanduser() / "Local State").read_text(encoding="utf-8"))
        return state["profile"]["info_cache"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def browser_profiles(desktop_id: str) -> list[tuple[str, str]]:
    profiles = []
    for directory, info in _profile_cache(desktop_id).items():
        name = str(info.get("name") or directory)
        account = str(info.get("user_name") or "")
        profiles.append((directory, f"{name} ({account})" if account and account != name else name))
    return sorted(profiles, key=lambda p: (p[0] != "Default", p[0]))


def scope_name(app_id: str, pid: int) -> str:
    escaped = "".join(
        ch if ch.isascii() and (ch.isalnum() or ch in ":_.") else "".join(f"\\x{b:02x}" for b in ch.encode())
        for ch in app_id.removesuffix(".desktop")
    )
    return f"app-gnome-{escaped}-{pid}.scope"


def installed_apps() -> list:
    apps = [a for a in Gio.AppInfo.get_all() if a.should_show() and not (a.get_id() or "").startswith("mylinux-routine-")]
    return sorted(apps, key=lambda a: a.get_name().lower())


def browsers() -> list[tuple[str, str]]:
    default = default_browser_info()
    choices = [("", f"Padrão do sistema ({default.get_name()})" if default else "Padrão do sistema")]
    seen = set()
    for info in Gio.AppInfo.get_all_for_type(HTTPS_HANDLER):
        app_id = info.get_id() or ""
        if app_id and app_id not in seen and info.should_show():
            seen.add(app_id)
            choices.append((app_id, info.get_name()))
    return choices


def app_name(app_id: str) -> str:
    info = desktop_info(app_id)
    return info.get_name() if info else app_id.removesuffix(".desktop")


def _describe_item(item: Item) -> str:
    if item.kind == "app":
        folder = Path(item.open).name if item.open else ""
        return f"{app_name(item.app)} ({folder})" if folder else app_name(item.app)
    if item.kind == "sites":
        browser = app_name(item.browser) if item.browser else "Navegador"
        if item.urls:
            return f"{browser} ({len(item.urls)} {'site' if len(item.urls) == 1 else 'sites'})"
        return f"{browser} ({item.profile})" if item.profile else browser
    return "comando"


def describe(routine: Routine) -> str:
    opened = ", ".join(_describe_item(item) for item in routine.items)
    extras = smarthome_parts(routine)
    if routine.dnd:
        extras.append("não perturbe")
    if routine.power:
        extras.append(POWER[routine.power])
    return " · ".join([opened or "Nada ainda", *extras])


def app_window_class(url: str, desktop_id: str) -> str:
    from mylinux.webapps.model import window_class

    return window_class(url, desktop_id.removesuffix(".desktop"))


@dataclass
class Plan:
    slots: list[dict] = field(default_factory=list)
    apps: list[str] = field(default_factory=list)
    queue: list[Item] = field(default_factory=list)
    spawns: list[tuple[str, list[str]]] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _slot(item: Item, **match) -> dict:
    slot = {**match, "rect": PLACES[item.place][1]}
    if item.monitor:
        slot["monitor"] = item.monitor
    return slot


def _plan_folder(item: Item, windows: list[dict] | None, out: Plan) -> None:
    folder = Path(item.open).expanduser().name.lower()
    already_open = windows is not None and any(
        w.get("app") == item.app and folder in (w.get("title") or "").lower() for w in windows
    )
    if not already_open:
        out.queue.append(item)
    if not item.has_place():
        return
    if already_open:
        out.slots.append(_slot(item, app=item.app, title=folder))
    elif item.then:
        out.slots.append(_slot(item, app=item.app, new=True, focus=True))
    else:
        out.slots.append(_slot(item, app=item.app, new=True))


def _plan_app(item: Item, windows: list[dict] | None, system: System, out: Plan) -> None:
    if not system.has_app(item.app):
        out.problems.append(f"O app {item.app} não está instalado")
        return
    if item.open:
        _plan_folder(item, windows, out)
        return
    running = windows is not None and any(w.get("app") == item.app for w in windows)
    if not running:
        out.apps.append(item.app)
    if item.has_place():
        out.slots.append(_slot(item, app=item.app))


def _plan_sites(item: Item, system: System, out: Plan) -> None:
    browser = system.browser(item.browser)
    if browser is None:
        out.problems.append("Nenhum navegador para abrir os sites")
        return
    desktop_id, base = browser
    commands = browser_commands(item, desktop_id, base)
    out.spawns.extend((desktop_id, argv) for argv in commands)
    if not item.has_place():
        return
    if item.as_app and is_chromium(desktop_id):
        out.slots.extend(_slot(item, wm_class=app_window_class(url, desktop_id)) for url in item.urls)
    else:
        out.slots.extend(_slot(item, app=desktop_id, new=True) for _ in commands)


def plan(routine: Routine, system: System) -> Plan:
    out = Plan()
    windows = system.windows()
    for item in routine.items:
        if item.kind == "app":
            _plan_app(item, windows, system, out)
        elif item.kind == "sites":
            _plan_sites(item, system, out)
        elif item.kind == "command" and item.command.strip():
            out.commands.append(item.command)
    return out


def _apply_extras(routine: Routine, system: System) -> tuple[dict, list[str]]:
    restore: dict = {}
    problems = []
    if routine.dnd:
        restore["dnd"] = system.get_dnd()
        system.set_dnd(True)
    if routine.power:
        current = system.get_power()
        if current is None:
            problems.append("O perfil de energia não pode ser mudado neste PC")
        else:
            restore["power"] = current
            system.set_power(routine.power)
    return restore, problems


def _open_now(steps: Plan, system: System) -> list[str]:
    problems = []
    if steps.slots and not system.arrange({"wait": WAIT_SECONDS, "hold": HOLD_SECONDS, "windows": steps.slots}):
        problems.append("As janelas não foram arrumadas: a extensão do MyLinux está desligada")
    for app in steps.apps:
        if not system.launch_app(app):
            problems.append(f"Não consegui abrir {app}")
    for index, (desktop_id, argv) in enumerate(steps.spawns):
        if index:
            system.sleep(BROWSER_GAP_SECONDS)
        if not system.spawn(argv, desktop_id):
            problems.append(f"Não consegui abrir {argv[0]}")
    for command in steps.commands:
        if not system.shell(command):
            problems.append(f"O comando não rodou: {command}")
    return problems


def start(routine: Routine, system: System | None = None, background: bool = True) -> list[str]:
    system = system or System()
    previous = read_active()
    if previous:
        _restore_extras(previous, system, background)
    restore, problems = _apply_extras(routine, system)
    steps = plan(routine, system)
    problems.extend(steps.problems)
    problems.extend(_open_now(steps, system))

    started = time.time()
    with _ACTIVE_LOCK:
        write_active({"routine": routine.id, "name": routine.name, "started": started, "restore": restore})
    system.flush()
    if routine.smarthome:
        _queue_smarthome(background, _apply_smarthome, routine, started, system)
    if steps.queue:
        problems.extend(_open_folders(routine.name, steps.queue, system, background))
    return problems


def _open_folders(name: str, items: list[Item], system: System, background: bool) -> list[str]:
    if not background:
        return open_in_order(items, system)
    threading.Thread(target=_open_and_report, args=(name, items, system), daemon=False).start()
    return []


def _open_and_report(name: str, items: list[Item], system: System) -> None:
    try:
        problems = open_in_order(items, system)
    except Exception as exc:
        problems = [f"Erro abrindo as pastas: {exc}"]
    for problem in problems:
        print(f"aviso: {problem}", file=sys.stderr, flush=True)
    if problems:
        system.notify(name, "\n".join(problems))


def open_in_order(items: list[Item], system: System) -> list[str]:
    problems = []
    for item in items:
        before = system.window_count(item.app)
        uri = Gio.File.new_for_path(str(Path(item.open).expanduser())).get_uri()
        if not system.launch_app(item.app, [uri]):
            problems.append(f"Não consegui abrir {item.open}")
            continue
        system.wait_new_window(item.app, before, NEXT_WINDOW_SECONDS)
        if item.then:
            system.sleep(THEN_DELAY_SECONDS)
            if not system.open_uri(item.then):
                problems.append(f"Não consegui abrir {item.then}")
        system.flush()
    return problems


def stop(system: System | None = None, background: bool = True) -> str | None:
    with _ACTIVE_LOCK:
        state = read_active()
        if state is None:
            return None
        ACTIVE.unlink(missing_ok=True)
    _restore_extras(state, system or System(), background)
    return state.get("name") or state.get("routine")


def _restore_extras(state: dict, system: System, background: bool = True) -> None:
    restore = state.get("restore") or {}
    if isinstance(restore.get("dnd"), bool):
        system.set_dnd(restore["dnd"])
    if isinstance(restore.get("power"), str) and restore["power"]:
        system.set_power(restore["power"])
    if isinstance(restore.get("smarthome"), dict) and restore["smarthome"]:
        _queue_smarthome(background, _restore_smarthome, state.get("name") or "", restore["smarthome"], system)


def _queue_smarthome(background: bool, work, *args) -> None:
    if background:
        _SMARTHOME_QUEUE.submit(_guarded, work, *args)
    else:
        _guarded(work, *args)


def wait_smarthome() -> None:
    _SMARTHOME_QUEUE.submit(lambda: None).result()


def _guarded(work, *args) -> None:
    try:
        work(*args)
    except Exception as exc:
        print(f"aviso: casa: {exc}", file=sys.stderr, flush=True)


def touched(action: SmarthomeAction) -> list[str]:
    if not action.turn_on:
        return ["on"]
    out = ["on"]
    if action.color or action.white:
        out.append("color")
    if action.brightness is not None:
        out.append("brightness")
    out.extend(f"mode:{instance}" for instance in action.modes)
    if action.temperature is not None:
        out.append("temperature")
    return out


def _restore_settings(before: dict) -> list[tuple[str, object]]:
    changed = set(before.get("touched") or [])
    settings: list[tuple[str, object]] = []
    if "color" in changed:
        if before.get("color"):
            settings.append((COLOR, before["color"]))
        elif before.get("white"):
            settings.append((WHITE, before["white"]))
    if "brightness" in changed and before.get("brightness"):
        settings.append((BRIGHTNESS, before["brightness"]))
    for instance, value in (before.get("modes") or {}).items():
        if f"mode:{instance}" in changed and value:
            settings.append((MODE, value))
    if "temperature" in changed and before.get("temperature") is not None:
        settings.append((TEMPERATURE, before["temperature"]))
    return settings


def restore_steps(before: dict) -> list[tuple[str, object]]:
    settings = _restore_settings(before)
    if before.get("on"):
        return [(TURN_ON, None), *settings]
    light_settings = [s for s in settings if s[0] in COLOR_STEPS] if before.get("type") == LIGHT else []
    return [*light_settings, (TURN_OFF, None)]


def _send_steps(system: System, ident: str, name: str, steps: list[tuple[str, object]]) -> str | None:
    for action, value in steps:
        try:
            system.smarthome_control(ident, action, value)
        except Exception as exc:
            return f"{name}: {exc}"
    return None


def _snapshot_id(action: SmarthomeAction, snapshot: dict[str, dict]) -> str | None:
    if action.id in snapshot:
        return action.id
    return next((ident for ident, device in snapshot.items() if device.get("name") == action.name), None)


def _keep_snapshot(routine_id: str, started: float, snapshot: dict[str, dict]) -> bool:
    with _ACTIVE_LOCK:
        state = read_active()
        if not state or state.get("routine") != routine_id or state.get("started") != started:
            return False
        state.setdefault("restore", {})["smarthome"] = {i: d for i, d in snapshot.items() if d.get("touched")}
        write_active(state)
    return True


def _apply_smarthome(routine: Routine, started: float, system: System) -> None:
    try:
        before = system.smarthome_snapshot([(a.id, a.name) for a in routine.smarthome])
    except Exception as exc:
        system.notify(routine.name, f"Luzes e ar ficaram como estavam: {exc}")
        return
    targets = [(action, _snapshot_id(action, before)) for action in routine.smarthome]
    for action, ident in targets:
        if ident is not None:
            before[ident]["touched"] = touched(action)
    if not _keep_snapshot(routine.id, started, before):
        return
    problems = []
    for action, ident in targets:
        if ident is None:
            problems.append(f"{action.name}: não respondeu ou não existe mais")
            continue
        problem = _send_steps(system, ident, action.name, action.steps())
        if problem:
            problems.append(problem)
    if problems:
        system.notify(routine.name, "\n".join(problems))


def _restore_smarthome(name: str, snapshot: dict, system: System) -> None:
    problems = []
    for ident, before in snapshot.items():
        if not isinstance(before, dict):
            continue
        problem = _send_steps(system, ident, before.get("name") or ident, restore_steps(before))
        if problem:
            problems.append(problem)
    if problems:
        system.notify(name or "Rotina", "Não voltou como estava:\n" + "\n".join(problems))


def read_active() -> dict | None:
    try:
        state = json.loads(ACTIVE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return state if isinstance(state, dict) and state.get("routine") else None


def write_active(state: dict) -> None:
    ACTIVE.parent.mkdir(parents=True, exist_ok=True)
    ACTIVE.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")


def _start_new_session(*_args) -> None:
    os.setsid()


class System:
    def __init__(self) -> None:
        self._bus = None

    def bus(self) -> Gio.DBusConnection:
        if self._bus is None:
            self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return self._bus

    def _call_extension(self, method: str, argument: str | None = None, timeout: int = 5000):
        try:
            reply = self.bus().call_sync(
                BUS_NAME,
                BUS_PATH,
                BUS_INTERFACE,
                method,
                GLib.Variant("(s)", (argument,)) if argument is not None else None,
                GLib.VariantType.new("(s)"),
                Gio.DBusCallFlags.NO_AUTO_START,
                timeout,
                None,
            )
            return json.loads(reply.unpack()[0])
        except (GLib.Error, ValueError, TypeError):
            return None

    def windows(self) -> list[dict] | None:
        listed = self._call_extension("ListWindows")
        if not isinstance(listed, dict):
            return None
        return listed.get("windows", [])

    def window_count(self, app_id: str) -> int | None:
        windows = self.windows()
        return None if windows is None else sum(1 for w in windows if w.get("app") == app_id)

    def wait_new_window(self, app_id: str, before: int | None, timeout: float) -> bool:
        if before is None:
            time.sleep(BLIND_WAIT_SECONDS)
            return False
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            count = self.window_count(app_id)
            if count is not None and count > before:
                return True
            time.sleep(POLL_SECONDS)
        return False

    def open_uri(self, uri: str) -> bool:
        try:
            return Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error:
            return False

    def arrange(self, spec: dict) -> bool:
        return self._call_extension("ArrangeWindows", json.dumps(spec)) is not None

    def has_app(self, desktop_id: str) -> bool:
        return desktop_info(desktop_id) is not None

    def launch_app(self, desktop_id: str, uris: list[str] | None = None) -> bool:
        info = desktop_info(desktop_id)
        if info is None:
            return False
        devnull = os.open(os.devnull, os.O_RDWR)
        try:
            return info.launch_uris_as_manager_with_fds(
                uris or [], None, GLib.SpawnFlags.SEARCH_PATH, _start_new_session, None,
                lambda _info, pid, *_: self._move_to_scope(desktop_id, pid), None, devnull, devnull, devnull,
            )
        except GLib.Error:
            return False
        finally:
            os.close(devnull)

    def _move_to_scope(self, app_id: str, pid: int) -> None:
        properties = [("PIDs", GLib.Variant("au", [pid])), ("CollectMode", GLib.Variant("s", "inactive-or-failed"))]
        try:
            self.bus().call_sync(
                "org.freedesktop.systemd1",
                "/org/freedesktop/systemd1",
                "org.freedesktop.systemd1.Manager",
                "StartTransientUnit",
                GLib.Variant("(ssa(sv)a(sa(sv)))", (scope_name(app_id, pid), "fail", properties, [])),
                None,
                Gio.DBusCallFlags.NONE,
                3000,
                None,
            )
        except GLib.Error:
            pass

    def browser(self, desktop_id: str) -> tuple[str, list[str]] | None:
        info = desktop_info(desktop_id) or default_browser_info()
        if info is None or not info.get_commandline():
            return None
        return info.get_id(), strip_field_codes(info.get_commandline())

    def spawn(self, argv: list[str], app_id: str = "mylinux-command") -> bool:
        try:
            child = subprocess.Popen(
                argv, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
        except OSError:
            return False
        self._move_to_scope(app_id, child.pid)
        return True

    def shell(self, command: str) -> bool:
        return self.spawn(["sh", "-c", command])

    def get_dnd(self) -> bool:
        settings = self._notifications()
        return bool(settings and not settings.get_boolean("show-banners"))

    def set_dnd(self, on: bool) -> None:
        settings = self._notifications()
        if settings is not None:
            settings.set_boolean("show-banners", not on)
            Gio.Settings.sync()

    def _notifications(self) -> Gio.Settings | None:
        source = Gio.SettingsSchemaSource.get_default()
        if source is None or source.lookup(NOTIFICATIONS, True) is None:
            return None
        return Gio.Settings.new(NOTIFICATIONS)

    def get_power(self) -> str | None:
        try:
            out = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return None
        profile = out.stdout.strip()
        return profile if out.returncode == 0 and profile else None

    def set_power(self, profile: str) -> None:
        try:
            subprocess.run(["powerprofilesctl", "set", profile], capture_output=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def notify(self, title: str, body: str) -> None:
        if sys.stderr.isatty():
            return
        try:
            subprocess.run(["notify-send", "-a", APP_NAME, title, body], timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def smarthome_snapshot(self, targets: list[tuple[str, str]]) -> dict[str, dict]:
        registry = smarthome_registry()
        if not registry.is_linked():
            raise RuntimeError("nenhuma casa conectada no MyLinux (página Casa)")
        return registry.snapshot(targets)

    def smarthome_control(self, ident: str, action: str, value=None) -> None:
        smarthome_registry().control(ident, action, value)

    def flush(self) -> None:
        try:
            self.bus().flush_sync(None)
        except GLib.Error:
            pass
