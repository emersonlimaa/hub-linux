from __future__ import annotations

import logging
import threading

from gi.repository import GLib

from mylinux import __version__
from mylinux.remote.api import Api
from mylinux.remote.config import RemoteConfig

log = logging.getLogger("mylinux")
MAIN_TIMEOUT_SECONDS = 120
SYNC_INTERVAL_S = 5


def run_on_main(function):
    if threading.current_thread() is threading.main_thread():
        return function()
    done = threading.Event()
    result: dict = {}

    def call() -> bool:
        try:
            result["value"] = function()
        except BaseException as exc:  # noqa: BLE001
            result["error"] = exc
        done.set()
        return GLib.SOURCE_REMOVE

    GLib.idle_add(call)
    if not done.wait(MAIN_TIMEOUT_SECONDS):
        raise TimeoutError("o PC demorou demais")
    if "error" in result:
        raise result["error"]
    return result.get("value")


class RemoteWatcher:
    def __init__(self) -> None:
        self._server = None
        self._announcer = None
        self._port = None

    def start(self) -> None:
        self._sync()
        GLib.timeout_add_seconds(SYNC_INTERVAL_S, self._sync)

    def _sync(self) -> bool:
        config = RemoteConfig.load()
        if config.enabled and (self._server is None or self._port != config.port):
            self._stop()
            self._start(config.port)
        elif not config.enabled and self._server is not None:
            self._stop()
        return GLib.SOURCE_CONTINUE

    def _start(self, port: int) -> None:
        from mylinux.remote.mdns import Announcer
        from mylinux.remote.server import RemoteServer

        try:
            self._server = RemoteServer(port, Api(main=run_on_main))
        except OSError as exc:
            log.error("controle remoto: não consegui abrir a porta %d: %s", port, exc)
            self._server = None
            return
        self._server.start()
        self._port = port
        self._announcer = Announcer()
        self._announcer.start(port, self._server.fingerprint, __version__)
        log.info("controle remoto: ouvindo na porta %d", port)

    def _stop(self) -> None:
        if self._announcer is not None:
            self._announcer.stop()
            self._announcer = None
        if self._server is not None:
            self._server.stop()
            self._server = None
            log.info("controle remoto: desligado")
