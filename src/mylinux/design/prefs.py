from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from mylinux.paths import CONFIG_DIR

FILE = CONFIG_DIR / "mylinux.json"

SYSTEM = "system"
THEMES = (SYSTEM, "dark", "light")
ACCENTS: tuple[tuple[str, str, str, str], ...] = (
    ("blue", "Azul", "#7d9bff", "#3d63e0"),
    ("green", "Verde", "#3ccf8e", "#14945a"),
    ("amber", "Âmbar", "#f5b547", "#b97a08"),
    ("violet", "Violeta", "#a98bff", "#6d48e0"),
    ("white", "Branco", "#f2f3f5", "#12141a"),
)


def _resolve(path: Path | None) -> Path:
    return path if path is not None else FILE


def load(path: Path | None = None) -> dict:
    try:
        data = json.loads(_resolve(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(data: dict, path: Path | None = None) -> None:
    target = _resolve(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".mylinux-", suffix=".json", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(temp, target)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


def update(key: str, value, path: Path | None = None) -> dict:
    data = load(path)
    if value is None:
        data.pop(key, None)
    else:
        data[key] = value
    save(data, path)
    return data


def theme(path: Path | None = None) -> str:
    value = load(path).get("theme")
    return value if value in THEMES else SYSTEM


def accent(path: Path | None = None) -> str:
    value = load(path).get("accent")
    return value if any(value == a[0] for a in ACCENTS) else SYSTEM


def accent_color(accent_id: str, dark: bool) -> str | None:
    for ident, _label, on_dark, on_light in ACCENTS:
        if ident == accent_id:
            return on_dark if dark else on_light
    return None
