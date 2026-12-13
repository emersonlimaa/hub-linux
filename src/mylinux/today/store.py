from __future__ import annotations

import json
import os
import re
import time
import unicodedata
import uuid
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from mylinux.today.settings import hidden_words

OPEN = "open"
DONE = "done"
DISMISSED = "dismissed"
REPLACED = "replaced"
ANSWERED = "answered"

TASK = "task"
AWAITING = "awaiting"
REPLY = "reply"
TYPES = (TASK, AWAITING, REPLY)

KEEP_CLOSED_DAYS = 14
SIMILAR_RATIO = 0.8
SAME_APP_RATIO = 0.75

PUSH_OF_COMMITS = re.compile(r"\bpush\b.*\b(commits?|github|origin)\b|\b(commits?|github)\b.*\bpush\b", re.IGNORECASE)
VERSION = re.compile(r"\b\d+(?:\.\d+){1,3}(?:[-(]\s*\d+\)?)?")
INSTALL_PREFIXES = ("instal", "atualiz", "install", "updat", "upgrad")
FILLER_WORDS = frozenset({
    "o", "a", "os", "as", "do", "da", "de", "no", "na", "pelo", "pela", "em", "celular", "versao", "nova", "app",
    "the", "to", "on", "in", "version", "new", "phone",
})


def normal(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.lower())
    plain = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", plain).split())


def similar(first: str, second: str) -> bool:
    return SequenceMatcher(None, normal(first), normal(second)).ratio() >= SIMILAR_RATIO


def _mentions(words: tuple[str, ...], texts: tuple[str, ...]) -> bool:
    wanted = [normal(word) for word in words if normal(word)]
    return any(word in normal(text or "") for text in texts for word in wanted)


def is_secret(project: str, *texts: str) -> bool:
    return _mentions(hidden_words(), (project, *texts))


def install_key(text: str) -> str | None:
    if not VERSION.search(text):
        return None
    words = [word for word in normal(VERSION.sub(" ", text)).split() if word not in FILLER_WORDS]
    if not words or not words[0].startswith(INSTALL_PREFIXES):
        return None
    return " ".join(["install", *words[1:]])


def highest_version(text: str) -> tuple[int, ...]:
    versions = [tuple(int(number) for number in re.findall(r"\d+", found)) for found in VERSION.findall(text)]
    return max(versions, default=())


def store_path() -> Path:
    from mylinux.paths import DATA_DIR

    return DATA_DIR / "today.json"


@dataclass
class Item:
    id: str
    project: str
    text: str
    command: str = ""
    session: str = ""
    created: float = 0.0
    state: str = OPEN
    closed_at: float = 0.0
    type: str = TASK

    @property
    def is_open(self) -> bool:
        return self.state == OPEN

    def set_state(self, state: str, when: float) -> None:
        self.state = state
        self.closed_at = when


@dataclass
class Run:
    project: str
    done: str
    time: float


@dataclass
class Reading:
    size: int = 0
    last: str = ""


def _records(raw, kind: type) -> list:
    if not isinstance(raw, list):
        return []
    names = set(kind.__dataclass_fields__)
    return [kind(**{key: value for key, value in entry.items() if key in names}) for entry in raw if isinstance(entry, dict)]


def _mapping(raw, kind: type) -> dict:
    if not isinstance(raw, dict):
        return {}
    names = set(kind.__dataclass_fields__)
    return {key: kind(**{k: v for k, v in entry.items() if k in names}) for key, entry in raw.items() if isinstance(entry, dict)}


