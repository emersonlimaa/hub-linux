from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from mylinux.shell import enable_extension, extension_info
from mylinux.theme.color import Color, accent_distance

INTERFACE = "org.gnome.desktop.interface"
USER_THEME = "org.gnome.shell.extensions.user-theme"
USER_THEME_UUID = "user-theme@gnome-shell-extensions.gcampax.github.com"

USER_THEME_ACTIVE = "active"
USER_THEME_DISABLED = "disabled"
USER_THEME_MISSING = "missing"
SHELL_EXTENSION_ENABLED = 1

THEMES_DIR = Path(GLib.get_user_data_dir()) / "themes"
SYSTEM_THEMES = Path("/usr/share/themes")
SYSTEM_ICONS = Path("/usr/share/icons")

GNOME_ACCENTS = {
    "blue": "#0073e5",
    "teal": "#308280",
    "green": "#4b8501",
    "yellow": "#c88800",
    "orange": "#e95420",
    "red": "#da3450",
    "pink": "#b34cb3",
    "purple": "#7764d8",
    "slate": "#657b69",
}

UBUNTU_ORANGE = "#e95420"


def interface() -> Gio.Settings:
    return Gio.Settings.new(INTERFACE)


def is_dark() -> bool:
    return interface().get_string("color-scheme") == "prefer-dark"


def current_accent() -> str:
    try:
        name = interface().get_string("accent-color")
    except Exception:
        return GNOME_ACCENTS["purple"]
    return GNOME_ACCENTS.get(name, GNOME_ACCENTS["blue"])


def nearest_gnome_accent(accent: Color) -> str:
    return min(GNOME_ACCENTS, key=lambda name: accent_distance(accent, Color.parse(GNOME_ACCENTS[name])))


def _yaru_accent(index: Path) -> Color | None:
    keyfile = GLib.KeyFile()
    try:
        keyfile.load_from_file(str(index), GLib.KeyFileFlags.NONE)
        value = keyfile.get_string("X-GNOME-Metatheme", "X-Yaru-Accent-Color").strip()
    except GLib.Error:
        return None
    if not value and index.parent.name == "Yaru":
        value = UBUNTU_ORANGE
    try:
        return Color.parse(value)
    except ValueError:
        return None


def yaru_variants() -> dict[str, Color]:
    found: dict[str, Color] = {}
    for index in sorted(SYSTEM_THEMES.glob("Yaru*/index.theme")):
        name = index.parent.name
        if name.endswith("-dark") or "hdpi" in name:
            continue
        accent = _yaru_accent(index)
        if accent is not None:
            found[name] = accent
    return found


def nearest_yaru(accent: Color) -> str | None:
    variants = yaru_variants()
    if not variants:
        return None
    return min(variants, key=lambda name: accent_distance(accent, variants[name]))


def with_dark(name: str, dark: bool) -> str:
    return f"{name}-dark" if dark else name


def yaru_icon_theme(accent: Color, dark: bool) -> str | None:
    base = nearest_yaru(accent)
    if base is None:
        return None
    name = with_dark(base, dark)
    return name if (SYSTEM_ICONS / name).is_dir() else None


def follow_yaru(original: str, dark: bool, folder: Path) -> str:
    if not original.startswith("Yaru"):
        return original
    name = with_dark(original.removesuffix("-dark"), dark)
    return name if (folder / name).is_dir() else original


def _extension_dirs() -> list[Path]:
    return [
        Path(GLib.get_user_data_dir()) / "gnome-shell" / "extensions" / USER_THEME_UUID,
        *(Path(d) / "gnome-shell" / "extensions" / USER_THEME_UUID for d in GLib.get_system_data_dirs()),
    ]


def _bundled_user_theme_schema(default: Gio.SettingsSchemaSource | None) -> Gio.SettingsSchema | None:
    for folder in _extension_dirs():
        schemas = folder / "schemas"
        if not (schemas / "gschemas.compiled").exists():
            continue
        try:
            source = Gio.SettingsSchemaSource.new_from_directory(str(schemas), default, False)
        except GLib.Error:
            continue
        schema = source.lookup(USER_THEME, False)
        if schema is not None:
            return schema
    return None


def user_theme_settings() -> Gio.Settings | None:
    default = Gio.SettingsSchemaSource.get_default()
    if default is not None and default.lookup(USER_THEME, True) is not None:
        return Gio.Settings.new(USER_THEME)
    schema = _bundled_user_theme_schema(default)
    return Gio.Settings.new_full(schema, None, None) if schema is not None else None


def user_theme_state() -> str:
    info = extension_info(USER_THEME_UUID)
    if info:
        enabled = int(info.get("state", 0)) == SHELL_EXTENSION_ENABLED
        return USER_THEME_ACTIVE if enabled else USER_THEME_DISABLED
    return USER_THEME_DISABLED if user_theme_settings() is not None else USER_THEME_MISSING


def enable_user_theme() -> bool:
    return enable_extension(USER_THEME_UUID)
