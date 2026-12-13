from __future__ import annotations

import colorsys
import math
import re

from mylinux.smarthome.text import fold_words

ALEXA = {
    "alice_blue": "#f0f8ff", "antique_white": "#faebd7", "aqua": "#00ffff", "aquamarine": "#7fffd4",
    "azure": "#f0ffff", "beige": "#f5f5dc", "bisque": "#ffe4c4", "black": "#000000", "blanched_almond": "#ffebcd",
    "blue": "#0000ff", "blue_violet": "#8a2be2", "brown": "#a52a2a", "burlywood": "#deb887", "cadet_blue": "#5f9ea0",
    "chartreuse": "#7fff00", "chocolate": "#d2691e", "coral": "#ff7f50", "cornflower_blue": "#6495ed",
    "cornsilk": "#fff8dc", "crimson": "#dc143c", "cyan": "#00ffff", "dark_blue": "#00008b", "dark_cyan": "#008b8b",
    "dark_goldenrod": "#b8860b", "dark_green": "#006400", "dark_grey": "#a9a9a9", "dark_khaki": "#bdb76b",
    "dark_magenta": "#8b008b", "dark_olive_green": "#556b2f", "dark_orange": "#ff8c00", "dark_orchid": "#9932cc",
    "dark_red": "#8b0000", "dark_salmon": "#e9967a", "dark_sea_green": "#8fbc8f", "dark_slate_blue": "#483d8b",
    "dark_slate_grey": "#2f4f4f", "dark_turquoise": "#00ced1", "dark_violet": "#9400d3", "deep_pink": "#ff1493",
    "deep_sky_blue": "#00bfff", "dim_grey": "#696969", "dodger_blue": "#1e90ff", "firebrick": "#b22222",
    "floral_white": "#fffaf0", "forest_green": "#228b22", "fuchsia": "#ff00ff", "gainsboro": "#dcdcdc",
    "ghost_white": "#f8f8ff", "gold": "#ffd700", "goldenrod": "#daa520", "green": "#008000",
    "green_yellow": "#adff2f", "grey": "#808080", "honey_dew": "#f0fff0", "hot_pink": "#ff69b4",
    "indian_red": "#cd5c5c", "indigo": "#4b0082", "ivory": "#fffff0", "khaki": "#f0e68c", "lavender": "#e6e6fa",
    "lavender_blush": "#fff0f5", "lawn_green": "#7cfc00", "lemon_chiffon": "#fffacd", "light_blue": "#add8e6",
    "light_coral": "#f08080", "light_cyan": "#e0ffff", "light_goldenrod_yellow": "#fafad2", "light_green": "#90ee90",
    "light_grey": "#d3d3d3", "light_pink": "#ffb6c1", "light_salmon": "#ffa07a", "light_sea_green": "#20b2aa",
    "light_sky_blue": "#87cefa", "light_slate_grey": "#778899", "light_steel_blue": "#b0c4de",
    "light_yellow": "#ffffe0", "lime": "#00ff00", "lime_green": "#32cd32", "linen": "#faf0e6", "magenta": "#ff00ff",
    "maroon": "#800000", "medium_aqua_marine": "#66cdaa", "medium_blue": "#0000cd", "medium_orchid": "#ba55d3",
    "medium_purple": "#9370db", "medium_sea_green": "#3cb371", "medium_slate_blue": "#7b68ee",
    "medium_spring_green": "#00fa9a", "medium_turquoise": "#48d1cc", "medium_violet_red": "#c71585",
    "midnight_blue": "#191970", "mint_cream": "#f5fffa", "misty_rose": "#ffe4e1", "moccasin": "#ffe4b5",
    "navajo_white": "#ffdead", "navy": "#000080", "old_lace": "#fdf5e6", "olive": "#808000", "olive_drab": "#6b8e23",
    "orange": "#ffa500", "orange_red": "#ff4500", "orchid": "#da70d6", "pale_goldenrod": "#eee8aa",
    "pale_green": "#98fb98", "pale_turquoise": "#afeeee", "pale_violet_red": "#db7093", "papaya_whip": "#ffefd5",
    "peach_puff": "#ffdab9", "peru": "#cd853f", "pink": "#ffc0cb", "plum": "#dda0dd", "powder_blue": "#b0e0e6",
    "purple": "#800080", "rebecca_purple": "#663399", "red": "#ff0000", "rosy_brown": "#bc8f8f",
    "royal_blue": "#4169e1", "saddle_brown": "#8b4513", "salmon": "#fa8072", "sandy_brown": "#f4a460",
    "sea_green": "#2e8b57", "sea_shell": "#fff5ee", "sienna": "#a0522d", "silver": "#c0c0c0", "sky_blue": "#87ceeb",
    "slate_blue": "#6a5acd", "slate_grey": "#708090", "snow": "#fffafa", "spring_green": "#00ff7f",
    "steel_blue": "#4682b4", "tan": "#d2b48c", "teal": "#008080", "thistle": "#d8bfd8", "tomato": "#ff6347",
    "turquoise": "#40e0d0", "violet": "#ee82ee", "wheat": "#f5deb3", "white": "#ffffff", "white_smoke": "#f5f5f5",
    "yellow": "#ffff00", "yellow_green": "#9acd32",
}

