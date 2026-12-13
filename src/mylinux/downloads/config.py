from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

from mylinux.downloads.aria2 import Aria2
from mylinux.downloads.base import Connector, DownloadsError
from mylinux.downloads.qbittorrent import QBittorrent
from mylinux.downloads.transmission import Transmission

KINDS: dict[str, type[Connector]] = {kind.kind: kind for kind in (QBittorrent, Transmission, Aria2)}
PRIVATE_MODE = 0o600


def config_path() -> Path:
    from mylinux.paths import CONFIG_DIR

    return CONFIG_DIR / "downloads.json"


def connector_class(kind: str) -> type[Connector]:
    found = KINDS.get(kind)
    if found is None:
        raise DownloadsError("Esse tipo de gerenciador de downloads não existe.", 400)
    return found


def _entries(path: Path) -> list[dict]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    sources = raw.get("sources") if isinstance(raw, dict) else None
    return [entry for entry in sources or [] if isinstance(entry, dict)]


def load(path: Path | None = None) -> list[Connector]:
    connectors = []
    for entry in _entries(path or config_path()):
        kind = KINDS.get(str(entry.get("kind")))
        if kind is None or not entry.get("id"):
            continue
        try:
            connectors.append(kind.from_config(entry))
        except DownloadsError:
            continue
    return connectors


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, PRIVATE_MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as out:
        out.write(text)
    os.chmod(temporary, PRIVATE_MODE)
    os.replace(temporary, path)


def save(connectors: list[Connector], path: Path | None = None) -> None:
    data = {"sources": [connector.to_config() for connector in connectors]}
    _write_private(path or config_path(), json.dumps(data, ensure_ascii=False, indent=1))


def check(kind: str, values: dict) -> int:
    return len(connector_class(kind).from_values("check", values).transfers())


def add(kind: str, values: dict, path: Path | None = None) -> Connector:
    connectors = load(path)
    connector = connector_class(kind).create(f"{kind}-{uuid.uuid4().hex[:6]}", values)
    save([*connectors, connector], path)
    return connector


def remove(source_id: str, path: Path | None = None) -> bool:
    connectors = load(path)
    kept = [connector for connector in connectors if connector.id != source_id]
    if len(kept) == len(connectors):
        return False
    save(kept, path)
    return True
