from __future__ import annotations

import logging
from collections.abc import Callable

from gi.repository import Gio, GLib

log = logging.getLogger("mylinux")

BUS_NAME = "org.gnome.Shell"
BUS_PATH = "/io/github/emersonlimaa/MyLinux"
BUS_INTERFACE = "io.github.emersonlimaa.MyLinux"
TIMEOUT_MS = 5000

TEXT_TYPES = ("text/plain;charset=utf-8", "UTF8_STRING", "text/plain", "STRING", "TEXT")
IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp")
SKIP_TYPES = ("x-special/gnome-copied-files", "x-kde-passwordManagerHint")

TEXT_MIME = "text/plain;charset=utf-8"


def choose(mimes: list[str]) -> tuple[str, str] | None:
    if any(m in SKIP_TYPES for m in mimes):
        return None
    for kind, candidates in (("text", TEXT_TYPES), ("image", IMAGE_TYPES)):
        mime = next((m for m in candidates if m in mimes), None)
        if mime is not None:
            return kind, mime
    return None


def session_bus() -> Gio.DBusConnection:
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def subscribe(bus: Gio.DBusConnection, on_copy: Callable[[list[str]], None]) -> int:
    def changed(_conn, _sender, _path, _iface, _signal, params) -> None:
        try:
            mimes = list(params.unpack()[0])
        except (TypeError, IndexError):
            return
        on_copy(mimes)

    return bus.signal_subscribe(BUS_NAME, BUS_INTERFACE, "ClipboardChanged", BUS_PATH, None,
                                Gio.DBusSignalFlags.NONE, changed)


def fetch(bus: Gio.DBusConnection, mime: str, done: Callable[[bytes | None], None]) -> None:
    def finished(conn, result) -> None:
        try:
            reply = conn.call_finish(result)
        except GLib.Error as exc:
            log.debug("área de transferência: o Shell não entregou %s (%s)", mime, exc.message)
            done(None)
            return
        data = reply.get_child_value(0).get_data_as_bytes().get_data()
        done(bytes(data) if data else None)

    bus.call(BUS_NAME, BUS_PATH, BUS_INTERFACE, "GetClipboard", GLib.Variant("(s)", (mime,)),
             GLib.VariantType("(ay)"), Gio.DBusCallFlags.NONE, TIMEOUT_MS, None, finished)


def put(mime: str, data: bytes, bus: Gio.DBusConnection | None = None) -> bool:
    try:
        (bus or session_bus()).call_sync(
            BUS_NAME, BUS_PATH, BUS_INTERFACE, "SetClipboard",
            GLib.Variant("(say)", (mime, data)), None, Gio.DBusCallFlags.NONE, TIMEOUT_MS, None,
        )
        return True
    except GLib.Error as exc:
        log.warning("área de transferência: não consegui pôr no PC (%s)", exc.message)
        return False
