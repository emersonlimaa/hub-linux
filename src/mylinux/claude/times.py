from __future__ import annotations

from datetime import datetime


def parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return None


def ago(value: str | None, now: datetime | None = None) -> str:
    when = parse(value)
    if when is None:
        return ""
    seconds = ((now or datetime.now().astimezone()) - when).total_seconds()
    if seconds < 60:
        return "agora"
    if seconds < 3600:
        return f"há {int(seconds // 60)} min"
    if seconds < 86400:
        return f"há {int(seconds // 3600)} h"
    return when.strftime("%d/%m %H:%M")


def clock(value: str | None) -> str:
    when = parse(value)
    if when is None:
        return ""
    today = datetime.now().astimezone().date()
    return when.strftime("%H:%M") if when.date() == today else when.strftime("%d/%m %H:%M")
