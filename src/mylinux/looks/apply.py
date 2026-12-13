from __future__ import annotations

import copy
import json
import logging
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from mylinux import shell
from mylinux.dock import appearance
from mylinux.dock.appearance import DOCK_SCHEMA
from mylinux.looks.catalog import DEFAULT_BUTTONS, Look, new_id, save_user_look
from mylinux.paths import DATA_DIR

log = logging.getLogger("mylinux.looks")

BACKUP_FILE = DATA_DIR / "look-backup.json"
WALLPAPER_DIR = DATA_DIR / "looks"
WALLPAPER_VERSION = 1

INTERFACE_SCHEMA = "org.gnome.desktop.interface"
WM_SCHEMA = "org.gnome.desktop.wm.preferences"
BACKGROUND_SCHEMA = "org.gnome.desktop.background"

PARTS = {
    "colors": ("Cores", "Cor de destaque, tom do fundo e modo claro/escuro"),
    "screen": ("Barra superior e janelas", "Estilo da barra, relógio e botões das janelas"),
    "dock": ("Dock", "Posição, tamanho, quando aparece e transparência"),
    "widgets": ("Widgets", "Troca os widgets da área de trabalho pelos do tema"),
    "wallpaper": ("Papel de parede", "Em todas as telas (\"Voltar ao anterior\" traz de volta os de agora)"),
}

DOCK_KEYS = (
    "dock-position",
    "dash-max-icon-size",
    "dock-fixed",
    "autohide",
    "intellihide",
    "extend-height",
    "transparency-mode",
    "background-opacity",
    "custom-background-color",
    "background-color",
)
INTERFACE_KEYS = ("color-scheme", "clock-show-weekday", "clock-show-seconds", "clock-show-date")
BACKGROUND_KEYS = ("picture-uri", "picture-uri-dark", "picture-options")
SAVED_WIDGET_KEYS = ("type", "monitor", "x", "y", "style", "scale", "options")

DEFAULT_WIDGET_STYLE = "dark"
DEFAULT_WIDGET_SIZE = (220, 120)
DEFAULT_MARGIN = (56, 64)
UNANCHORED_POSITION = 80
STACK_GAP = 20
ESTIMATED_PANEL_HEIGHT = 40
PANEL_CLEARANCE = 16


def _settings(schema_id: str) -> Gio.Settings | None:
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(schema_id, True) is None:
        return None
    return Gio.Settings.new(schema_id)


def _dump(settings: Gio.Settings | None, keys) -> dict:
    if settings is None:
        return {}
    return {key: settings.get_value(key).print_(False) for key in keys}


def _load(settings: Gio.Settings | None, values: dict) -> None:
    if settings is None:
        return
    for key, text in values.items():
        try:
            settings.set_value(key, GLib.Variant.parse(settings.get_value(key).get_type(), text, None, None))
        except GLib.Error as exc:
            log.warning("não restaurei %s: %s", key, exc.message)


def _extension_installed() -> bool:
    return shell.installed_version() is not None


def snapshot() -> dict:
    from mylinux.mural.config import Config as MuralConfig
    from mylinux.screen import panel
    from mylinux.theme import apply as theme
    from mylinux.theme.config import CONFIG_FILE as THEME_FILE

    installed = _extension_installed()
    return {
        "at": time.strftime("%Y-%m-%d %H:%M"),
        "theme_config": json.loads(THEME_FILE.read_text(encoding="utf-8")) if THEME_FILE.exists() else None,
        "theme_applied": theme.State.load().applied,
        "interface": _dump(_settings(INTERFACE_SCHEMA), INTERFACE_KEYS),
        "buttons": _dump(_settings(WM_SCHEMA), ("button-layout",)),
        "dock": _dump(_settings(DOCK_SCHEMA), DOCK_KEYS),
        "panel": shell.read_json("panel", {}) if installed else {},
        "corners": panel.load_corners() if installed else None,
        "widgets": shell.read_json("widgets", []) if installed else [],
        "mural": asdict(MuralConfig.load()),
        "background": _dump(_settings(BACKGROUND_SCHEMA), BACKGROUND_KEYS),
    }


