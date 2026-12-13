from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from mylinux.paths import CONFIG_DIR, DATA_DIR

CONFIG_FILE = CONFIG_DIR / "mural.json"
STATE_DIR = DATA_DIR / "mural"
DEFAULT_BACKGROUND = "#000000"
BLACK = (0, 0, 0)


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    digits = value.lstrip("#")
    if len(digits) != 6:
        return BLACK
    try:
        red, green, blue = (int(digits[i : i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return BLACK
    return red, green, blue


@dataclass
class Config:
    wallpapers: dict[str, str] = field(default_factory=dict)
    background: str = DEFAULT_BACKGROUND
    auto: bool = False

    @property
    def background_rgb(self) -> tuple[int, int, int]:
        return _hex_to_rgb(self.background)

    @classmethod
    def load(cls) -> Config:
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        wallpapers = raw.get("wallpapers")
        return cls(
            wallpapers=dict(wallpapers) if isinstance(wallpapers, dict) else {},
            background=str(raw.get("background", DEFAULT_BACKGROUND)),
            auto=bool(raw.get("auto", False)),
        )

    def save(self) -> None:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