@dataclass
class Store:
    items: list[Item] = field(default_factory=list)
    sessions: dict[str, Run] = field(default_factory=dict)
    readings: dict[str, Reading] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path | None = None) -> Store:
        try:
            raw = json.loads((path or store_path()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        try:
            return cls(_records(raw.get("items"), Item), _mapping(raw.get("sessions"), Run),
                       _mapping(raw.get("readings"), Reading))
        except TypeError:
            return cls()

    def save(self, path: Path | None = None) -> None:
        target = path or store_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        data = {
            "items": [asdict(item) for item in self.items],
            "sessions": {key: asdict(run) for key, run in self.sessions.items()},
            "readings": {key: asdict(reading) for key, reading in self.readings.items()},
        }
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, target)

    def open_items(self, project: str | None = None) -> list[Item]:
        return [item for item in self.items if item.is_open and (project is None or item.project == project)]

    def answered(self, session: str, when: float) -> None:
        for item in self.open_items():
            if item.type == REPLY and item.session == session and item.created < when:
                item.set_state(ANSWERED, when)

    def add(self, project: str, text: str, command: str, session: str, when: float | None = None,
            item_type: str = TASK) -> Item | None:
        text, command = text.strip(), command.strip()
        if not text or is_secret(project, text, command) or PUSH_OF_COMMITS.search(text):
            return None
        if self._repeats(project, text, command):
            return None
        item = Item(uuid.uuid4().hex[:10], project, text, command, session, when or time.time(),
                    type=item_type if item_type in TYPES else TASK)
        self.items.append(item)
        self.tidy()
        return item

    def _repeats(self, project: str, text: str, command: str) -> bool:
        versions = set(VERSION.findall(text))
        for item in self.open_items(project):
            others = set(VERSION.findall(item.text))
            other_version = bool(versions and others and versions != others)
            if similar(item.text, text) and not other_version:
                return True
        return bool(command) and any(item.command == command for item in self.open_items())

    def tidy(self) -> None:
        self._drop_hidden()
        self._dismiss_push_requests()
        self._replace_repeated_commands()
        self._replace_older_installs()

    def _drop_hidden(self) -> None:
        words = hidden_words()
        if not words:
            return
        self.items = [item for item in self.items if not _mentions(words, (item.project, item.text, item.command))]
        self.sessions = {key: run for key, run in self.sessions.items() if not _mentions(words, (run.project, run.done))}

    def _dismiss_push_requests(self) -> None:
        for item in self.open_items():
            if PUSH_OF_COMMITS.search(item.text):
                item.set_state(DISMISSED, time.time())

    def _replace_repeated_commands(self) -> None:
        seen: set[str] = set()
        for item in sorted(self.open_items(), key=lambda item: item.created):
            if not item.command:
                continue
            if item.command in seen:
                item.set_state(REPLACED, item.created)
            seen.add(item.command)

    def _replace_older_installs(self) -> None:
        ordered = sorted(self.open_items(), key=lambda item: item.created)
        for index, older in enumerate(ordered):
            key = install_key(older.text)
            if not key:
                continue
            for newer in ordered[index + 1:]:
                if newer.is_open and _same_install(older, key, newer) and highest_version(newer.text) >= highest_version(older.text):
                    older.set_state(REPLACED, newer.created)
                    break

    def close(self, item_id: str, state: str = DONE, when: float | None = None) -> bool:
        for item in self.items:
            if item.id == item_id and item.is_open:
                item.set_state(state, when or time.time())
                return True
        return False

    def reopen(self, item_id: str) -> bool:
        for item in self.items:
            if item.id == item_id and not item.is_open:
                item.set_state(OPEN, 0.0)
                return True
        return False

    def prune(self, now: float | None = None, days: int = KEEP_CLOSED_DAYS) -> None:
        limit = (now or time.time()) - days * 86400
        self.items = [item for item in self.items if item.is_open or item.closed_at >= limit]
        self.sessions = {key: run for key, run in self.sessions.items() if run.time >= limit}


def _same_install(older: Item, key: str, newer: Item) -> bool:
    other = install_key(newer.text)
    if not other:
        return False
    return SequenceMatcher(None, key, other).ratio() >= SAME_APP_RATIO or newer.project == older.project
