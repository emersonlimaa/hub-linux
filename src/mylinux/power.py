from __future__ import annotations

import re

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

DEST = "org.gnome.SessionManager"
PATH = "/org/gnome/SessionManager"
INTERFACE = "org.gnome.SessionManager"
SCREENSAVER = "org.gnome.ScreenSaver"
SCREENSAVER_PATH = "/org/gnome/ScreenSaver"

ACTIONS = {
    "turn_off": ("Shutdown", "CanShutdown"),
    "restart": ("Reboot", "CanReboot"),
    "suspend": ("Suspend", "CanSuspend"),
}

UNAVAILABLE = 0
RUN_TIMEOUT_MS = 3000
CAN_TIMEOUT_MS = 3000
LOCK_TIMEOUT_MS = 5000


class PowerError(Exception):
    pass


def session_bus() -> Gio.DBusConnection:
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def _message(error: GLib.Error) -> str:
    return re.sub(r"^GDBus\.Error:[\w.]+: ", "", error.message or "")


class Session:
    def __init__(self, bus: Gio.DBusConnection | None = None, run_timeout_ms: int = RUN_TIMEOUT_MS) -> None:
        self._bus = bus
        self._run_timeout = run_timeout_ms

    def _connection(self) -> Gio.DBusConnection:
        if self._bus is not None:
            return self._bus
        try:
            return session_bus()
        except GLib.Error as exc:
            raise PowerError(f"sem a sessão do GNOME ({_message(exc)})") from exc

    def _call(self, method: str, reply: str | None, timeout: int) -> GLib.Variant | None:
        return self._connection().call_sync(
            DEST, PATH, INTERFACE, method, None,
            GLib.VariantType.new(reply) if reply else None,
            Gio.DBusCallFlags.NO_AUTO_START, timeout, None,
        )

    def available(self) -> list[str]:
        allowed, errors = [], []
        for action, (_method, can) in ACTIONS.items():
            try:
                (availability,) = self._call(can, "(u)", CAN_TIMEOUT_MS).unpack()
            except GLib.Error as exc:
                errors.append(_message(exc))
                continue
            if availability != UNAVAILABLE:
                allowed.append(action)
        if len(errors) == len(ACTIONS):
            raise PowerError(f"sem a sessão do GNOME ({errors[0]})")
        return allowed

    def run(self, action: str) -> None:
        method, _can = ACTIONS[action]
        try:
            self._call(method, None, self._run_timeout)
        except GLib.Error as exc:
            if exc.matches(Gio.io_error_quark(), Gio.IOErrorEnum.TIMED_OUT):
                return
            raise PowerError(_message(exc)) from exc

    def lock(self) -> None:
        try:
            self._connection().call_sync(SCREENSAVER, SCREENSAVER_PATH, SCREENSAVER, "Lock", None, None,
                                         Gio.DBusCallFlags.NONE, LOCK_TIMEOUT_MS, None)
        except GLib.Error as exc:
            raise PowerError(_message(exc)) from exc