def has_backup() -> bool:
    return BACKUP_FILE.exists()


def backup_time() -> str:
    try:
        return json.loads(BACKUP_FILE.read_text(encoding="utf-8")).get("at", "")
    except (OSError, ValueError):
        return ""


def _restore_theme(snap: dict) -> None:
    from mylinux.theme import apply as theme
    from mylinux.theme.config import CONFIG_FILE as THEME_FILE
    from mylinux.theme.config import ThemeConfig

    if snap.get("theme_config") is None:
        THEME_FILE.unlink(missing_ok=True)
    else:
        THEME_FILE.parent.mkdir(parents=True, exist_ok=True)
        THEME_FILE.write_text(json.dumps(snap["theme_config"], indent=2) + "\n", encoding="utf-8")
    if snap.get("theme_applied"):
        theme.apply(ThemeConfig.load())
    else:
        theme.reset()


def _restore_extension(snap: dict) -> None:
    if not _extension_installed():
        return
    shell.write_json("panel", snap.get("panel", {}))
    shell.write_json("widgets", snap.get("widgets", []))
    if snap.get("corners") is not None:
        shell.write_json("corners", snap["corners"])


def _restore_mural(snap: dict) -> None:
    from mylinux.mural.config import Config as MuralConfig

    mural = snap.get("mural") or {}
    config = MuralConfig.load()
    config.wallpapers = dict(mural.get("wallpapers", {}))
    config.background = mural.get("background", config.background)
    config.auto = bool(mural.get("auto", config.auto))
    config.save()
    background = _settings(BACKGROUND_SCHEMA)
    _load(background, snap.get("background", {}))
    _remake_missing_mural(background, config)


def restore() -> list[str]:
    snap = json.loads(BACKUP_FILE.read_text(encoding="utf-8"))

    _load(_settings(INTERFACE_SCHEMA), snap.get("interface", {}))
    _load(_settings(WM_SCHEMA), snap.get("buttons", {}))
    _load(_settings(DOCK_SCHEMA), snap.get("dock", {}))
    _restore_theme(snap)
    _restore_extension(snap)
    _restore_mural(snap)

    Gio.Settings.sync()
    _finish()
    BACKUP_FILE.unlink(missing_ok=True)
    return ["de volta ao visual de antes"]


def _remake_missing_mural(background: Gio.Settings | None, config) -> None:
    from mylinux.mural.apply import SLOT_A, SLOT_B, render_and_apply
    from mylinux.mural.config import STATE_DIR

    if background is None or not config.wallpapers:
        return
    uri = background.get_string("picture-uri")
    if not uri.startswith("file:"):
        return
    path = Path(unquote(urlparse(uri).path))
    if path.parent != STATE_DIR or path.name not in (SLOT_A, SLOT_B) or path.exists():
        return
    try:
        render_and_apply(config)
    except Exception as exc:
        log.warning("não remontei o Mural: %s", exc)


def _anchored_position(anchor: str, margin, size: tuple[int, int], screen, used: int) -> tuple[int, int]:
    width, height = size
    mx, my = margin
    vertical, horizontal = anchor.split("-")
    if horizontal == "left":
        x = mx
    elif horizontal == "right":
        x = screen.width - width - mx
    else:
        x = (screen.width - width) // 2
    if vertical == "top":
        y = max(my, ESTIMATED_PANEL_HEIGHT + PANEL_CLEARANCE) + used
    else:
        y = screen.height - height - my - used
    return x, y


def _new_widget(spec: dict, default_options: dict) -> dict:
    return {
        "id": uuid.uuid4().hex[:8],
        "type": spec["type"],
        "style": spec.get("style", DEFAULT_WIDGET_STYLE),
        "scale": float(spec.get("scale", 1.0)),
        "options": {**copy.deepcopy(default_options), **spec.get("options", {})},
    }


