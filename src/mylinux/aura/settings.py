from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from mylinux.aura import paths
from mylinux.aura.files import read_json, write_json

FRAME_RATES = (30, 60)
MOUSE_RANGE = (0.0, 2.0)


@dataclass
class Settings:
    fps: int = 30
    mouse: float = 1.0
    pause_maximized: bool = True
    pause_game: bool = True

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        data = read_json(path or paths.SETTINGS)
        if not isinstance(data, dict):
            return cls()
        default = cls()
        return cls(
            fps=_valid_fps(data.get("fps"), default.fps),
            mouse=_valid_mouse(data.get("mouse"), default.mouse),
            pause_maximized=data.get("pause_maximized") is not False,
            pause_game=data.get("pause_game") is not False,
        )

    def save(self, path: Path | None = None) -> None:
        write_json(path or paths.SETTINGS, asdict(self))

    def for_engine(self) -> dict:
        return {
            "fps": self.fps,
            "mouse": self.mouse,
            "pause": {"maximized": self.pause_maximized, "game": self.pause_game},
        }


def _valid_fps(value, default: int) -> int:
    return value if value in FRAME_RATES else default


def _valid_mouse(value, default: float) -> float:
    low, high = MOUSE_RANGE
    if isinstance(value, (int, float)) and low <= value <= high:
        return float(value)
    return default
