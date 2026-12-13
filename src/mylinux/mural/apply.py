from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from mylinux.mural.compose import compose
from mylinux.mural.config import STATE_DIR, Config
from mylinux.mural.layout import Monitor, read_monitors

SCHEMA = "org.gnome.desktop.background"
SLOT_A = "mural-a.png"
SLOT_B = "mural-b.png"


class ApplyError(RuntimeError):
    pass


def _settings() -> Gio.Settings:
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(SCHEMA, True) is None:
        raise ApplyError(f"esquema {SCHEMA} não encontrado — isto é GNOME mesmo?")
    return Gio.Settings.new(SCHEMA)


def _slot_path(name: str) -> Path:
    return STATE_DIR / name


def _next_slot(settings: Gio.Settings) -> Path:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    slot_a = _slot_path(SLOT_A)
    return _slot_path(SLOT_B) if settings.get_string("picture-uri") == slot_a.as_uri() else slot_a


def _other_slot(slot: Path) -> Path:
    return _slot_path(SLOT_B if slot.name == SLOT_A else SLOT_A)


def apply_file(path: Path) -> None:
    settings = _settings()
    uri = path.as_uri()
    settings.set_string("picture-options", "spanned")
    settings.set_string("picture-uri", uri)
    settings.set_string("picture-uri-dark", uri)
    Gio.Settings.sync()


def render_and_apply(config: Config | None = None, monitors: list[Monitor] | None = None) -> Path:
    config = config or Config.load()
    if not config.wallpapers:
        raise ApplyError("nenhuma imagem configurada — use `mylinux mural set <conector> <arquivo>`")

    monitors = monitors or read_monitors()
    target = _next_slot(_settings())
    compose(monitors, config.wallpapers, config.background_rgb).save(target, "PNG", optimize=False)
    apply_file(target)
    try:
        _other_slot(target).unlink(missing_ok=True)
    except OSError:
        pass
    return target


def current_uri() -> str:
    try:
        return _settings().get_string("picture-uri")
    except ApplyError:
        return ""
