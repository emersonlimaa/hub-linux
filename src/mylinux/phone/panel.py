from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading

from gi.repository import Gio, GLib

from mylinux.phone.device import NAMESPACE, PhoneError, adb, component, package_in, sections, usb_device
from mylinux.phone.mirror import DESK_ACTIVITY

log = logging.getLogger("mylinux")

BUS_NAME = "io.github.emersonlimaa.MyLinux.Phone"
OBJECT_PATH = "/io/github/emersonlimaa/MyLinux/Phone"
INTERVAL_S = 10
BAR_MODULE = "phone"
ACTIONS = ("volume", "muted", "play", "next", "previous", "brightness", "dnd", "wifi", "bluetooth", "screen",
           "desk", "mirror")
MEDIA_KEYS = {"play": 85, "next": 87, "previous": 88}
MUTE_KEY = 164
MUSIC_STREAM = 3
DEFAULT_MAX_VOLUME = 15
PLAYING = 3
CHARGING_STATES = (2, 5)
TRUE_VALUES = ("1", "true", "on")
SYSTEM_MEDIA_APPS = ("com.android.server", "android")
MIRROR_COMMAND = "scrcpy -s {serial} --new-display"

XML = f"""
<node>
  <interface name="{BUS_NAME}">
    <method name="State">
      <arg type="s" name="json" direction="out"/>
    </method>
    <method name="Control">
      <arg type="s" name="action" direction="in"/>
      <arg type="s" name="value" direction="in"/>
      <arg type="s" name="json" direction="out"/>
    </method>
    <signal name="Changed">
      <arg type="s" name="json"/>
    </signal>
  </interface>
</node>
"""

READ_SCRIPT = ("echo ==battery; dumpsys battery | grep -E 'level|status'; "
               f"echo ==volume; cmd media_session volume --stream {MUSIC_STREAM} --get 2>&1 | tail -1; "
               "echo ==brightness; settings get system screen_brightness; settings get system screen_brightness_mode; "
               "echo ==zen; settings get global zen_mode; "
               "echo ==wifi; settings get global wifi_on; "
               "echo ==bluetooth; settings get global bluetooth_on; "
               "echo ==screen; dumpsys power | grep -E 'mWakefulness='; "
               "echo ==media; dumpsys media_session | grep -E 'package=|state=PlaybackState|description='; "
               "echo ==desk; dumpsys activity activities | grep -m1 -E 'ResumedActivity.*desk.DeskActivity'; "
               f"echo ==packages; pm list packages {NAMESPACE}; true")


def _number(text: str, default: int = 0) -> int:
    match = re.search(r"-?\d+", text or "")
    return int(match[0]) if match else default


def _field(text: str, name: str) -> int:
    match = re.search(rf"{name}:\s*\d+", text)
    return _number(match[0]) if match else 0


def _is_on(value: str) -> bool:
    return value.strip().lower() in TRUE_VALUES


def _first(found: dict[str, list[str]], name: str, default: str = "0") -> str:
    return (found.get(name) or [default])[0].strip()


def _media_sessions(lines: list[str]) -> list[dict]:
    sessions, current = [], None
    for line in lines:
        if line.startswith("package="):
            current = {"app": line.split("=", 1)[1].strip(), "state": 0, "title": "", "artist": ""}
            sessions.append(current)
        elif current is not None and "state=PlaybackState" in line:
            current["state"] = _number(line.split("state=PlaybackState", 1)[1])
        elif current is not None and "description=" in line:
            _read_description(current, line.split("description=", 1)[1].strip())
    return sessions


def _read_description(session: dict, description: str) -> None:
    if not description or description == "null":
        return
    pieces = [p.strip() for p in description.split(", ")]
    session["title"] = pieces[0] if pieces and pieces[0] != "null" else ""
    session["artist"] = pieces[1] if len(pieces) > 1 and pieces[1] != "null" else ""


