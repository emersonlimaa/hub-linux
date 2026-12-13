from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from gi.repository import GLib

PATHS = ("xdg-config/gtk-3.0:ro", "xdg-config/gtk-4.0:ro", "xdg-data/themes:ro")
OVERRIDES = Path(GLib.get_user_data_dir()) / "flatpak" / "overrides" / "global"


def available() -> bool:
    return shutil.which("flatpak") is not None


def grant() -> bool:
    if not available():
        return False
    result = subprocess.run(
        ["flatpak", "override", "--user", *(f"--filesystem={p}" for p in PATHS)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0


def _drop_empty_context(keyfile: GLib.KeyFile) -> None:
    keyfile.remove_key("Context", "filesystems")
    if not keyfile.get_keys("Context")[0]:
        keyfile.remove_group("Context")


def revoke() -> None:
    if not OVERRIDES.exists():
        return

    keyfile = GLib.KeyFile()
    try:
        keyfile.load_from_file(str(OVERRIDES), GLib.KeyFileFlags.KEEP_COMMENTS)
        current = keyfile.get_string_list("Context", "filesystems")
    except GLib.Error:
        return

    kept = [entry for entry in current if entry not in PATHS]
    if kept == current:
        return

    if kept:
        keyfile.set_string_list("Context", "filesystems", kept)
    else:
        _drop_empty_context(keyfile)

    if not keyfile.get_groups()[0]:
        OVERRIDES.unlink()
        return
    keyfile.save_to_file(str(OVERRIDES))
