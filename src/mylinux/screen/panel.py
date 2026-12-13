from __future__ import annotations

from mylinux import shell

DEFAULT = "default"
COLOR = "color"
TRANSPARENT = "transparent"
FLOATING = "floating"
GLASS = "glass"

STYLES = {
    DEFAULT: "Padrão do Ubuntu",
    COLOR: "Na cor do tema",
    TRANSPARENT: "Transparente",
    FLOATING: "Flutuante",
    GLASS: "Vidro (desfoca o que está atrás)",
}

THEMED_STYLES = (COLOR, FLOATING, GLASS)

DEFAULT_CORNER_RADIUS = 14


def _extension_installed() -> bool:
    return shell.installed_version() is not None


def load() -> dict:
    if not _extension_installed():
        return {"style": DEFAULT, "opacity": 1.0}
    config = shell.read_json("panel", {})
    return {"style": config.get("style", DEFAULT), "opacity": float(config.get("opacity", 1.0))}


def _theme_colors() -> tuple[str, str]:
    from mylinux.theme.config import ThemeConfig
    from mylinux.theme.palette import scheme

    config = ThemeConfig.load()
    dark, light = (
        scheme(config.accent, config.tone, config.amount, mode)["headerbar-bg-color"].hex()
        for mode in (True, False)
    )
    return dark, light


def save(style: str, opacity: float) -> None:
    dark, light = _theme_colors()
    shell.write_json(
        "panel",
        {"style": style, "opacity": round(opacity, 2), "color_dark": dark, "color_light": light},
    )


def refresh() -> None:
    if not _extension_installed():
        return
    config = load()
    if config["style"] in THEMED_STYLES:
        save(config["style"], config["opacity"])


def load_corners() -> dict:
    config = shell.read_json("corners", {}) if _extension_installed() else {}
    return {
        "enabled": bool(config.get("enabled", False)),
        "radius": int(config.get("radius", DEFAULT_CORNER_RADIUS)),
        "hideFullscreen": bool(config.get("hideFullscreen", True)),
    }


def save_corners(config: dict) -> None:
    shell.write_json("corners", config)
