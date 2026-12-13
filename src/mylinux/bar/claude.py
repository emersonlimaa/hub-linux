from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from mylinux.claude.locations import default_config_dir
from mylinux.paths import CACHE_DIR

log = logging.getLogger("mylinux")

OUTPUT = CACHE_DIR / "claude-usage.json"
WINDOW = timedelta(hours=5)
LOOKBACK = timedelta(hours=10)
TOKEN_FIELDS = ("input", "output", "cache_creation", "cache_read")


@dataclass
class Entry:
    when: datetime
    model: str
    input: int
    output: int
    cache_creation: int
    cache_read: int

    @property
    def tokens(self) -> int:
        return self.input + self.output + self.cache_creation


def _number(usage: dict, key: str) -> int:
    value = usage.get(key)
    return int(value) if isinstance(value, (int, float)) else 0


def parse_line(line: str) -> tuple[str, Entry] | None:
    try:
        data = json.loads(line)
    except ValueError:
        return None
    message = data.get("message") if isinstance(data, dict) else None
    if not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
        return None
    try:
        when = datetime.fromisoformat(str(data["timestamp"]).replace("Z", "+00:00"))
    except (KeyError, ValueError):
        return None
    usage = message["usage"]
    key = f"{message.get('id', '')}:{data.get('requestId', '')}"
    entry = Entry(
        when=when,
        model=str(message.get("model") or ""),
        input=_number(usage, "input_tokens"),
        output=_number(usage, "output_tokens"),
        cache_creation=_number(usage, "cache_creation_input_tokens"),
        cache_read=_number(usage, "cache_read_input_tokens"),
    )
    return key, entry


def floor_hour(when: datetime) -> datetime:
    return when.replace(minute=0, second=0, microsecond=0)


def current_window(entries: list[Entry], now: datetime) -> tuple[datetime, list[Entry]] | None:
    start: datetime | None = None
    chosen: list[Entry] = []
    last: datetime | None = None
    for entry in sorted(entries, key=lambda e: e.when):
        if start is None or entry.when >= start + WINDOW or (last and entry.when - last > WINDOW):
            start = floor_hour(entry.when)
            chosen = []
        chosen.append(entry)
        last = entry.when
    if start is None or now >= start + WINDOW:
        return None
    return start, chosen


def active_sessions(config: Path | None = None) -> int:
    folder = (config or default_config_dir()) / "sessions"
    return sum(1 for path in folder.glob("*.json") if path.stem.isdigit() and Path(f"/proc/{path.stem}").exists())


@dataclass
class _Tail:
    offset: int = 0
    rest: str = ""


@dataclass
class UsageReader:
    root: Path = field(default_factory=lambda: default_config_dir() / "projects")
    _tails: dict[Path, _Tail] = field(default_factory=dict)
    _entries: dict[str, Entry] = field(default_factory=dict)

    def _read(self, path: Path, size: int) -> None:
        tail = self._tails.setdefault(path, _Tail())
        if size < tail.offset:
            tail.offset, tail.rest = 0, ""
        if size == tail.offset:
            return
        with path.open("rb") as handle:
            handle.seek(tail.offset)
            chunk = handle.read(size - tail.offset)
        tail.offset = size
        lines = (tail.rest + chunk.decode("utf-8", errors="replace")).split("\n")
        tail.rest = lines.pop()
        for line in lines:
            parsed = parse_line(line) if '"usage"' in line else None
            if parsed:
                self._entries[parsed[0]] = parsed[1]

    def _read_recent(self, oldest: datetime) -> None:
        for path in self.root.rglob("*.jsonl"):
            try:
                stat = path.stat()
            except OSError:
                continue
            if datetime.fromtimestamp(stat.st_mtime, timezone.utc) < oldest:
                continue
            try:
                self._read(path, stat.st_size)
            except OSError as exc:
                log.debug("claude: não li %s: %s", path, exc)

    def update(self, now: datetime | None = None) -> list[Entry]:
        now = now or datetime.now(timezone.utc)
        oldest = now - LOOKBACK
        if self.root.is_dir():
            self._read_recent(oldest)
        self._entries = {k: e for k, e in self._entries.items() if e.when >= oldest}
        return list(self._entries.values())


def summary(entries: list[Entry], now: datetime, sessions: int) -> dict:
    result = {"updated": now.isoformat(), "sessions": sessions, "tokens": 0, **{name: 0 for name in TOKEN_FIELDS},
              "messages": 0, "start": None, "reset": None, "models": {}}
    window = current_window(entries, now)
    if window is None:
        return result
    start, chosen = window
    models: dict[str, int] = {}
    for entry in chosen:
        for name in TOKEN_FIELDS:
            result[name] += getattr(entry, name)
        if entry.model and not entry.model.startswith("<"):
            models[entry.model] = models.get(entry.model, 0) + entry.tokens
    result["tokens"] = result["input"] + result["output"] + result["cache_creation"]
    result["messages"] = len(chosen)
    result["start"] = start.isoformat()
    result["reset"] = (start + WINDOW).isoformat()
    result["models"] = dict(sorted(models.items(), key=lambda item: item[1], reverse=True))
    return result


def write(data: dict) -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, OUTPUT)


def refresh(reader: UsageReader) -> dict:
    started = time.monotonic()
    now = datetime.now(timezone.utc)
    data = summary(reader.update(now), now, active_sessions())
    write(data)
    log.debug("claude: %d tokens na janela (%.2f s)", data["tokens"], time.monotonic() - started)
    return data
