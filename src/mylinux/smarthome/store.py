from __future__ import annotations

import json
import os
from pathlib import Path

Stamp = tuple[int, int, int]


def providers_path() -> Path:
    from mylinux.paths import CONFIG_DIR

    return CONFIG_DIR / "smarthome" / "providers.json"


def stamp(path: Path) -> Stamp | None:
    try:
        info = path.stat()
    except OSError:
        return None
    return info.st_ino, info.st_mtime_ns, info.st_size


def read(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    entries = data.get("providers") if isinstance(data, dict) else None
    return [entry for entry in entries or []
            if isinstance(entry, dict) and isinstance(entry.get("kind"), str) and isinstance(entry.get("config"), dict)]


def write(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    temp = path.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump({"providers": entries}, out, ensure_ascii=False, indent=1)
    os.replace(temp, path)
