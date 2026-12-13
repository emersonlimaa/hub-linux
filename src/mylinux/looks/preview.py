from __future__ import annotations

from pathlib import Path

from gi.repository import GLib
from PIL import Image, ImageDraw, ImageOps

from mylinux.dock.appearance import HIDDEN, HIDES_FOR_WINDOWS
from mylinux.looks.catalog import Look
from mylinux.screen import panel as top_panel
from mylinux.theme.color import Color, tint
from mylinux.theme.palette import Scheme, scheme

PACKAGED = Path(__file__).resolve().parent / "previews"
CACHE = Path(GLib.get_user_cache_dir()) / "mylinux" / "previews"
SIZE = (640, 360)
SCREEN = (1920, 1080)
BAR_HEIGHT = 12
DOCK_BASE = "#202024"

STYLE_FILL = {
    "theme": (28, 28, 32, 225),
    "dark": (0, 0, 0, 115),
    "light": (255, 255, 255, 205),
    "glass": (255, 255, 255, 40),
    "transparent": (0, 0, 0, 0),
}
DEFAULT_FILL = STYLE_FILL["dark"]


class _PreviewScreen:
    connector = "preview"
    width, height = SCREEN
    primary = True


def path_for(look: Look) -> Path:
    packaged = PACKAGED / f"{look.id}.jpg"
    if look.builtin and packaged.exists():
        return packaged
    target = cached_path(look)
    if not target.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        draw(look).save(target)
    return target


def cached_path(look: Look) -> Path:
    return CACHE / f"{look.id}.png"


def _background(look: Look) -> Image.Image:
    for source in (look.wallpaper.get("mural") or {}).values():
        try:
            with Image.open(source) as image:
                return ImageOps.fit(image.convert("RGB"), SIZE)
        except OSError:
            continue
    from mylinux.looks.wallpaper import render

    return render(look, SIZE)


def _with_alpha(color: Color, opacity: float) -> tuple[int, int, int, int]:
    return (*color.rgb255(), round(255 * opacity))


def _draw_bar(pen: ImageDraw.ImageDraw, look: Look, colors: Scheme) -> None:
    style = look.panel.get("style", top_panel.DEFAULT)
    fill = _with_alpha(colors["headerbar-bg-color"], float(look.panel.get("opacity", 1.0)))
    width = SIZE[0]
    if style == top_panel.DEFAULT:
        pen.rectangle([0, 0, width, BAR_HEIGHT], fill=(0, 0, 0, 255) if look.dark else (255, 255, 255, 255))
    elif style == top_panel.COLOR:
        pen.rectangle([0, 0, width, BAR_HEIGHT], fill=fill)
    elif style == top_panel.FLOATING:
        pen.rounded_rectangle([5, 3, width - 5, BAR_HEIGHT + 3], radius=5, fill=fill)


def _draw_dock(pen: ImageDraw.ImageDraw, look: Look) -> None:
    dock = look.dock or {}
    if dock.get("visibility", HIDES_FOR_WINDOWS) == HIDDEN:
        return
    width, height = SIZE
    scale_y = height / SCREEN[1]
    thickness = int(dock.get("icon_size", 48)) * scale_y * 1.3
    fill = _with_alpha(tint(Color.parse(DOCK_BASE), Color.parse(look.tone), 0.4), float(dock.get("opacity", 0.8)))
    extend = dock.get("extend")
    if dock.get("position", "BOTTOM") == "LEFT":
        top = BAR_HEIGHT if extend else height * 0.2
        bottom = height - (0 if extend else height * 0.2)
        pen.rectangle([0, top, thickness, bottom], fill=fill)
        return
    length = width if extend else width * 0.42
    left = (width - length) / 2
    pen.rounded_rectangle([left, height - thickness - 4, left + length, height - 4], radius=8, fill=fill)


def _draw_widgets(pen: ImageDraw.ImageDraw, look: Look, accent: str) -> None:
    from mylinux.looks.apply import place_widgets
    from mylinux.widgets import model

    sx, sy = SIZE[0] / SCREEN[0], SIZE[1] / SCREEN[1]
    for widget in place_widgets(look, [_PreviewScreen()]):
        w, h = model.ESTIMATED_SIZE[widget["type"]]
        w, h = w * widget["scale"] * sx, h * widget["scale"] * sy
        x, y = widget["x"] * sx, widget["y"] * sy
        pen.rounded_rectangle([x, y, x + w, y + h], radius=6, fill=STYLE_FILL.get(widget["style"], DEFAULT_FILL))
        pen.rounded_rectangle([x + 8, y + h / 2 - 2, x + w * 0.6, y + h / 2 + 2], radius=2, fill=accent)


def draw(look: Look) -> Image.Image:
    image = _background(look).convert("RGBA")
    layer = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)
    colors = scheme(look.accent, look.tone, look.amount, look.dark)

    _draw_bar(pen, look, colors)
    _draw_dock(pen, look)
    _draw_widgets(pen, look, colors.accent.hex())

    image.alpha_composite(layer)
    return image.convert("RGB")
