from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from mylinux.theme import system


def _usable(path: Path) -> bool:
    from mylinux.theme import material

    return path.is_file() and material.readable(path)


def _primary_mural_image() -> Path | None:
    from mylinux.mural.config import Config as MuralConfig

    mural = MuralConfig.load()
    if not mural.wallpapers:
        return None
    try:
        from mylinux.mural.layout import read_monitors

        monitors = read_monitors()
        primary = next((m for m in monitors if m.primary), monitors[0])
        chosen = mural.wallpapers.get(primary.connector) or next(iter(mural.wallpapers.values()))
    except Exception:
        chosen = next(iter(mural.wallpapers.values()))
    return Path(chosen) if _usable(Path(chosen)) else None


def _gnome_background() -> Path | None:
    background = Gio.Settings.new("org.gnome.desktop.background")
    uri = background.get_string("picture-uri-dark" if system.is_dark() else "picture-uri")
    return Path(unquote(urlparse(uri).path)) if uri.startswith("file:") else None


def _is_mural_montage(path: Path) -> bool:
    from mylinux.mural.apply import SLOT_A, SLOT_B
    from mylinux.mural.config import STATE_DIR

    return path.parent == STATE_DIR and path.name in (SLOT_A, SLOT_B)


def current_wallpaper() -> Path | None:
    path = _gnome_background()
    if path is not None and _is_mural_montage(path):
        return _primary_mural_image() or (path if _usable(path) else None)
    if path is None or path.suffix.lower() == ".xml" or not _usable(path):
        return None
    return path
