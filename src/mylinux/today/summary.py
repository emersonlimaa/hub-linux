from __future__ import annotations

import time
from datetime import datetime

from mylinux.today.sources import Unpushed
from mylinux.today.store import Item, Store


def start_of_day(now: float) -> float:
    moment = datetime.fromtimestamp(now)
    return moment.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def _open_entry(item: Item, today: float) -> dict:
    return {
        "id": item.id,
        "project": item.project,
        "text": item.text,
        "command": item.command,
        "session": item.session,
        "created": round(item.created),
        "today": item.created >= today,
        "type": item.type,
    }


def _closed(item: Item) -> dict:
    return {"id": item.id, "project": item.project, "text": item.text, "state": item.state, "time": round(item.closed_at)}


def build(store: Store, unpushed: list[Unpushed], now: float | None = None) -> dict:
    now = now or time.time()
    today = start_of_day(now)
    open_items = sorted(store.open_items(), key=lambda item: -item.created)
    closed = sorted((item for item in store.items if not item.is_open and item.closed_at >= today),
                    key=lambda item: -item.closed_at)
    runs = sorted(((session, run) for session, run in store.sessions.items() if run.time >= today),
                  key=lambda pair: -pair[1].time)
    return {
        "todo": [_open_entry(item, today) for item in open_items],
        "unpushed": [{"project": repo.project, "commits": repo.commits} for repo in unpushed],
        "closedToday": [_closed(item) for item in closed],
        "doneToday": [{"session": session, "project": run.project, "done": run.done, "time": round(run.time)}
                      for session, run in runs],
        "total": len(open_items),
        "updated": round(now, 1),
    }


def unpushed_from(summary: dict) -> list[Unpushed]:
    found = []
    for entry in summary.get("unpushed") or []:
        if isinstance(entry, dict) and entry.get("project"):
            found.append(Unpushed(str(entry["project"]), int(entry.get("commits") or 0)))
    return found
