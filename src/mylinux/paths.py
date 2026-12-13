from __future__ import annotations

import shutil
import sys
from pathlib import Path

from gi.repository import GLib

CONFIG_DIR = Path(GLib.get_user_config_dir()) / "mylinux"
DATA_DIR = Path(GLib.get_user_data_dir()) / "mylinux"
CACHE_DIR = Path(GLib.get_user_cache_dir()) / "mylinux"


def executable() -> str:
    found = shutil.which("mylinux")
    return found if found else f"{sys.executable} -m mylinux"