def place_widgets(look: Look, monitors) -> list[dict]:
    from mylinux.widgets import model

    primary = next((m for m in monitors if m.primary), monitors[0] if monitors else None)
    stacks: dict[str, int] = {}
    placed = []
    for spec in look.widgets:
        widget = _new_widget(spec, model.DEFAULT_OPTIONS.get(spec["type"], {}))
        if "anchor" not in spec:
            widget.update(
                monitor=spec.get("monitor", ""),
                x=int(spec.get("x", UNANCHORED_POSITION)),
                y=int(spec.get("y", UNANCHORED_POSITION)),
            )
            placed.append(widget)
            continue
        if primary is None:
            continue

        width, height = model.ESTIMATED_SIZE.get(spec["type"], DEFAULT_WIDGET_SIZE)
        size = (round(width * widget["scale"]), round(height * widget["scale"]))
        anchor = spec["anchor"]
        used = stacks.get(anchor, 0)
        x, y = _anchored_position(anchor, spec.get("margin", DEFAULT_MARGIN), size, primary, used)
        stacks[anchor] = used + size[1] + STACK_GAP

        widget.update(monitor=primary.connector, x=max(0, x), y=max(0, y))
        placed.append(widget)
    return placed


def _weather(widgets: list[dict], place: dict | None) -> None:
    if not place:
        return
    for widget in widgets:
        if widget["type"] == "weather" and widget["options"].get("lat") is None:
            widget["options"].update(city=place["city"], lat=place["lat"], lon=place["lon"])


def _intact(path: Path) -> bool:
    from PIL import Image

    try:
        with Image.open(path) as image:
            image.load()
    except (OSError, ValueError, Image.DecompressionBombError):
        return False
    return True


def wallpaper_file(look: Look) -> Path:
    from mylinux.looks.wallpaper import render
    from mylinux.theme import material

    WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)
    target = WALLPAPER_DIR / f"{look.id}-v{WALLPAPER_VERSION}.png"
    if target.exists() and _intact(target):
        return target
    if target.exists():
        log.warning("papel de parede do tema %s estava quebrado; refazendo", look.id)
    partial = target.with_name(f".{target.name}.{uuid.uuid4().hex[:6]}.tmp")
    try:
        render(look).save(partial, "PNG", optimize=True)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    material.clear_thumbnail_cache()
    return target


def _apply_colors(look: Look, interface: Gio.Settings | None) -> str:
    from mylinux.theme import apply as theme
    from mylinux.theme.config import MANUAL, ThemeConfig

    interface.set_string("color-scheme", "prefer-dark" if look.dark else "default")
    config = ThemeConfig.load()
    config.accent, config.tone, config.amount, config.preset = look.accent, look.tone, look.amount, ""
    config.source = MANUAL
    config.save()
    theme.apply(config)
    return "cores"


def _apply_screen(look: Look, interface: Gio.Settings | None) -> str:
    from mylinux.screen import panel

    panel.save(look.panel.get("style", panel.DEFAULT), float(look.panel.get("opacity", 1.0)))
    wm = _settings(WM_SCHEMA)
    if wm is not None:
        wm.set_string("button-layout", look.buttons)
    interface.set_boolean("clock-show-weekday", bool(look.clock.get("weekday", True)))
    interface.set_boolean("clock-show-seconds", bool(look.clock.get("seconds", False)))
    if "date" in look.clock:
        interface.set_boolean("clock-show-date", bool(look.clock["date"]))
    if look.corners is not None and _extension_installed():
        panel.save_corners({**panel.load_corners(), **look.corners})
    return "barra e janelas"


def _apply_dock(look: Look, dock: Gio.Settings) -> str:
    spec = look.dock
    dock.set_string("dock-position", spec.get("position", "BOTTOM"))
    dock.set_int("dash-max-icon-size", int(spec.get("icon_size", 48)))
    appearance.write_visibility(dock, int(spec.get("visibility", appearance.HIDES_FOR_WINDOWS)))
    dock.set_boolean("extend-height", bool(spec.get("extend", False)))
    dock.set_string("transparency-mode", spec.get("background", "DEFAULT"))
    dock.set_double("background-opacity", float(spec.get("opacity", 0.8)))
    dock.set_boolean("custom-background-color", bool(spec.get("color")))
    if spec.get("color"):
        dock.set_string("background-color", spec["color"])
    return "dock"


