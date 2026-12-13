from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Callable

NEUTRAL_CHROMA = 0.025
MAX_TINT_CHROMA = 0.11
MIN_TONE_CHROMA = 0.02
MIN_FAMILY_CHROMA = 0.04
MEANINGFUL_HUE_CHROMA = 0.04

_CSS_FUNCTION = re.compile(
    r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*([\d.]+%?)\s*)?\)"
)


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


def _to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_srgb(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _cbrt(x: float) -> float:
    return math.copysign(abs(x) ** (1 / 3), x)


def _oklab_to_linear(L: float, a: float, b: float) -> tuple[float, float, float]:
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_**3, m_**3, s_**3
    return (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )


def _in_gamut(rgb: tuple[float, float, float]) -> bool:
    return all(-1e-4 <= c <= 1 + 1e-4 for c in rgb)


def _hex_channels(digits: str, original: str) -> list[float]:
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    if len(digits) not in (6, 8) or any(ch not in "0123456789abcdef" for ch in digits):
        raise ValueError(f"cor inválida: {original}")
    return [int(digits[i : i + 2], 16) / 255 for i in range(0, len(digits), 2)]


def _parse_alpha(text: str | None) -> float:
    if not text:
        return 1.0
    return float(text[:-1]) / 100 if text.endswith("%") else float(text)


@dataclass(frozen=True)
class Color:
    r: float
    g: float
    b: float
    a: float = 1.0

    @classmethod
    def parse(cls, text: str) -> "Color":
        value = text.strip().lower()
        if value.startswith("#"):
            return cls(*_hex_channels(value[1:], text))
        match = _CSS_FUNCTION.fullmatch(value)
        if match:
            r, g, b = (float(match.group(i)) / 255 for i in (1, 2, 3))
            return cls(r, g, b, _parse_alpha(match.group(4)))
        raise ValueError(f"cor inválida: {text}")

    def rgb255(self) -> tuple[int, int, int]:
        r, g, b = (round(_clamp(c) * 255) for c in (self.r, self.g, self.b))
        return r, g, b

    def hex(self) -> str:
        return "#" + "".join(f"{channel:02x}" for channel in self.rgb255())

    def css(self) -> str:
        if self.a >= 0.999:
            return self.hex()
        r, g, b = self.rgb255()
        return f"rgba({r}, {g}, {b}, {round(self.a, 3):g})"

    def oklab(self) -> tuple[float, float, float]:
        r, g, b = (_to_linear(c) for c in (self.r, self.g, self.b))
        l = _cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
        m = _cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
        s = _cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
        return (
            0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
        )

    def oklch(self) -> tuple[float, float, float]:
        L, a, b = self.oklab()
        return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360

    @classmethod
    def from_oklab(cls, L: float, a: float, b: float, alpha: float = 1.0) -> "Color":
        return cls.from_oklch(L, math.hypot(a, b), math.degrees(math.atan2(b, a)), alpha)

    @classmethod
    def from_oklch(cls, L: float, C: float, h: float, alpha: float = 1.0) -> "Color":
        if L >= 1:
            return cls(1, 1, 1, alpha)
        if L <= 0:
            return cls(0, 0, 0, alpha)

        def linear_rgb(chroma: float) -> tuple[float, float, float]:
            hue = math.radians(h)
            return _oklab_to_linear(L, chroma * math.cos(hue), chroma * math.sin(hue))

        linear = linear_rgb(_largest_chroma_in_gamut(C, lambda chroma: _in_gamut(linear_rgb(chroma))))
        r, g, b = (_clamp(_to_srgb(_clamp(c))) for c in linear)
        return cls(r, g, b, alpha)

    @property
    def lightness(self) -> float:
        return self.oklab()[0]

    @property
    def is_neutral(self) -> bool:
        return self.oklch()[1] < NEUTRAL_CHROMA


def _largest_chroma_in_gamut(chroma: float, fits: Callable[[float], bool]) -> float:
    if fits(chroma):
        return chroma
    low, high = 0.0, chroma
    for _ in range(24):
        middle = (low + high) / 2
        if fits(middle):
            low = middle
        else:
            high = middle
    return low


def tint(color: Color, tone: Color, amount: float) -> Color:
    if amount <= 0:
        return color

    L, _C, _h = color.oklch()
    _tone_l, tone_chroma, tone_hue = tone.oklch()
    if tone_chroma < MIN_TONE_CHROMA:
        return color

    chroma = min(tone_chroma, MAX_TINT_CHROMA) * amount * (1 - 0.6 * L)
    return Color.from_oklch(L, chroma, tone_hue, color.a)


def hue_distance(a: float, b: float) -> float:
    diff = abs(a - b) % 360
    return min(diff, 360 - diff)


def in_family(color: Color, base: Color, spread: float = 20.0) -> bool:
    _L, C, h = color.oklch()
    _base_l, _base_c, base_hue = base.oklch()
    return C > MIN_FAMILY_CHROMA and hue_distance(h, base_hue) <= spread


def shift_family(color: Color, base: Color, target: Color) -> Color:
    L, C, _h = color.oklch()
    base_l, base_c, _base_h = base.oklch()
    target_l, target_c, target_h = target.oklch()

    new_l = min(0.99, max(0.01, target_l + (L - base_l)))
    new_c = C * (target_c / base_c) if base_c > 0.01 else target_c
    return Color.from_oklch(new_l, new_c, target_h, color.a)


def text_on(background: Color) -> Color:
    return Color(1, 1, 1) if background.lightness < 0.72 else Color(0, 0, 0, 0.8)


def standalone(accent: Color, dark: bool) -> Color:
    L, a, b = accent.oklab()
    L = max(L, 0.85) if dark else min(L, 0.5)
    return Color.from_oklch(L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360)


def accent_distance(a: Color, b: Color) -> float:
    la, ca, ha = a.oklch()
    lb, cb, hb = b.oklch()
    hue = hue_distance(ha, hb) / 180 if min(ca, cb) > MEANINGFUL_HUE_CHROMA else 0.5
    return hue + 0.5 * abs(ca - cb) / 0.2 + 0.2 * abs(la - lb)


LITERAL = re.compile(
    r"#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b"
    r"|rgba?\(\s*[\d.]+\s*,\s*[\d.]+\s*,\s*[\d.]+\s*(?:,\s*[\d.]+%?\s*)?\)"
)

_CSS_VALUES = re.compile(r"(?<=:)[^;{}]*(?=[;}])|@define-color\s+\S+\s+[^;]*;")


def _literal_replacer(transform: Callable[[Color], Color]) -> Callable[[re.Match[str]], str]:
    def replace(match: re.Match[str]) -> str:
        literal = match.group(0)
        try:
            color = Color.parse(literal)
        except ValueError:
            return literal
        new = transform(color)
        return literal if new == color else new.css()

    return replace


def map_colors(css: str, transform: Callable[[Color], Color]) -> str:
    replace = _literal_replacer(transform)
    return _CSS_VALUES.sub(lambda match: LITERAL.sub(replace, match.group(0)), css)


def map_all_colors(text: str, transform: Callable[[Color], Color]) -> str:
    return LITERAL.sub(_literal_replacer(transform), text)
