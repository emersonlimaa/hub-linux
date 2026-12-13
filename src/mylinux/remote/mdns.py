from __future__ import annotations

import logging
import socket

from gi.repository import Gio, GLib

log = logging.getLogger("mylinux")

SERVICE_TYPE = "_mylinux._tcp"
AVAHI = "org.freedesktop.Avahi"
ENTRY_GROUP = f"{AVAHI}.EntryGroup"
IF_UNSPEC = -1
PROTO_INET = 0
TIMEOUT_MS = 5000


class Announcer:
    def __init__(self) -> None:
        self._bus: Gio.DBusConnection | None = None
        self._group: str | None = None

    def start(self, port: int, fingerprint_hex: str, version: str) -> bool:
        try:
            self._bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            (self._group,) = self._bus.call_sync(
                AVAHI, "/", f"{AVAHI}.Server", "EntryGroupNew", None, GLib.VariantType("(o)"),
                Gio.DBusCallFlags.NONE, TIMEOUT_MS, None,
            ).unpack()
            self._add_service(port, fingerprint_hex, version)
            self._call_group("Commit", TIMEOUT_MS)
            return True
        except GLib.Error as exc:
            log.warning("controle remoto: sem mDNS (%s); no celular, use o endereço à mão", exc.message)
            self._group = None
            return False

    def _add_service(self, port: int, fingerprint_hex: str, version: str) -> None:
        txt = [f"fp={fingerprint_hex}".encode(), f"v={version}".encode()]
        name = f"MyLinux em {socket.gethostname()}"
        self._bus.call_sync(
            AVAHI, self._group, ENTRY_GROUP, "AddService",
            GLib.Variant("(iiussssqaay)", (IF_UNSPEC, PROTO_INET, 0, name, SERVICE_TYPE, "", "", port, txt)),
            None, Gio.DBusCallFlags.NONE, TIMEOUT_MS, None,
        )

    def _call_group(self, method: str, timeout_ms: int) -> None:
        self._bus.call_sync(AVAHI, self._group, ENTRY_GROUP, method, None, None, Gio.DBusCallFlags.NONE, timeout_ms, None)

    def stop(self) -> None:
        if self._bus is not None and self._group is not None:
            try:
                self._call_group("Free", 2000)
            except GLib.Error:
                pass
        self._group = None
