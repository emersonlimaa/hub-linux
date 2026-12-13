from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from mylinux.theme import material

APP = "org.gnome.Ptyxis"
PROFILE = "org.gnome.Ptyxis.Profile"
NAME = "mylinux"
DISPLAY_NAME = "MyLinux"
PALETTES_DIR = Path(GLib.get_user_data_dir()) / APP / "palettes"


def available() -> bool:
    source = Gio.SettingsSchemaSource.get_default()
    return source is not None and source.lookup(APP, True) is not None and source.lookup(PROFILE, True) is not None


def _profiles() -> list[Gio.Settings]:
    uuids = Gio.Settings.new(APP).get_strv("profile-uuids")
    return [Gio.Settings.new_with_path(PROFILE, f"/org/gnome/Ptyxis/Profiles/{uuid}/") for uuid in uuids]


def palette_file(p: material.Palettes) -> str:
    lines = ["[Palette]", f"Name={DISPLAY_NAME}", ""]
    for section, dark in (("Light", False), ("Dark", True)):
        lines.append(f"[{section}]")
        lines += [f"{key}={value}" for key, value in material.terminal(p, dark).items()]
        lines.append("")
    return "\n".join(lines)


def _palette_path() -> Path:
    return PALETTES_DIR / f"{NAME}.palette"


def is_installed() -> bool:
    return _palette_path().exists()


def apply(p: material.Palettes) -> dict[str, str]:
    PALETTES_DIR.mkdir(parents=True, exist_ok=True)
    _palette_path().write_text(palette_file(p), encoding="utf-8")

    before = {}
    for profile in _profiles():
        current = profile.get_string("palette")
        before[profile.props.path] = current
        if current == NAME:
            profile.reset("palette")
        profile.set_string("palette", NAME)
    Gio.Settings.sync()
    return before


def restore(before: dict[str, str]) -> None:
    for profile in _profiles():
        previous = before.get(profile.props.path)
        if previous and previous != NAME:
            profile.set_string("palette", previous)
        elif profile.get_string("palette") == NAME:
            profile.reset("palette")
    Gio.Settings.sync()
    _palette_path().unlink(missing_ok=True)
