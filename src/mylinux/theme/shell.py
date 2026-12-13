from __future__ import annotations

import functools
import posixpath
import re
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from mylinux.theme.color import Color, map_colors, tint
from mylinux.theme.palette import Scheme, tint_strength

SOURCES = (
    (
        "/usr/share/gnome-shell/theme/Yaru/gnome-shell-theme.gresource",
        "/org/gnome/shell/theme/Yaru/gnome-shell-dark.css",
        "/org/gnome/shell/theme/Yaru/gnome-shell.css",
    ),
    (
        "/usr/share/gnome-shell/gnome-shell-theme.gresource",
        "/org/gnome/shell/theme/gnome-shell-dark.css",
        "/org/gnome/shell/theme/gnome-shell-light.css",
    ),
)

HEADER = (
    "/* Gerado pelo MyLinux a partir do tema do Shell do sistema. "
    "Não edite: as mudanças somem no próximo Aplicar. */\n"
)

_RELATIVE_URL = re.compile(r'url\((["\']?)(?!resource:|file:|data:|/)([^"\')]+)\1\)')


class ShellThemeError(RuntimeError):
    pass


def _read_resource(bundle: str, path: str) -> str | None:
    try:
        data = Gio.Resource.load(bundle).lookup_data(path, Gio.ResourceLookupFlags.NONE)
    except GLib.Error:
        return None
    return data.get_data().decode("utf-8")


@functools.lru_cache(maxsize=4)
def base_css(dark: bool) -> tuple[str, str]:
    for bundle, dark_path, light_path in SOURCES:
        if not Path(bundle).exists():
            continue
        path = dark_path if dark else light_path
        css = _read_resource(bundle, path)
        if css is not None:
            return css, posixpath.dirname(path)
    raise ShellThemeError("não achei o tema do GNOME Shell (gnome-shell-theme.gresource)")


def _absolute_urls(css: str, folder: str) -> str:
    return _RELATIVE_URL.sub(
        lambda m: f'url("resource://{posixpath.normpath(posixpath.join(folder, m.group(2)))}")',
        css,
    )


def build(scheme: Scheme, tone: Color, amount: int) -> str:
    css, folder = base_css(scheme.dark)
    css = _absolute_urls(css, folder)

    strength = tint_strength(amount)
    css = map_colors(css, lambda c: tint(c, tone, strength) if c.is_neutral else c)
    css = css.replace("-st-accent-fg-color", scheme.accent_fg.css())
    css = css.replace("-st-accent-color", scheme.accent.css())
    return HEADER + css
