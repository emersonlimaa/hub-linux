from __future__ import annotations

import json
import os
from pathlib import Path


def builtin_config_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / ".claude"


def default_config_dir(home: Path | None = None) -> Path:
    configured = os.environ.get("CLAUDE_CONFIG_DIR")
    return Path(configured).expanduser() if configured else builtin_config_dir(home)


def settings_path() -> Path:
    from mylinux.paths import CONFIG_DIR

    return CONFIG_DIR / "claude.json"


def extra_config_dirs(settings: Path | None = None) -> list[Path]:
    try:
        data = json.loads((settings or settings_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    listed = data.get("config_dirs") if isinstance(data, dict) else None
    if not isinstance(listed, list):
        return []
    paths = [Path(item).expanduser() for item in listed if isinstance(item, str) and item.strip()]
    return [path for path in paths if path.is_dir()]


def config_dirs(home: Path | None = None, settings: Path | None = None) -> list[Path]:
    found: list[Path] = []
    for path in (default_config_dir(home), *extra_config_dirs(settings)):
        if path not in found:
            found.append(path)
    return found


def config_key(config_dir: Path, home: Path | None = None) -> str:
    return "" if config_dir == builtin_config_dir(home) else str(config_dir)


def config_dir_for(key: str, home: Path | None = None) -> Path:
    return Path(key) if key else builtin_config_dir(home)
