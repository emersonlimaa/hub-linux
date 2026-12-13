from __future__ import annotations

import logging
import signal

from gi.repository import GLib

from mylinux.features import FEATURES

log = logging.getLogger("mylinux")


def _start_watchers() -> list:
    watchers = []
    for feature in FEATURES:
        watcher = feature.load().watcher()
        if watcher is None:
            continue
        try:
            watcher.start()
        except Exception as exc:
            log.error("%s: não consegui começar a observar: %s", feature.title, exc)
            continue
        watchers.append(watcher)
    return watchers


def watch() -> int:
    loop = GLib.MainLoop()
    watchers = _start_watchers()

    def quit_loop() -> bool:
        log.info("encerrando")
        loop.quit()
        return GLib.SOURCE_REMOVE

    for signum in (signal.SIGINT, signal.SIGTERM):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signum, quit_loop)

    log.info("observando (%d módulos; ctrl+c para sair)", len(watchers))
    loop.run()
    return 0
