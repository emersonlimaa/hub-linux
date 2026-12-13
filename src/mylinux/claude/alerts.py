from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

from mylinux.claude.hook import ALERTS, PERMISSION, QUESTION, UUID
from mylinux.claude.inbox import iso

log = logging.getLogger("mylinux")

SHOW_AFTER_S = 5
STALE_S = 12 * 3600
GONE_S = 10 * 60
STATUS_SLACK_S = 2
TEXT_LIMIT = 240
REASONS = (PERMISSION, QUESTION)
TITLE = {PERMISSION: "O Claude pede permissão", QUESTION: "O Claude está perguntando"}
HIDDEN_TITLE = "Uma sessão do Claude espera você"


def default_root() -> Path:
    from mylinux.paths import DATA_DIR

    return DATA_DIR / ALERTS


def default_is_secret(project: str, *texts: str) -> bool:
    from mylinux.today.store import is_secret

    return is_secret(project, *texts)


def _drop(path: Path) -> None:
    try:
        path.unlink()
    except OSError:
        pass


def _time_of(data: dict) -> float:
    try:
        return float(data.get("time") or 0)
    except (TypeError, ValueError):
        return 0.0


def _answered(data: dict, window, when: float) -> bool:
    moved = window.status_at > when + STATUS_SLACK_S
    if data["reason"] == QUESTION:
        return window.status == "busy" and moved
    return window.status == "idle" and moved


def card(data: dict, window, when: float) -> dict:
    reason = data["reason"]
    return {"session": data["session"], "reason": reason, "title": TITLE[reason],
            "text": str(data.get("text") or "")[:TEXT_LIMIT], "folder": window.folder, "name": window.name,
            "since": iso(when), "time": when, "open": True}


def hidden(found: dict) -> dict:
    return dict(found, title=HIDDEN_TITLE, text="", folder="", name="", open=False)


def _key(alerts: list[dict]) -> list[tuple]:
    return [(a["session"], a["reason"], a["text"]) for a in alerts]


class Alerts:
    def __init__(self, root: Path | None = None, reader=None, clock=time.time, is_secret=None) -> None:
        self.root = Path(root) if root is not None else default_root()
        self._reader = reader
        self._clock = clock
        self._is_secret = is_secret or default_is_secret
        self._cond = threading.Condition()
        self._version = int(clock())
        self._current: list[dict] = []
        self._listeners = []

    @property
    def reader(self):
        if self._reader is None:
            from mylinux.claude import sessions

            self._reader = sessions.shared().reader
        return self._reader

    def subscribe(self, listener) -> None:
        self._listeners.append(listener)

    def _files(self) -> list[tuple[Path, dict]]:
        try:
            names = os.listdir(self.root)
        except OSError:
            return []
        found = []
        for name in names:
            session = name[:-5]
            if not name.endswith(".json") or not UUID.match(session):
                continue
            try:
                with open(self.root / name, encoding="utf-8") as handle:
                    data = json.load(handle)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("session") == session and data.get("reason") in REASONS:
                found.append((self.root / name, data))
        return found

    def _still_waiting(self, path: Path, data: dict, windows: dict, now: float) -> dict | None:
        when = _time_of(data)
        if now - when > STALE_S:
            _drop(path)
            return None
        window = windows.get(data["session"])
        if window is None:
            if now - when > GONE_S:
                _drop(path)
            return None
        if _answered(data, window, when):
            _drop(path)
            return None
        if now - when < SHOW_AFTER_S:
            return None
        found = card(data, window, when)
        cwd = window.cwd or str(data.get("cwd") or "")
        return hidden(found) if self._is_secret(cwd, found["text"], window.name) else found

    def read(self, now: float | None = None) -> list[dict]:
        now = self._clock() if now is None else now
        files = self._files()
        if not files:
            return []
        windows = self.reader.windows()
        found = [self._still_waiting(path, data, windows, now) for path, data in files]
        return sorted((a for a in found if a is not None), key=lambda a: a["time"])

    def _notify(self, found: list[dict]) -> None:
        log.info("claude: %d aviso(s) esperando você", len(found))
        for listener in list(self._listeners):
            try:
                listener(found)
            except Exception as exc:
                log.warning("claude: aviso: %s", exc)

    def refresh(self, now: float | None = None) -> list[dict]:
        found = self.read(now)
        with self._cond:
            changed = _key(found) != _key(self._current)
            self._current = found
            if changed:
                self._version += 1
                self._cond.notify_all()
        if changed:
            self._notify(found)
        return found

    def _snapshot(self) -> dict:
        return {"version": self._version, "alerts": [dict(a) for a in self._current]}

    def current(self) -> dict:
        with self._cond:
            return self._snapshot()

    def wait(self, version: int | None, seconds: float) -> dict:
        with self._cond:
            if version is not None and version == self._version:
                self._cond.wait_for(lambda: self._version != version, timeout=max(0.0, seconds))
            return self._snapshot()


_shared: Alerts | None = None
_shared_lock = threading.Lock()


def shared() -> Alerts:
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = Alerts()
        return _shared
