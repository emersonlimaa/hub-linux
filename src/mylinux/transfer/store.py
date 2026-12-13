from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path

from mylinux.paths import CONFIG_DIR, DATA_DIR

MAX_ITEMS = 100
MAX_TEXT = 256 * 1024
MAX_IMAGE = 20 * 1024 * 1024
PREVIEW = 400
TEXT = "text"
IMAGE = "image"

IMAGE_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}


class TransferError(Exception):
    pass


@dataclass
class Item:
    id: str
    type: str
    source: str
    created: int
    hash: str
    size: int
    text: str = ""
    file: str = ""
    mime: str = ""

    def summary(self) -> dict:
        data = {"id": self.id, "type": self.type, "source": self.source, "created": self.created, "size": self.size}
        if self.type == TEXT:
            data["text"] = self.text[:PREVIEW]
            data["complete"] = len(self.text) <= PREVIEW
        else:
            data["mime"] = self.mime
        return data


@dataclass
class Settings:
    store_pc_copies: bool = False

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        try:
            data = json.loads((path or settings_path()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(store_pc_copies=bool(data.get("store_pc_copies", False)))

    def save(self, path: Path | None = None) -> None:
        _write_json(path or settings_path(), asdict(self))


def settings_path() -> Path:
    return CONFIG_DIR / "transfer.json"


def _write_private(path: Path, data: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    _write_private(tmp, json.dumps(data, ensure_ascii=False).encode("utf-8"))
    os.replace(tmp, path)


def text_hash(text: str) -> str:
    return "t:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def image_hash(data: bytes) -> str:
    return "i:" + hashlib.sha256(data).hexdigest()


def sniff_image(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


@dataclass
class Store:
    folder: Path = field(default_factory=lambda: DATA_DIR / "transfer")
    clock: object = time.time

    @property
    def index(self) -> Path:
        return self.folder / "items.json"

    @contextmanager
    def _locked(self):
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(self.folder / ".lock", "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

    def _raw(self) -> dict:
        try:
            raw = json.loads(self.index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def _read(self) -> list[Item]:
        items = []
        for data in self._raw().get("items", []):
            try:
                items.append(Item(**data))
            except TypeError:
                continue
        return items

    def _write(self, items: list[Item]) -> None:
        _write_json(self.index, {"version": self._next_version(), "items": [asdict(i) for i in items]})

    def _next_version(self) -> str:
        return f"{self._now()}-{secrets.token_hex(3)}"

    def items(self) -> list[Item]:
        return self._read()

    def version(self) -> str:
        return str(self._raw().get("version", ""))

    def get(self, item_id: str) -> Item | None:
        return next((i for i in self._read() if i.id == item_id), None)

    def image_path(self, item: Item) -> Path:
        return self.folder / item.file

    def add_text(self, text: str, source: str) -> Item:
        if not text or not text.strip():
            raise TransferError("texto vazio")
        size = len(text.encode("utf-8"))
        if size > MAX_TEXT:
            raise TransferError(f"texto grande demais ({size // 1024} KB; o limite é {MAX_TEXT // 1024} KB)")
        return self._add(Item(self._new_id(), TEXT, source, self._now(), text_hash(text), size, text=text))

    def add_image(self, data: bytes, source: str) -> Item:
        mime = sniff_image(data)
        if mime is None:
            raise TransferError("não é uma imagem PNG, JPEG ou WebP")
        if len(data) > MAX_IMAGE:
            raise TransferError(f"imagem grande demais ({len(data) // (1024 * 1024)} MB; o limite é 20 MB)")
        item_id = self._new_id()
        item = Item(item_id, IMAGE, source, self._now(), image_hash(data), len(data),
                    file=item_id + IMAGE_TYPES[mime], mime=mime)
        return self._add(item, data)

    def _add(self, item: Item, data: bytes | None = None) -> Item:
        with self._locked():
            items = self._read()
            same = next((i for i in items if i.hash == item.hash), None)
            if same is not None:
                return self._raise_existing(items, same, item.created)
            if data is not None:
                _write_private(self.folder / item.file, data)
            items.insert(0, item)
            for old in items[MAX_ITEMS:]:
                self._drop_file(old)
            self._write(items[:MAX_ITEMS])
            return item

    def _raise_existing(self, items: list[Item], same: Item, created: int) -> Item:
        if items[0] is same:
            return same
        items.remove(same)
        same.created = created
        items.insert(0, same)
        self._write(items)
        return same

    def delete(self, item_id: str) -> bool:
        with self._locked():
            items = self._read()
            item = next((i for i in items if i.id == item_id), None)
            if item is None:
                return False
            items.remove(item)
            self._drop_file(item)
            self._write(items)
            return True

    def clear(self) -> int:
        with self._locked():
            items = self._read()
            for item in items:
                self._drop_file(item)
            self._write([])
            return len(items)

    def _drop_file(self, item: Item) -> None:
        if item.file:
            (self.folder / item.file).unlink(missing_ok=True)

    def _now(self) -> int:
        return int(self.clock() * 1000)

    @staticmethod
    def _new_id() -> str:
        return secrets.token_hex(6)
