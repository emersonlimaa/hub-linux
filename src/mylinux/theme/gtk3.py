from __future__ import annotations

import functools
import shutil
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from mylinux.theme import system
from mylinux.theme.color import Color, in_family, map_all_colors, map_colors, shift_family, tint
from mylinux.theme.palette import tint_strength

BASE = "Yaru-purple"
BASE_FALLBACK_ACCENT = "#7764d8"
HEADER = "/* Gerado pelo MyLinux a partir do Yaru-purple. Não edite. */\n"


class Gtk3ThemeError(RuntimeError):
    pass


def _bundle(name: str) -> tuple[Gio.Resource, str]:
    path = system.SYSTEM_THEMES / name / "gtk-3.0" / "gtk.gresource"
    if not path.exists():
        raise Gtk3ThemeError(f"o tema {name} (GTK 3) não está instalado")
    return Gio.Resource.load(str(path)), f"/com/ubuntu/themes/{name}/3.0"


def _assets(resource: Gio.Resource, root: str) -> dict[str, bytes]:
    try:
        children = resource.enumerate_children(f"{root}/assets/", Gio.ResourceLookupFlags.NONE)
    except GLib.Error:
        children = []
    return {
        child: resource.lookup_data(f"{root}/assets/{child}", Gio.ResourceLookupFlags.NONE).get_data()
        for child in children
    }


@functools.lru_cache(maxsize=4)
def _base(dark: bool) -> tuple[str, dict[str, bytes]]:
    resource, root = _bundle(system.with_dark(BASE, dark))
    css = resource.lookup_data(f"{root}/gtk.css", Gio.ResourceLookupFlags.NONE)
    return css.get_data().decode("utf-8"), _assets(resource, root)


def base_accent() -> Color:
    return system.yaru_variants().get(BASE) or Color.parse(BASE_FALLBACK_ACCENT)


def _recolor(accent: Color, tone: Color, amount: int) -> Callable[[Color], Color]:
    base = base_accent()
    strength = tint_strength(amount)

    def recolor(color: Color) -> Color:
        if color.is_neutral:
            return tint(color, tone, strength)
        if in_family(color, base):
            return shift_family(color, base, accent)
        return color

    return recolor


def _write_variant(folder: Path, css_name: str, dark: bool, recolor: Callable[[Color], Color]) -> None:
    css, assets = _base(dark)
    assets_dir = f"assets-{'dark' if dark else 'light'}"

    out_assets = folder / assets_dir
    out_assets.mkdir(parents=True, exist_ok=True)
    for name, data in assets.items():
        if name.endswith(".svg"):
            data = map_all_colors(data.decode("utf-8"), recolor).encode("utf-8")
        (out_assets / name).write_bytes(data)

    css = css.replace('url("assets/', f'url("{assets_dir}/')
    (folder / css_name).write_text(HEADER + map_colors(css, recolor), encoding="utf-8")


def build(theme_dir: Path, accent: Color, tone: Color, amount: int, dark: bool) -> None:
    folder = theme_dir / "gtk-3.0"
    folder.mkdir(parents=True, exist_ok=True)
    recolor = _recolor(accent, tone, amount)

    _write_variant(folder, "gtk.css", dark, recolor)
    _write_variant(folder, "gtk-dark.css", True, recolor)


def copy_gtk4(theme_dir: Path, accent: Color, dark: bool) -> None:
    name = system.nearest_yaru(accent)
    if name is None:
        return
    source = system.SYSTEM_THEMES / system.with_dark(name, dark) / "gtk-4.0"
    if not source.is_dir():
        return
    shutil.copytree(source, theme_dir / "gtk-4.0", dirs_exist_ok=True)