QUICK = (
    ("red", "Vermelho", "#e53935"),
    ("orange", "Laranja", "#fb8c00"),
    ("yellow", "Amarelo", "#fdd835"),
    ("green", "Verde", "#43a047"),
    ("cyan", "Ciano", "#00bcd4"),
    ("blue", "Azul", "#1e88e5"),
    ("purple", "Roxo", "#8e24aa"),
    ("magenta", "Magenta", "#d81b60"),
    ("pink", "Rosa", "#f48fb1"),
)
MORE = (
    ("crimson", "Carmim", "#dc143c"),
    ("coral", "Coral", "#ff7f50"),
    ("salmon", "Salmão", "#fa8072"),
    ("gold", "Dourado", "#ffd700"),
    ("chartreuse", "Verde-limão", "#7fff00"),
    ("spring_green", "Verde-menta", "#00ff7f"),
    ("turquoise", "Turquesa", "#40e0d0"),
    ("deep_sky_blue", "Azul-celeste", "#00bfff"),
    ("royal_blue", "Azul-royal", "#4169e1"),
    ("indigo", "Anil", "#4b0082"),
    ("medium_purple", "Lilás", "#9370db"),
    ("orchid", "Orquídea", "#da70d6"),
    ("deep_pink", "Pink", "#ff1493"),
    ("hot_pink", "Rosa-choque", "#ff69b4"),
)
WHITES = (
    ("warm_white", "Quente", 2200, "#ffb46b"),
    ("soft_white", "Suave", 2700, "#ffc98f"),
    ("white", "Neutra", 4000, "#ffe8d1"),
    ("daylight_white", "Dia", 5500, "#fff6ed"),
    ("cool_white", "Fria", 7000, "#e6eeff"),
)

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
NOT_COLORS = {"black", "dim_grey", "dark_grey", "grey", "silver", "light_grey", "gainsboro", "dark_slate_grey",
              "slate_grey", "light_slate_grey"}


def _hue(hex_color: str) -> float:
    hue = colorsys.rgb_to_hsv(*(channel / 255 for channel in rgb(hex_color)))[0] * 360
    return hue - 360 if hue >= 345 else hue


def rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    if len(value) != 6:
        raise ValueError(f"cor inválida: {hex_color}")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


PALETTE = tuple(sorted(QUICK + MORE, key=lambda c: _hue(c[2])))
_CANDIDATES = tuple(dict.fromkeys([c[0] for c in PALETTE] + [n for n in ALEXA if n not in NOT_COLORS]))


def hex_from_rgb(red: float, green: float, blue: float) -> str:
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in (red, green, blue))


def distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    mean = (a[0] + b[0]) / 2
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return math.sqrt((2 + mean / 256) * dr * dr + 4 * dg * dg + (2 + (255 - mean) / 256) * db * db)


def nearest(color: str | tuple[int, int, int]) -> str:
    target = rgb(color) if isinstance(color, str) else color
    return min(_CANDIDATES, key=lambda name: distance(rgb(ALEXA[name]), target))


def from_hsb(hue: float, saturation: float, brightness: float = 1.0) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb((hue % 360) / 360, max(0.0, min(1.0, saturation)), max(0.0, min(1.0, brightness)))
    return round(r * 255), round(g * 255), round(b * 255)


def dot(name: str) -> str:
    return next((c[2] for c in PALETTE if c[0] == name), ALEXA.get(name, "#ffffff"))


def label(name: str) -> str:
    exact = next((c[1] for c in PALETTE if c[0] == name), None)
    if exact:
        return exact
    if name not in ALEXA:
        return "Colorida"
    target = rgb(ALEXA[name])
    return min(PALETTE, key=lambda c: distance(rgb(ALEXA[c[0]]), target))[1]


def parse(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.startswith("#"):
        return nearest(text) if HEX_COLOR.match(text) else None
    key = fold_words(text).replace(" ", "_")
    if key in ALEXA and key not in NOT_COLORS:
        return key
    return next((name for name, name_pt, _hex in PALETTE if key == fold_words(name_pt).replace(" ", "_")), None)


def hex_of(value) -> str | None:
    if isinstance(value, str) and HEX_COLOR.match(value.strip()):
        return value.strip().lower()
    name = parse(value)
    return ALEXA[name] if name else None


def white_for(kelvin: float) -> str:
    return min(WHITES, key=lambda w: abs(w[2] - kelvin))[0]


def white_label(name: str) -> str:
    return next((f"Branco {w[1].lower()}" for w in WHITES if w[0] == name), "Branco")


def white_kelvin(value) -> int | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.isdigit():
        return int(text)
    key = fold_words(text).replace(" ", "_")
    return next((w[2] for w in WHITES if key in (w[0], fold_words(w[1]).replace(" ", "_"))), None)