def _music(lines: list[str]) -> dict | None:
    valid = [s for s in _media_sessions(lines) if s["title"] and not s["app"].startswith(SYSTEM_MEDIA_APPS)]
    chosen = next((s for s in valid if s["state"] == PLAYING), valid[0] if valid else None)
    if chosen is None:
        return None
    return {"app": chosen["app"], "title": chosen["title"], "artist": chosen["artist"],
            "playing": chosen["state"] == PLAYING}


def parse(output: str, model: str = "") -> dict:
    found = sections(output)
    battery = " ".join(found.get("battery", []))
    volume = re.search(r"volume is (\d+) in range \[(\d+)\.\.(\d+)\]", " ".join(found.get("volume", [])))
    brightness = found.get("brightness", ["0", "0"])
    return {
        "connected": True,
        "model": model,
        "battery": {"level": _field(battery, "level"), "loading": _field(battery, "status") in CHARGING_STATES},
        "volume": {"level": int(volume[1]), "max": int(volume[3])} if volume
        else {"level": 0, "max": DEFAULT_MAX_VOLUME},
        "brightness": round(_number(brightness[0]) * 100 / 255) if brightness else 0,
        "brightness_auto": len(brightness) > 1 and brightness[1].strip() == "1",
        "dnd": _number(_first(found, "zen")) != 0,
        "wifi": _first(found, "wifi") == "1",
        "bluetooth": _first(found, "bluetooth") == "1",
        "screen": any("Awake" in line for line in found.get("screen", [])),
        "music": _music(found.get("media", [])),
        "desk": bool(found.get("desk")),
        "package": package_in(found.get("packages", [])),
        "mirror": False,
    }


