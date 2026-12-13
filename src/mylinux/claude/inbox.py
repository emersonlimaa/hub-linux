from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from mylinux.claude.hook import DELIVERED, MAX_TEXT, UUID, VIA_HOOK, VIA_RESUMED

KEEP_DELIVERED_S = 7 * 24 * 3600
SHOW_MESSAGES = 10
RESUMED_MARK = ".resumed"
LOCK_FILE = ".lock"
DELIVERED_STATE = "delivered"
WAITING_STATE = "waiting"


def default_root() -> Path:
    from mylinux.paths import DATA_DIR

    return DATA_DIR / "claude-inbox"


def iso(when: float) -> str:
    return datetime.fromtimestamp(when).astimezone().isoformat(timespec="seconds")


@dataclass
class Message:
    id: str
    text: str
    created: str
    source: str
    delivered: str | None = None
    via: str | None = None

    def to_json(self) -> dict:
        return {
            "id": self.id,
            "text": self.text,
            "created": self.created,
            "source": self.source,
            "state": DELIVERED_STATE if self.delivered else WAITING_STATE,
            "delivered": self.delivered,
            "via": self.via,
        }

    def record(self) -> dict:
        return {"text": self.text, "created": self.created, "source": self.source}


def _read(path: Path) -> dict | None:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write(path: Path, data: dict) -> None:
    temp = path.with_name(f".{path.name}.tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.replace(temp, path)


def _delivered_at(path: Path, data: dict) -> str:
    when = str(data.get("delivered") or "")
    if when:
        return when
    try:
        return iso(path.stat().st_mtime)
    except OSError:
        return ""


def _load(path: Path, delivered: bool) -> Message | None:
    data = _read(path)
    if data is None:
        return None
    return Message(
        id=path.stem,
        text=str(data.get("text") or ""),
        created=str(data.get("created") or ""),
        source=str(data.get("source") or ""),
        delivered=_delivered_at(path, data) if delivered else None,
        via=str(data.get("via") or VIA_HOOK) if delivered else None,
    )


def _json_files(folder: Path) -> list[Path]:
    return sorted(p for p in folder.glob("*.json") if not p.name.startswith("."))


def _unlink_older_than(paths, limit: float) -> None:
    for path in paths:
        try:
            if path.stat().st_mtime < limit:
                path.unlink()
        except OSError:
            pass


def _rmdir_if_empty(folder: Path) -> None:
    try:
        folder.rmdir()
    except OSError:
        pass


class Inbox:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or default_root()

    def folder(self, session: str) -> Path:
        if not UUID.match(session):
            raise ValueError("sessão inválida")
        return self.root / session

    def _ensure(self, folder: Path) -> None:
        for path in (self.root, folder):
            path.mkdir(parents=True, exist_ok=True)
            os.chmod(path, 0o700)

    def _session_folders(self) -> list[Path]:
        try:
            return [p for p in self.root.iterdir() if p.is_dir() and UUID.match(p.name)]
        except OSError:
            return []

    def add(self, session: str, text: str, source: str) -> Message:
        text = text.strip()
        if not text:
            raise ValueError("mensagem vazia")
        if len(text) > MAX_TEXT:
            raise ValueError(f"mensagem grande demais (até {MAX_TEXT} letras)")
        folder = self.folder(session)
        self._ensure(folder)
        message = Message(f"{time.time_ns()}-{secrets.token_hex(3)}", text, iso(time.time()), source)
        _write(folder / f"{message.id}.json", message.record())
        return message

    def pending(self, session: str) -> list[Path]:
        try:
            return _json_files(self.folder(session))
        except (ValueError, OSError):
            return []

    def messages(self, session: str, limit: int = SHOW_MESSAGES) -> list[Message]:
        try:
            folder = self.folder(session)
        except ValueError:
            return []
        found = [(path.name, _load(path, delivered=False)) for path in self.pending(session)]
        done = folder / DELIVERED
        if done.is_dir():
            found += [(path.name, _load(path, delivered=True)) for path in _json_files(done)[-limit:]]
        found.sort(key=lambda pair: pair[0])
        return [message for _name, message in found if message is not None][-limit:]

    def sessions_with_pending(self) -> list[str]:
        return [folder.name for folder in self._session_folders() if self.pending(folder.name)]

    def claim(self, session: str, via: str = VIA_RESUMED) -> list[tuple[Path, Message]]:
        done = self.folder(session) / DELIVERED
        taken: list[tuple[Path, Message]] = []
        for path in self.pending(session):
            done.mkdir(mode=0o700, exist_ok=True)
            target = done / path.name
            try:
                os.rename(path, target)
            except OSError:
                continue
            message = _load(target, delivered=False)
            if message is None:
                continue
            try:
                _write(target, dict(message.record(), delivered=iso(time.time()), via=via))
            except OSError:
                pass
            taken.append((target, message))
        return taken

    def release(self, session: str, taken: list[tuple[Path, Message]]) -> None:
        folder = self.folder(session)
        for path, message in taken:
            try:
                _write(folder / path.name, message.record())
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def prune(self, now: float | None = None) -> None:
        limit = (now or time.time()) - KEEP_DELIVERED_S
        for folder in self._session_folders():
            done = folder / DELIVERED
            if done.is_dir():
                _unlink_older_than(list(done.iterdir()), limit)
                _rmdir_if_empty(done)
            _unlink_older_than(list(folder.glob(RESUMED_MARK + "*")), limit)
            _rmdir_if_empty(folder)

    def mark_resumed(self, session: str) -> None:
        folder = self.folder(session)
        self._ensure(folder)
        _write(folder / RESUMED_MARK, {"time": time.time()})

    def resumed_at(self, session: str) -> float | None:
        try:
            return (self.folder(session) / RESUMED_MARK).stat().st_mtime
        except (ValueError, OSError):
            return None
