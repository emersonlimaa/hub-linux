from __future__ import annotations

import re
import shlex
from io import BytesIO
from pathlib import Path

import gi
from gi.repository import GLib
from PIL import Image

from mylinux.paths import executable
from mylinux.routines.model import Routine, summary
from mylinux.webapps.model import clip_to_squircle, draw_initial, paste_centered, quote_exec_argument, touch_icon_theme

APPS_DIR = Path(GLib.get_user_data_dir()) / "applications"
ICONS_DIR = Path(GLib.get_user_data_dir()) / "icons" / "hicolor" / "256x256" / "apps"
PREFIX = "mylinux-routine-"
SIZE = 256
DEFAULT_COLOR = 0x1C71D8
TOP_LIGHTEN = 0.22
DESKTOP_GROUP = "Desktop Entry"
STOP_GROUP = "Desktop Action stop"


def desktop_id(routine_id: str) -> str:
    return f"{PREFIX}{routine_id}.desktop"


def icon_path(routine_id: str) -> Path:
    return ICONS_DIR / f"{PREFIX}{routine_id}.png"


def _quote(argument: str) -> str:
    if re.fullmatch(r"[A-Za-z0-9_./=:+-]+", argument):
        return argument
    return quote_exec_argument(argument)


def _command(*args: str) -> str:
    return " ".join(_quote(a) for a in [*shlex.split(executable()), "routine", *args])


def desktop_entry(routine: Routine) -> str:
    keyfile = GLib.KeyFile()
    keyfile.set_string(DESKTOP_GROUP, "Type", "Application")
    keyfile.set_string(DESKTOP_GROUP, "Name", routine.name)
    keyfile.set_string(DESKTOP_GROUP, "Comment", f"Rotina do MyLinux: {summary(routine)}")
    keyfile.set_string(DESKTOP_GROUP, "Exec", _command("start", routine.id))
    keyfile.set_string(DESKTOP_GROUP, "Icon", f"{PREFIX}{routine.id}")
    keyfile.set_boolean(DESKTOP_GROUP, "Terminal", False)
    keyfile.set_boolean(DESKTOP_GROUP, "StartupNotify", False)
    keyfile.set_string(DESKTOP_GROUP, "Categories", "Utility;")
    keyfile.set_string(DESKTOP_GROUP, "Actions", "stop;")
    keyfile.set_string(DESKTOP_GROUP, "X-MyLinux-Routine", routine.id)
    keyfile.set_string(STOP_GROUP, "Name", "Parar a rotina")
    keyfile.set_string(STOP_GROUP, "Exec", _command("stop"))
    return keyfile.to_data()[0]


def _rgb(color: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", color.strip())
    value = int(match.group(1), 16) if match else DEFAULT_COLOR
    return (value >> 16) & 255, (value >> 8) & 255, value & 255


def _gradient(color: str) -> Image.Image:
    bottom = _rgb(color)
    top = tuple(min(255, round(c + (255 - c) * TOP_LIGHTEN)) for c in bottom)
    column = Image.new("RGBA", (1, SIZE))
    for y in range(SIZE):
        t = y / (SIZE - 1)
        column.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,))
    return column.resize((SIZE, SIZE))


def _symbol(symbol_png: bytes | None) -> Image.Image | None:
    if not symbol_png:
        return None
    try:
        return Image.open(BytesIO(symbol_png)).convert("RGBA")
    except OSError:
        return None


def make_icon(routine: Routine, symbol_png: bytes | None) -> Image.Image:
    icon = _gradient(routine.color)
    symbol = _symbol(symbol_png)
    if symbol is not None:
        paste_centered(icon, symbol, 0.5)
    else:
        draw_initial(icon, routine.name, 0.5)
    return clip_to_squircle(icon)


def _white_glyph(png: bytes) -> bytes:
    glyph = Image.open(BytesIO(png)).convert("RGBA")
    white = Image.new("RGBA", glyph.size, (255, 255, 255, 0))
    white.putalpha(glyph.getchannel("A"))
    out = BytesIO()
    white.save(out, "PNG")
    return out.getvalue()


def _theme_svgs(icon_name: str) -> list[Path]:
    paths = []
    for base in (GLib.get_user_data_dir(), *GLib.get_system_data_dirs()):
        icons = Path(base) / "icons"
        paths += sorted(icons.glob(f"*/symbolic/*/{icon_name}.svg")) + sorted(icons.glob(f"*/scalable/*/{icon_name}.svg"))
    return paths


def theme_symbol(icon_name: str, size: int = SIZE) -> bytes | None:
    try:
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
    except (ImportError, ValueError):
        return None
    for path in _theme_svgs(icon_name):
        try:
            ok, data = GdkPixbuf.Pixbuf.new_from_file_at_size(str(path), size, size).save_to_bufferv("png", [], [])
        except GLib.Error:
            continue
        if ok:
            return _white_glyph(data)
    return None


def write(routine: Routine, symbol_png: bytes | None = None) -> None:
    if not routine.shortcut:
        remove(routine.id)
        return
    if symbol_png is not None or not icon_path(routine.id).exists():
        ICONS_DIR.mkdir(parents=True, exist_ok=True)
        make_icon(routine, symbol_png or theme_symbol(routine.icon)).save(icon_path(routine.id))
        touch_icon_theme(ICONS_DIR)
    APPS_DIR.mkdir(parents=True, exist_ok=True)
    (APPS_DIR / desktop_id(routine.id)).write_text(desktop_entry(routine), encoding="utf-8")


def remove(routine_id: str) -> None:
    (APPS_DIR / desktop_id(routine_id)).unlink(missing_ok=True)
    if icon_path(routine_id).exists():
        icon_path(routine_id).unlink()
        touch_icon_theme(ICONS_DIR)


def sync(routines: list[Routine]) -> None:
    keep = {r.id for r in routines if r.shortcut}
    for path in APPS_DIR.glob(f"{PREFIX}*.desktop"):
        routine_id = path.stem.removeprefix(PREFIX)
        if routine_id not in keep:
            remove(routine_id)
