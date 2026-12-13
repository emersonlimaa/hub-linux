from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "gemma4:12b-it-qat"


def settings_path() -> Path:
    from mylinux.paths import CONFIG_DIR

    return CONFIG_DIR / "today.json"


def _strings(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


@dataclass
class TodaySettings:
    folders: list[str] = field(default_factory=list)
    ollama_url: str = DEFAULT_OLLAMA_URL
    model: str = DEFAULT_MODEL
    hidden: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path | None = None) -> TodaySettings:
        try:
            raw = json.loads((path or settings_path()).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        return cls(
            folders=_strings(raw.get("folders")),
            ollama_url=_text(raw.get("ollama_url")).rstrip("/") or DEFAULT_OLLAMA_URL,
            model=_text(raw.get("model")) or DEFAULT_MODEL,
            hidden=_strings(raw.get("hidden")),
        )

    def save(self, path: Path | None = None) -> None:
        target = path or settings_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, target)

    def folder_paths(self) -> list[Path]:
        return [Path(folder).expanduser() for folder in self.folders]


_hidden_cache: tuple[tuple[Path, int], tuple[str, ...]] | None = None


def hidden_words(path: Path | None = None) -> tuple[str, ...]:
    global _hidden_cache
    target = path or settings_path()
    try:
        stamp = (target, target.stat().st_mtime_ns)
    except OSError:
        return ()
    if _hidden_cache is None or _hidden_cache[0] != stamp:
        _hidden_cache = (stamp, tuple(TodaySettings.load(target).hidden))
    return _hidden_cache[1]
