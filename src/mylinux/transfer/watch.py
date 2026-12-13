from __future__ import annotations

import logging

from mylinux.transfer import shell
from mylinux.transfer.store import TEXT, Settings, Store, TransferError

log = logging.getLogger("mylinux")
PC = "pc"


class TransferWatcher:
    def __init__(self, store: Store | None = None, bus=None) -> None:
        self.store = store or Store()
        self._bus = bus
        self._subscription: int | None = None

    def start(self) -> None:
        self._bus = self._bus or shell.session_bus()
        self._subscription = shell.subscribe(self._bus, self.copied)
        log.info("área de transferência: ouvindo as cópias do PC")

    def stop(self) -> None:
        if self._bus is not None and self._subscription is not None:
            self._bus.signal_unsubscribe(self._subscription)
        self._subscription = None

    def copied(self, mimes: list[str]) -> None:
        if not Settings.load().store_pc_copies:
            return
        choice = shell.choose(mimes)
        if choice is None:
            return
        kind, mime = choice
        shell.fetch(self._bus, mime, lambda data: self.received(kind, data))

    def received(self, kind: str, data: bytes | None) -> None:
        if not data:
            return
        try:
            if kind == TEXT:
                self.store.add_text(data.decode("utf-8", errors="replace").rstrip("\x00"), PC)
            else:
                self.store.add_image(data, PC)
        except TransferError as exc:
            log.info("área de transferência: cópia do PC não guardada (%s)", exc)
