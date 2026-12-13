from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from mylinux.downloads import config
from mylinux.downloads.base import FINISHED, PAUSED, QUEUED, RUNNING, Connector, Download, DownloadsError

RETRY_AFTER_S = 15.0
ORDER = {RUNNING: 0, QUEUED: 1, PAUSED: 2}


@dataclass
class SourceStatus:
    id: str
    name: str
    kind: str
    url: str
    online: bool
    error: str | None = None
    count: int = 0


@dataclass
class Snapshot:
    downloads: list[Download] = field(default_factory=list)
    sources: list[SourceStatus] = field(default_factory=list)

    @property
    def configured(self) -> bool:
        return bool(self.sources)

    @property
    def running(self) -> list[Download]:
        return [download for download in self.downloads if download.state == RUNNING]

    @property
    def queued(self) -> list[Download]:
        return [download for download in self.downloads if download.state == QUEUED]

    @property
    def paused(self) -> list[Download]:
        return [download for download in self.downloads if download.state == PAUSED]

    @property
    def finished(self) -> list[Download]:
        return [download for download in self.downloads if download.state in FINISHED]


def _status(connector: Connector, error: str | None = None, count: int = 0) -> SourceStatus:
    return SourceStatus(connector.id, connector.name, connector.kind, connector.url, error is None, error, count)


class Reader:
    def __init__(self, path: Path | None = None, clock=time.monotonic) -> None:
        self.path = path
        self._clock = clock
        self._lock = threading.Lock()
        self._stamp: tuple[int, int] | None = None
        self._loaded = False
        self._connectors: list[Connector] = []
        self._failures: dict[str, tuple[float, str]] = {}

    def _config_stamp(self) -> tuple[int, int] | None:
        try:
            stat = (self.path or config.config_path()).stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_size

    def reload(self) -> None:
        self._loaded = False

    def connectors(self) -> list[Connector]:
        stamp = self._config_stamp()
        if self._loaded and stamp == self._stamp:
            return self._connectors
        known = {connector.id: connector for connector in self._connectors}
        fresh = []
        for connector in config.load(self.path):
            previous = known.get(connector.id)
            fresh.append(previous if previous is not None and previous.to_config() == connector.to_config() else connector)
        self._connectors, self._stamp, self._loaded = fresh, stamp, True
        self._failures.clear()
        return fresh

    def connector(self, source_id: str) -> Connector | None:
        return next((connector for connector in self.connectors() if connector.id == source_id), None)

    def _read_one(self, connector: Connector) -> tuple[SourceStatus, list[Download]]:
        now = self._clock()
        failure = self._failures.get(connector.id)
        if failure is not None and now < failure[0]:
            return _status(connector, failure[1]), []
        try:
            found = connector.transfers()
        except DownloadsError as exc:
            self._failures[connector.id] = (now + RETRY_AFTER_S, exc.message)
            return _status(connector, exc.message), []
        self._failures.pop(connector.id, None)
        return _status(connector, None, len(found)), found

    def read(self) -> Snapshot:
        with self._lock:
            connectors = list(self.connectors())
            if len(connectors) > 1:
                with ThreadPoolExecutor(max_workers=len(connectors), thread_name_prefix="downloads") as pool:
                    results = list(pool.map(self._read_one, connectors))
            else:
                results = [self._read_one(connector) for connector in connectors]
        downloads = sorted((download for _, found in results for download in found),
                           key=lambda download: ORDER.get(download.state, len(ORDER)))
        return Snapshot(downloads, [status for status, _ in results])


def overall_fraction(running: list[Download]) -> float | None:
    if not running:
        return None
    sized = [download for download in running if download.total and download.downloaded is not None]
    if len(sized) == len(running):
        total = sum(download.total for download in sized)
        return sum(min(download.downloaded, download.total) for download in sized) / total if total else None
    known = [download.fraction for download in running if download.fraction is not None]
    return sum(known) / len(running) if known else None


def summary(snapshot: Snapshot) -> dict:
    running = snapshot.running
    speed = sum(download.speed or 0 for download in running)
    fraction = overall_fraction(running)
    return {
        "running": len(running),
        "queued": len(snapshot.queued),
        "speed": round(speed),
        "fraction": round(fraction, 3) if fraction is not None else None,
    }
