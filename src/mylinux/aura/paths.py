from __future__ import annotations

from pathlib import Path

from gi.repository import GLib

from mylinux.paths import CACHE_DIR, CONFIG_DIR, DATA_DIR


def _user_videos_dir() -> Path:
    videos = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_VIDEOS)
    return Path(videos) if videos else Path.home() / "Videos"


CONFIG = CONFIG_DIR / "aura"
CACHE = CACHE_DIR / "aura"
DATA = DATA_DIR / "aura"

ACTIVE = CONFIG / "active.json"
SETTINGS = CONFIG / "settings.json"
VIDEOS = CONFIG / "videos.json"
STATE = CACHE / "state.json"
THUMBNAILS = CACHE / "thumbnails"
PHOTOS3D = DATA / "photos3d"
VIDEO_FOLDER = _user_videos_dir() / "Aura"

SHADERS = Path(__file__).with_name("shaders")
PACKAGE_DATA = Path(__file__).with_name("data")
