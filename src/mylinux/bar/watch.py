from __future__ import annotations

import logging
import time

from gi.repository import GLib

from mylinux.bar import claude, games, model

log = logging.getLogger("mylinux")


class ClaudeUsageWatcher:
    INTERVAL_SECONDS = 60

    def __init__(self) -> None:
        self._reader = claude.UsageReader()

    def start(self) -> None:
        self._tick()
        GLib.timeout_add_seconds(self.INTERVAL_SECONDS, self._tick)

    def _tick(self) -> bool:
        try:
            if model.enabled("claude"):
                claude.refresh(self._reader)
        except Exception as exc:
            log.error("uso do Claude: %s", exc)
        return GLib.SOURCE_CONTINUE


class GamesWatcher:
    INTERVAL_SECONDS = 3

    def __init__(self) -> None:
        self._reader = games.Reader()
        self._writer = games.Writer(games.output_path())
        self._on = False
        self._checked_at = float("-inf")

    def start(self) -> None:
        self._tick()
        GLib.timeout_add_seconds(self.INTERVAL_SECONDS, self._tick)

    def _tick(self) -> bool:
        try:
            now = time.time()
            if now - self._checked_at >= games.HEARTBEAT_SECONDS:
                self._on = model.enabled("games")
                self._checked_at = now
            if self._on:
                games.refresh(self._reader, self._writer, now)
        except Exception as exc:
            log.error("jogos: %s", exc)
        return GLib.SOURCE_CONTINUE


class BarWatcher:
    def __init__(self) -> None:
        from mylinux.phone.panel import PhoneBar

        self._watchers = [ClaudeUsageWatcher(), GamesWatcher(), PhoneBar()]

    def start(self) -> None:
        for watcher in self._watchers:
            watcher.start()