def mirror_open(serial: str, run=subprocess.run) -> bool:
    try:
        result = run(["pgrep", "-f", "^" + MIRROR_COMMAND.format(serial=serial)], capture_output=True, text=True,
                     timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def state(run=subprocess.run) -> dict:
    try:
        device = usb_device(run)
    except (PhoneError, OSError, subprocess.SubprocessError) as exc:
        return {"connected": False, "error": str(exc)}
    result = adb(device.serial, "shell", READ_SCRIPT, run=run, timeout=15)
    if result.returncode != 0:
        return {"connected": False, "error": "o celular não respondeu pelo cabo"}
    return {**parse(result.stdout, device.model), "mirror": mirror_open(device.serial, run)}


def _volume_commands(value: str, current: dict) -> list[str]:
    maximum = (current.get("volume") or {}).get("max") or DEFAULT_MAX_VOLUME
    level = max(0, min(maximum, round(float(value or 0) * maximum / 100)))
    return [f"cmd media_session volume --stream {MUSIC_STREAM} --set {level}"]


def _brightness_commands(value: str) -> list[str]:
    level = max(1, min(255, round(float(value or 0) * 255 / 100)))
    return ["settings put system screen_brightness_mode 0", f"settings put system screen_brightness {level}"]


def _commands(action: str, value: str, current: dict) -> list[str]:
    on = _is_on(value)
    if action == "volume":
        return _volume_commands(value, current)
    if action == "brightness":
        return _brightness_commands(value)
    if action == "muted":
        return [f"input keyevent {MUTE_KEY}"]
    if action in MEDIA_KEYS:
        return [f"input keyevent {MEDIA_KEYS[action]}"]
    if action == "dnd":
        return [f"cmd notification set_dnd {'on' if on else 'off'}"]
    if action == "wifi":
        return [f"cmd wifi set-wifi-enabled {'enabled' if on else 'disabled'}"]
    if action == "bluetooth":
        return [f"cmd bluetooth_manager {'enable' if on else 'disable'}"]
    if action == "screen":
        return [f"input keyevent {'KEYCODE_WAKEUP' if on else 'KEYCODE_SLEEP'}"]
    if action == "desk":
        desk = component(current.get("package") or NAMESPACE, DESK_ACTIVITY)
        return ["input keyevent KEYCODE_WAKEUP", f"am start -n {desk}"]
    raise ValueError(f"ação desconhecida: {action}")


def _set_mirror(on: bool, serial: str, run=subprocess.run, popen=subprocess.Popen) -> None:
    if not on:
        run(["pkill", "-f", "^" + MIRROR_COMMAND.format(serial=serial)], capture_output=True, timeout=5)
    elif not mirror_open(serial, run):
        popen([sys.executable, "-m", "mylinux", "phone"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
              stderr=subprocess.DEVNULL, start_new_session=True)


def control(action: str, value: str, run=subprocess.run, popen=subprocess.Popen) -> dict:
    if action not in ACTIONS:
        return {"error": f"ação desconhecida: {action}"}
    current = state(run)
    if not current.get("connected"):
        return current
    if action == "mirror":
        on = _is_on(value)
        _set_mirror(on, usb_device(run).serial, run, popen)
        return {**state(run), "alert": "Abrindo o espelho" if on else ""}
    try:
        commands = _commands(action, value, current)
    except (ValueError, TypeError) as exc:
        return {"error": str(exc)}
    result = adb(usb_device(run).serial, "shell", "; ".join(commands), run=run, timeout=15)
    if result.returncode != 0:
        return {**current, "error": "o celular recusou o pedido"}
    return state(run)


def respond(method: str, args: tuple, run=subprocess.run) -> dict:
    try:
        if method == "State":
            return state(run)
        if method == "Control":
            return control(str(args[0]), str(args[1]), run)
        return {"error": f"método desconhecido: {method}"}
    except Exception as exc:
        log.error("celular na barra: %s: %s", method, exc)
        return {"connected": False, "error": "o MyLinux não conseguiu falar com o celular agora"}


class PhoneBar:
    def __init__(self, module_enabled=None) -> None:
        self._module_enabled = module_enabled
        self._connection: Gio.DBusConnection | None = None
        self._owner = 0
        self._busy = False

    def _enabled(self) -> bool:
        if self._module_enabled is not None:
            return self._module_enabled()
        from mylinux.bar import model

        return model.enabled(BAR_MODULE)

    def start(self, connection: Gio.DBusConnection | None = None) -> None:
        if connection is not None:
            self._acquired(connection, BUS_NAME)
            return
        self._owner = Gio.bus_own_name(Gio.BusType.SESSION, BUS_NAME, Gio.BusNameOwnerFlags.NONE, self._acquired,
                                       None, None)

    def _acquired(self, connection: Gio.DBusConnection, _name: str) -> None:
        if self._connection is not None:
            return
        self._connection = connection
        info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
        connection.register_object(OBJECT_PATH, info, self._on_call, None, None)
        GLib.timeout_add_seconds(INTERVAL_S, self._tick)

    def _on_call(self, _connection, _sender, _path, _interface, method, parameters, invocation) -> None:
        args = tuple(parameters.unpack())

        def work() -> None:
            text = json.dumps(respond(method, args), ensure_ascii=False)
            GLib.idle_add(lambda: (invocation.return_value(GLib.Variant("(s)", (text,))), GLib.SOURCE_REMOVE)[1])
            if method == "Control":
                self._emit(text)

        threading.Thread(target=work, name=f"phone-{method}", daemon=True).start()

    def _emit(self, text: str) -> None:
        def emit() -> bool:
            if self._connection is not None:
                self._connection.emit_signal(None, OBJECT_PATH, BUS_NAME, "Changed", GLib.Variant("(s)", (text,)))
            return GLib.SOURCE_REMOVE

        GLib.idle_add(emit)

    def _tick(self) -> bool:
        if self._busy:
            return GLib.SOURCE_CONTINUE
        try:
            if not self._enabled():
                return GLib.SOURCE_CONTINUE
        except Exception as exc:
            log.error("celular na barra: %s", exc)
            return GLib.SOURCE_CONTINUE

        def work() -> None:
            try:
                self._emit(json.dumps(state(), ensure_ascii=False))
            finally:
                self._busy = False

        self._busy = True
        threading.Thread(target=work, name="phone-periodic", daemon=True).start()
        return GLib.SOURCE_CONTINUE
