from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from gi.repository import GLib

from mylinux.paths import CONFIG_DIR

CONFIG_FILE = CONFIG_DIR / "wallpapers.json"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
FOLDER_NAME = "Papéis de parede"


def default_folder() -> Path:
    pictures = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
    return Path(pictures or Path.home() / "Pictures") / FOLDER_NAME


@dataclass
class WallConfig:
    folder: str = ""
    rotate: bool = False
    interval: int = 30
    shuffle: bool = True
    last_change: float = 0.0
    last_image: str = ""

    @property
    def folder_path(self) -> Path:
        return Path(self.folder) if self.folder else default_folder()

    @classmethod
    def load(cls) -> WallConfig:
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        known = cls.__dataclass_fields__
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self) -> None:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")


def images(folder: Path) -> list[Path]:
    try:
        found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES]
    except OSError:
        return []
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)
