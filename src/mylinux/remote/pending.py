from __future__ import annotations

import json
import time

from mylinux.paths import CACHE_DIR
from mylinux.remote.config import write_private

PENDING_FILE = CACHE_DIR / "remote-pairing.json"


def save(device: str, code: str, until: float) -> None:
    PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
    write_private(PENDING_FILE, json.dumps({"device": device, "code": code, "until": until}))


def clear() -> None:
    PENDING_FILE.unlink(missing_ok=True)


def load_fresh() -> dict | None:
    try:
        data = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("until", 0) > time.time() else None
