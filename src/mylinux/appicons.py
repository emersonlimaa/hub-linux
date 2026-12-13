from __future__ import annotations

import configparser
import re
from functools import lru_cache
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

from mylinux.routines.launch import desktop_info  # noqa: E402


def _bases() -> list[Path]:
    return [Path(GLib.get_user_data_dir()), *(Path(d) for d in GLib.get_system_data_dirs())]


def _current_theme() -> str:
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup("org.gnome.desktop.interface", True) is None:
        return ""
    return Gio.Settings.new("org.gnome.desktop.interface").get_string("icon-theme")


def themes(start: str | None = None) -> list[str]:
    order: list[str] = []
    pending = [start if start is not None else _current_theme(), "Yaru", "Adwaita", "hicolor"]
    while pending:
        name = pending.pop(0)
        if not name or name in order:
            continue
        order.append(name)
        for base in _bases():
            index = base / "icons" / name / "index.theme"
            if index.is_file():
                parser = configparser.ConfigParser(interpolation=None, strict=False)
                try:
                    parser.read(index, encoding="utf-8")
                except (configparser.Error, UnicodeDecodeError):
                    break
                inherits = parser.get("Icon Theme", "Inherits", fallback="")
                pending[0:0] = [t.strip() for t in inherits.split(",") if t.strip()]
                break
    return order


def _score(path: Path) -> int:
    folder = path.parent.parent.name
    if folder.startswith("scalable"):
        return 1000
    match = re.match(r"(\d+)x\d+(@(\d+)x?)?", folder)
    if not match:
        return 0
    size = int(match.group(1)) * int(match.group(3) or 1)
    return min(size, 512)


@lru_cache(maxsize=512)
def find(name: str) -> str | None:
    if name.startswith("/"):
        return name if Path(name).is_file() else None
    for theme in themes():
        found = []
        for base in _bases():
            folder = base / "icons" / theme
            if folder.is_dir():
                found += [p for ext in ("png", "svg") for p in folder.glob(f"*/*/{name}.{ext}")]
        if found:
            return str(max(found, key=_score))
    for base in _bases():
        for ext in ("png", "svg", "xpm"):
            pixmap = base / "pixmaps" / f"{name}.{ext}"
            if pixmap.is_file():
                return str(pixmap)
    return None


def png(app_id: str, size: int = 96) -> bytes | None:
    info = desktop_info(app_id)
    icon = info.get_icon() if info else None
    path = None
    if isinstance(icon, Gio.FileIcon):
        path = icon.get_file().get_path()
    elif isinstance(icon, Gio.ThemedIcon):
        path = next((p for p in (find(n) for n in icon.get_names()) if p), None)
    if not path:
        return None
    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
        ok, data = pixbuf.save_to_bufferv("png", [], [])
    except GLib.Error:
        return None
    return bytes(data) if ok else None
