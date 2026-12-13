from __future__ import annotations

import logging

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from mylinux.mural.apply import render_and_apply
from mylinux.mural.config import Config
from mylinux.mural.layout import BUS_NAME, INTERFACE, OBJECT_PATH, read_monitors, signature

log = logging.getLogger("mylinux.mural")

DEBOUNCE_MS = 1500


class Watcher:
    def __init__(self) -> None:
        self._pending: int | None = None
        self._signature = ""

    def _reapply(self) -> bool:
        self._pending = None
        try:
            monitors = read_monitors()
        except Exception as exc:
            log.warning("não consegui ler as telas: %s", exc)
            return GLib.SOURCE_REMOVE

        current = signature(monitors)
        if current == self._signature:
            log.debug("arranjo inalterado, nada a fazer")
            return GLib.SOURCE_REMOVE

        config = Config.load()
        if not config.auto or not config.wallpapers:
            log.info("mural sem refazer automático, ignorando")
            self._signature = current
            return GLib.SOURCE_REMOVE

        try:
            render_and_apply(config, monitors)
        except Exception as exc:
            log.error("falhou ao reaplicar: %s", exc)
        else:
            self._signature = current
            log.info("papel de parede refeito para %s", current)
        return GLib.SOURCE_REMOVE

    def _schedule(self, *_args) -> None:
        if self._pending is not None:
            GLib.source_remove(self._pending)
        self._pending = GLib.timeout_add(DEBOUNCE_MS, self._reapply)

    def start(self) -> None:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.signal_subscribe(
            BUS_NAME, INTERFACE, "MonitorsChanged", OBJECT_PATH, None, Gio.DBusSignalFlags.NONE, self._schedule
        )
        try:
            self._signature = signature(read_monitors())
        except Exception as exc:
            log.warning("arranjo inicial desconhecido: %s", exc)
        log.info("mural: observando mudanças de tela")
