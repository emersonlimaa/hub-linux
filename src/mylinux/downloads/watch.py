from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

from mylinux.downloads import source

log = logging.getLogger("mylinux")

INTERVAL_SECONDS = 2
HEARTBEAT_SECONDS = 10


def output_path() -> Path:
    from mylinux.paths import CACHE_DIR

    return CACHE_DIR / "downloads.json"


class BarCache:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._last: dict | None = None
        self._written_at = 0.0

    def update(self, data: dict, now: float) -> bool:
        fresh = data != self._last
        beat = data.get("running", 0) > 0 and now - self._written_at >= HEARTBEAT_SECONDS
        if not (fresh or beat):
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps({**data, "updated": round(now, 1)}, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.path)
        self._last = dict(data)
        self._written_at = now
        return True


class DownloadsWatcher:
    def __init__(self, reader: source.Reader | None = None, cache: BarCache | None = None) -> None:
        self._reader = reader or source.Reader()
        self._cache = cache or BarCache(output_path())
        self._enabled = False
        self._checked_at = float("-inf")
        self._busy = False

    def _module_on(self, now: float) -> bool:
        if now - self._checked_at >= HEARTBEAT_SECONDS:
            from mylinux.bar import model

            self._enabled = model.enabled("downloads")
            self._checked_at = now
        return self._enabled

    def start(self) -> None:
        from gi.repository import GLib

        self._tick()
        GLib.timeout_add_seconds(INTERVAL_SECONDS, self._tick)

    def _tick(self) -> bool:
        try:
            if not self._busy and self._module_on(time.time()):
                self._busy = True
                threading.Thread(target=self.update, name="downloads", daemon=True).start()
        except Exception as exc:
            log.error("downloads: %s", exc)
        return True

    def update(self) -> None:
        try:
            self._cache.update(source.summary(self._reader.read()), time.time())
        except Exception as exc:
            log.error("downloads: %s", exc)
        finally:
            self._busy = False
