from __future__ import annotations

from dataclasses import asdict

from mylinux.downloads.base import (ACTIONS, CANCELED, COMPLETED, FAILED, PAUSE, PAUSED, QUEUED, REMOVE, RESUME, RUNNING,
                                    Download, DownloadsError)
from mylinux.downloads.source import Reader, Snapshot

LISTED_QUEUE = 60
LISTED_FINISHED = 50
SHOWN_NOW = 3
UNFINISHED = (RUNNING, QUEUED, PAUSED)
DONE = {
    PAUSE: "Download pausado",
    RESUME: "Download retomado",
    REMOVE: "Tirado da lista. Os arquivos continuam na pasta.",
}


def act(reader: Reader, action: str, item_id: str) -> str:
    if action not in ACTIONS:
        raise DownloadsError("ação desconhecida", 400)
    source_id, _, native_id = item_id.partition(":")
    if not source_id or not native_id:
        raise DownloadsError("falta qual download", 400)
    connector = reader.connector(source_id)
    if connector is None:
        raise DownloadsError("Esse gerenciador de downloads não está mais na lista.", 404)
    getattr(connector, action)(native_id)
    return DONE[action]


def _left(download: Download) -> int | None:
    if not download.total:
        return None
    return max(download.total - (download.downloaded or 0), 0)


def remaining(snapshot: Snapshot) -> tuple[int, int]:
    total = unsized = 0
    for download in snapshot.downloads:
        if download.state not in UNFINISHED:
            continue
        left = _left(download)
        if left is None:
            unsized += 1
        else:
            total += left
    return total, unsized


def _counts(snapshot: Snapshot) -> dict:
    def count(state: str) -> int:
        return sum(1 for download in snapshot.downloads if download.state == state)

    return {
        "downloading": count(RUNNING),
        "queue": count(QUEUED),
        "paused": count(PAUSED),
        "failed": count(FAILED),
        "canceled": count(CANCELED),
        "completed": count(COMPLETED),
    }


def item(download: Download) -> dict:
    return {
        "id": download.id,
        "title": download.title,
        "source": download.source,
        "source_name": download.source_name,
        "state": download.state,
        "fraction": download.fraction,
        "downloaded": download.downloaded,
        "total": download.total,
        "remaining": _left(download) if download.state in UNFINISHED else None,
        "speed": download.speed,
        "eta": download.eta,
        "message": download.message,
        "actions": list(download.actions),
    }


def summary(snapshot: Snapshot) -> dict:
    left, unsized = remaining(snapshot)
    running = snapshot.running
    speed = sum(download.speed or 0 for download in running)
    return {
        "counts": _counts(snapshot),
        "remaining": left,
        "unsized": unsized,
        "speed": round(speed) if speed else None,
        "downloading_now": [item(download) for download in running[:SHOWN_NOW]],
        "sources": [asdict(status) for status in snapshot.sources],
    }


def view(snapshot: Snapshot) -> dict:
    waiting = snapshot.queued + snapshot.paused
    return {
        **summary(snapshot),
        "downloading": [item(download) for download in snapshot.running],
        "queue": [item(download) for download in waiting[:LISTED_QUEUE]],
        "finished": [item(download) for download in snapshot.finished[:LISTED_FINISHED]],
    }