def _apply_widgets(look: Look, monitors, weather_place: dict | None) -> str:
    widgets = place_widgets(look, monitors)
    _weather(widgets, weather_place)
    shell.write_json("widgets", widgets)
    return f"{len(widgets)} widgets"


def _apply_wallpaper(look: Look, monitors) -> str:
    from mylinux.mural.apply import render_and_apply
    from mylinux.mural.config import Config as MuralConfig

    config = MuralConfig.load()
    if look.wallpaper.get("mural"):
        config.wallpapers = dict(look.wallpaper["mural"])
    else:
        image = str(wallpaper_file(look))
        config.wallpapers = {m.connector: image for m in monitors}
    config.save()
    render_and_apply(config, monitors)
    return "papel de parede"


def _read_monitors() -> list:
    from mylinux.mural.layout import read_monitors

    try:
        return read_monitors()
    except Exception as exc:
        log.warning("não li as telas: %s", exc)
        return []


def apply(look: Look, parts: set[str], weather_place: dict | None = None) -> list[str]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_FILE.write_text(json.dumps(snapshot(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    done: list[str] = []

    interface = _settings(INTERFACE_SCHEMA)
    if "colors" in parts:
        done.append(_apply_colors(look, interface))
    if "screen" in parts:
        done.append(_apply_screen(look, interface))
    dock = _settings(DOCK_SCHEMA)
    if "dock" in parts and dock is not None and look.dock:
        done.append(_apply_dock(look, dock))

    monitors = _read_monitors() if "widgets" in parts or "wallpaper" in parts else []
    if "widgets" in parts:
        done.append(_apply_widgets(look, monitors, weather_place))
    if "wallpaper" in parts and monitors:
        done.append(_apply_wallpaper(look, monitors))

    Gio.Settings.sync()
    _finish()
    return done


def _finish() -> None:
    from mylinux import service
    from mylinux.screen import panel

    panel.refresh()
    service.sync()


def _current_dock() -> dict:
    dock = _settings(DOCK_SCHEMA)
    if dock is None:
        return {}
    values = {
        "position": dock.get_string("dock-position"),
        "icon_size": dock.get_int("dash-max-icon-size"),
        "visibility": appearance.read_visibility(dock),
        "extend": dock.get_boolean("extend-height"),
        "background": dock.get_string("transparency-mode"),
        "opacity": round(dock.get_double("background-opacity"), 2),
    }
    if dock.get_boolean("custom-background-color"):
        values["color"] = dock.get_string("background-color")
    return values


def _current_widgets() -> list[dict]:
    if not _extension_installed():
        return []
    return [{key: raw.get(key) for key in SAVED_WIDGET_KEYS} for raw in shell.read_json("widgets", [])]


def save_current(name: str) -> Look:
    from mylinux.mural.config import Config as MuralConfig
    from mylinux.screen import panel
    from mylinux.theme import system
    from mylinux.theme.config import ThemeConfig

    config = ThemeConfig.load()
    interface = _settings(INTERFACE_SCHEMA)
    wm = _settings(WM_SCHEMA)
    look = Look(
        id=new_id(),
        name=name,
        description="Seu tema, salvo do visual que você montou.",
        accent=config.accent,
        tone=config.tone,
        amount=config.amount,
        dark=system.is_dark(),
        panel=panel.load(),
        dock=_current_dock(),
        buttons=wm.get_string("button-layout") if wm else DEFAULT_BUTTONS,
        clock={
            "weekday": interface.get_boolean("clock-show-weekday"),
            "seconds": interface.get_boolean("clock-show-seconds"),
            "date": interface.get_boolean("clock-show-date"),
        },
        corners=panel.load_corners() if _extension_installed() else None,
        widgets=_current_widgets(),
        wallpaper={"mural": MuralConfig.load().wallpapers},
        builtin=False,
    )
    save_user_look(look)
    return look


def default_city() -> str:
    zone = GLib.TimeZone.new_local().get_identifier()
    if "/" not in zone:
        return ""
    return zone.rsplit("/", 1)[1].replace("_", " ")
