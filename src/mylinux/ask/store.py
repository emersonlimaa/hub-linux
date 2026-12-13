from __future__ import annotations

import fcntl
import json
import os
import secrets
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

from mylinux.paths import DATA_DIR

MAX_ITEMS = 30
MAX_TEXT = 500
STUCK_S = 240

THINKING = "thinking"
OPENED = "open"
NOTHING = "nothing"
FAILED = "error"

PC = "pc"
PHONE = "phone"

STUCK_REPLY = "O pedido parou no meio (o MyLinux foi fechado ou reiniciado). Peça de novo."


class RequestError(Exception):
    pass


@dataclass
class Request:
    id: str
    text: str
    source: str
    created: int
    state: str = THINKING
    reply: str = ""
    opened: list[str] = field(default_factory=list)
    agent: bool = False
    finished: int = 0
    voice: bool = False
    ai: str = ""

    def summary(self) -> dict:
        return asdict(self)


@dataclass
class Store:
    folder: Path = field(default_factory=lambda: DATA_DIR / "ask")
    clock: object = time.time

    @property
    def index(self) -> Path:
        return self.folder / "requests.json"

    @contextmanager
    def _locked(self):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(self.folder / ".lock", "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def _read(self) -> list[Request]:
        try:
            raw = json.loads(self.index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        entries = raw.get("items", []) if isinstance(raw, dict) else []
        items = []
        for data in entries:
            try:
                items.append(Request(**data))
            except TypeError:
                continue
        return items

    def _write(self, items: list[Request]) -> None:
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.index.with_name(f".{self.index.name}.{os.getpid()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"items": [asdict(i) for i in items[:MAX_ITEMS]]}, handle, ensure_ascii=False)
        os.replace(tmp, self.index)

    def _now_ms(self) -> int:
        return int(self.clock() * 1000)

    def items(self, limit: int = MAX_ITEMS) -> list[Request]:
        now = self._now_ms()
        items = self._read()[:limit]
        for item in items:
            if item.state == THINKING and now - item.created > STUCK_S * 1000:
                item.state = FAILED
                item.reply = STUCK_REPLY
        return items

    def get(self, request_id: str) -> Request | None:
        return next((i for i in self.items() if i.id == request_id), None)

    def add(self, text: str, origin: str, voice: bool = False) -> Request:
        text = " ".join(text.split())
        if not text:
            raise RequestError("escreva o que abrir")
        if len(text) > MAX_TEXT:
            raise RequestError(f"pedido longo demais (até {MAX_TEXT} letras)")
        now = self._now_ms()
        item = Request(id=f"{now}-{secrets.token_hex(3)}", text=text, source=PHONE if origin == PHONE else PC,
                       created=now, voice=voice is True)
        with self._locked():
            self._write([item, *self._read()])
        return item

    def update(self, request_id: str, **changes) -> Request | None:
        with self._locked():
            items = self._read()
            item = next((i for i in items if i.id == request_id), None)
            if item is None:
                return None
            for key, value in changes.items():
                setattr(item, key, value)
            if changes.get("state", THINKING) != THINKING and not item.finished:
                item.finished = self._now_ms()
            self._write(items)
            return item

    def clear(self) -> int:
        with self._locked():
            count = len(self._read())
            self._write([])
        return count
