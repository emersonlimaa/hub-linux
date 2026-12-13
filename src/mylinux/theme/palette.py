from __future__ import annotations

from dataclasses import dataclass

from mylinux.theme.color import Color, standalone, text_on, tint

FOREGROUND_TONE_SHARE = 0.4


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    accent: str
    tone: str
    amount: int


PRESETS: tuple[Preset, ...] = (
    Preset("ubuntu", "Ubuntu", "#e95420", "#e95420", 0),
    Preset("grape", "Uva", "#7764d8", "#7764d8", 25),
    Preset("ocean", "Oceano", "#3584e4", "#1c71d8", 30),
    Preset("midnight", "Meia-noite", "#62a0ea", "#1a5fb4", 55),
    Preset("forest", "Floresta", "#3a944a", "#26a269", 25),
    Preset("mint", "Menta", "#2ec27e", "#2190a4", 20),
    Preset("amber", "Âmbar", "#e5a50a", "#c64600", 20),
    Preset("wine", "Vinho", "#e01b24", "#a51d2d", 30),
    Preset("pink", "Rosa", "#d56199", "#c061cb", 25),
    Preset("graphite", "Grafite", "#6f8396", "#6f8396", 15),
    Preset("catppuccin", "Catppuccin", "#cba6f7", "#6e5ce6", 30),
    Preset("dracula", "Dracula", "#bd93f9", "#6272a4", 28),
    Preset("everforest", "Everforest", "#a7c080", "#5c7f6b", 22),
    Preset("gruvbox", "Gruvbox", "#fe8019", "#d65d0e", 14),
    Preset("nord", "Nord", "#88c0d0", "#5e81ac", 32),
    Preset("onedark", "One Dark", "#61afef", "#528bff", 20),
    Preset("rosepine", "Rosé Pine", "#c4a7e7", "#6e6a86", 30),
    Preset("tokyonight", "Tokyo Night", "#7aa2f7", "#565f89", 38),
)


def find_preset(preset_id: str) -> Preset | None:
    return next((p for p in PRESETS if p.id == preset_id), None)


BACKGROUNDS = {
    True: {
        "window-bg-color": "#2c2c2c",
        "view-bg-color": "#1d1d20",
        "headerbar-bg-color": "#393939",
        "headerbar-backdrop-color": "#2c2c2c",
        "sidebar-bg-color": "#393939",
        "sidebar-backdrop-color": "#323232",
        "secondary-sidebar-bg-color": "#323232",
        "secondary-sidebar-backdrop-color": "#2a2a2a",
        "dialog-bg-color": "#3e3e3e",
        "popover-bg-color": "#3e3e3e",
        "thumbnail-bg-color": "#39393d",
        "overview-bg-color": "#28282c",
    },
    False: {
        "window-bg-color": "#fafafa",
        "view-bg-color": "#ffffff",
        "headerbar-bg-color": "#fafafa",
        "headerbar-backdrop-color": "#fafafa",
        "sidebar-bg-color": "#ebebeb",
        "sidebar-backdrop-color": "#f0f0f0",
        "secondary-sidebar-bg-color": "#f0f0f0",
        "secondary-sidebar-backdrop-color": "#f7f7f7",
        "dialog-bg-color": "#fafafa",
        "popover-bg-color": "#fafafa",
        "thumbnail-bg-color": "#ffffff",
        "overview-bg-color": "#f3f3f5",
    },
}

FOREGROUND = {True: "#f7f7f7", False: "#3d3d3d"}

FOREGROUND_VARS = (
    "window-fg-color",
    "view-fg-color",
    "headerbar-fg-color",
    "headerbar-border-color",
    "sidebar-fg-color",
    "secondary-sidebar-fg-color",
    "card-fg-color",
    "dialog-fg-color",
    "popover-fg-color",
    "thumbnail-fg-color",
    "overview-fg-color",
)


@dataclass(frozen=True)
class Scheme:
    dark: bool
    accent: Color
    accent_fg: Color
    accent_text: Color
    backgrounds: dict[str, Color]
    foreground: Color

    def __getitem__(self, name: str) -> Color:
        return self.backgrounds[name]


def tint_strength(amount: int) -> float:
    return max(0, min(100, amount)) / 100


def scheme(accent: str, tone: str, amount: int, dark: bool) -> Scheme:
    accent_color = Color.parse(accent)
    tone_color = Color.parse(tone)
    strength = tint_strength(amount)

    backgrounds = {
        name: tint(Color.parse(value), tone_color, strength)
        for name, value in BACKGROUNDS[dark].items()
    }
    foreground = tint(Color.parse(FOREGROUND[dark]), tone_color, strength * FOREGROUND_TONE_SHARE)

    return Scheme(
        dark=dark,
        accent=accent_color,
        accent_fg=text_on(accent_color),
        accent_text=standalone(accent_color, dark),
        backgrounds=backgrounds,
        foreground=foreground,
    )
