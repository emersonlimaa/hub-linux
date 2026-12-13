from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

from PIL import Image

from mylinux.theme.color import MAX_TINT_CHROMA, MIN_TONE_CHROMA, Color, hue_distance

AUTO = "auto"
TONAL = "tonal"
VIBRANT = "vibrant"
EXPRESSIVE = "expressive"
FIDELITY = "fidelity"
CONTENT = "content"
FRUIT_SALAD = "fruit-salad"
RAINBOW = "rainbow"
NEUTRAL = "neutral"
MONOCHROME = "monochrome"

VARIANTS = {
    AUTO: "Automático",
    TONAL: "Tonal",
    VIBRANT: "Vibrante",
    EXPRESSIVE: "Expressivo",
    FIDELITY: "Fiel à imagem",
    CONTENT: "Conteúdo",
    FRUIT_SALAD: "Salada de frutas",
    RAINBOW: "Arco-íris",
    NEUTRAL: "Neutro",
    MONOCHROME: "Monocromático",
}

HCT = 1 / 350
NEUTRAL_COLORFULNESS = 40
THUMBNAIL_SIDE = 112
QUANTIZE_COLORS = 32
FALLBACK_SEED = "#7a7a80"
MIN_SEED_HUE_GAP = 15
MIN_SEED_SHARE = 0.01
MIN_SEED_CHROMA = 5
CHROMA_TARGET = 48

TINT_FACTOR = 0.82


def lightness_for_tone(tone: float) -> float:
    tone = max(0.0, min(100.0, tone))
    y = ((tone + 16) / 116) ** 3 if tone > 8 else tone / 903.3
    return y ** (1 / 3)


@dataclass(frozen=True)
class KeyColor:
    hue: float
    chroma: float

    def tone(self, value: float) -> Color:
        return Color.from_oklch(lightness_for_tone(value), self.chroma, self.hue)


@dataclass(frozen=True)
class Palettes:
    seed: Color
    variant: str
    primary: KeyColor
    secondary: KeyColor
    tertiary: KeyColor
    neutral: KeyColor
    neutral_variant: KeyColor


class ImageError(OSError):
    pass


@lru_cache(maxsize=4)
def _cached_thumbnail(path: str, _mtime: int) -> Image.Image:
    with Image.open(path) as image:
        image = image.convert("RGB")
        image.thumbnail((THUMBNAIL_SIDE, THUMBNAIL_SIDE))
        return image.copy()


def clear_thumbnail_cache() -> None:
    _cached_thumbnail.cache_clear()


def _thumbnail(path: Path | str) -> Image.Image:
    path = Path(path)
    try:
        return _cached_thumbnail(str(path), path.stat().st_mtime_ns)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageError(f"não consegui ler {path}: {exc}") from exc


def readable(path: Path | str) -> bool:
    try:
        _thumbnail(path)
    except ImageError:
        return False
    return True


def _seed_score(share: float, material_chroma: float) -> float:
    weight = 0.1 if material_chroma >= CHROMA_TARGET else 0.3
    return share * 70 + (material_chroma - CHROMA_TARGET) * weight


def _scored_colors(image: Image.Image) -> list[tuple[float, Color]]:
    quantized = image.quantize(colors=QUANTIZE_COLORS, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []
    counts = quantized.getcolors() or []
    total = sum(count for count, _ in counts) or 1

    scored = []
    for count, index in counts:
        r, g, b = palette[index * 3 : index * 3 + 3]
        color = Color(r / 255, g / 255, b / 255)
        lightness, chroma, _hue = color.oklch()
        share = count / total
        material_chroma = chroma / HCT
        if material_chroma < MIN_SEED_CHROMA or share < MIN_SEED_SHARE or not 0.15 < lightness < 0.97:
            continue
        scored.append((_seed_score(share, material_chroma), color))
    return scored


def seeds(path: Path | str, limit: int = 5) -> list[Color]:
    scored = _scored_colors(_thumbnail(path))
    chosen: list[Color] = []
    for _score, color in sorted(scored, key=lambda item: item[0], reverse=True):
        hue = color.oklch()[2]
        if all(hue_distance(hue, other.oklch()[2]) > MIN_SEED_HUE_GAP for other in chosen):
            chosen.append(color)
        if len(chosen) == limit:
            break
    return chosen or [Color.parse(FALLBACK_SEED)]


def _mean_and_deviation(values: list[float]) -> tuple[float, float]:
    mean = sum(values) / len(values)
    return mean, math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


def colorfulness(path: Path | str) -> float:
    data = _thumbnail(path).tobytes()
    rg, yb = [], []
    for i in range(0, len(data), 3):
        r, g, b = data[i], data[i + 1], data[i + 2]
        rg.append(r - g)
        yb.append(0.5 * (r + g) - b)

    mean_rg, deviation_rg = _mean_and_deviation(rg)
    mean_yb, deviation_yb = _mean_and_deviation(yb)
    return math.hypot(deviation_rg, deviation_yb) + 0.3 * math.hypot(mean_rg, mean_yb)


def auto_variant(path: Path | str) -> str:
    return NEUTRAL if colorfulness(path) < NEUTRAL_COLORFULNESS else TONAL


KeySpec = tuple[float, float]
VariantRecipe = Callable[[float, float], tuple[KeySpec, KeySpec, KeySpec, KeySpec, KeySpec]]


def _faithful(tertiary_offset: float) -> VariantRecipe:
    def recipe(h: float, c: float):
        return (
            (h, c),
            (h, max(c - 32 * HCT, c / 2)),
            (h + tertiary_offset, c / 1.6),
            (h, c / 8),
            (h, c / 8 + 4 * HCT),
        )

    return recipe


RECIPES: dict[str, VariantRecipe] = {
    TONAL: lambda h, c: ((h, 36 * HCT), (h, 16 * HCT), (h + 60, 24 * HCT), (h, 6 * HCT), (h, 8 * HCT)),
    VIBRANT: lambda h, c: ((h, 200 * HCT), (h + 15, 24 * HCT), (h + 45, 32 * HCT), (h, 10 * HCT), (h, 12 * HCT)),
    EXPRESSIVE: lambda h, c: (
        (h + 240, 40 * HCT), (h + 15, 24 * HCT), (h + 120, 32 * HCT), (h + 15, 8 * HCT), (h + 15, 12 * HCT)
    ),
    FIDELITY: _faithful(60),
    CONTENT: _faithful(30),
    FRUIT_SALAD: lambda h, c: ((h - 50, 48 * HCT), (h - 50, 36 * HCT), (h, 36 * HCT), (h, 10 * HCT), (h, 16 * HCT)),
    RAINBOW: lambda h, c: ((h, 48 * HCT), (h, 16 * HCT), (h + 60, 24 * HCT), (h, 0), (h, 0)),
    NEUTRAL: lambda h, c: ((h, 12 * HCT), (h, 8 * HCT), (h, 16 * HCT), (h, 2 * HCT), (h, 2 * HCT)),
    MONOCHROME: lambda h, c: ((h, 0), (h, 0), (h, 0), (h, 0), (h, 0)),
}


def palettes(seed: Color, variant: str) -> Palettes:
    _l, seed_chroma, hue = seed.oklch()
    recipe = RECIPES.get(variant, RECIPES[TONAL])
    keys = [KeyColor(key_hue % 360, max(0.0, chroma)) for key_hue, chroma in recipe(hue, seed_chroma)]
    return Palettes(seed, variant, *keys)


def from_image(path: Path | str, variant: str = AUTO, index: int = 0) -> Palettes:
    found = seeds(path)
    seed = found[min(max(index, 0), len(found) - 1)]
    return palettes(seed, auto_variant(path) if variant == AUTO else variant)


ROLES = (
    ("primary", "primary", 40, 80),
    ("on_primary", "primary", 100, 20),
    ("primary_container", "primary", 90, 30),
    ("on_primary_container", "primary", 10, 90),
    ("secondary", "secondary", 40, 80),
    ("on_secondary", "secondary", 100, 20),
    ("secondary_container", "secondary", 90, 30),
    ("on_secondary_container", "secondary", 10, 90),
    ("tertiary", "tertiary", 40, 80),
    ("on_tertiary", "tertiary", 100, 20),
    ("tertiary_container", "tertiary", 90, 30),
    ("on_tertiary_container", "tertiary", 10, 90),
    ("surface", "neutral", 98, 6),
    ("surface_dim", "neutral", 87, 6),
    ("surface_bright", "neutral", 98, 24),
    ("surface_container_lowest", "neutral", 100, 4),
    ("surface_container_low", "neutral", 96, 10),
    ("surface_container", "neutral", 94, 12),
    ("surface_container_high", "neutral", 92, 17),
    ("surface_container_highest", "neutral", 90, 22),
    ("on_surface", "neutral", 10, 90),
    ("on_surface_variant", "neutral_variant", 30, 80),
    ("outline", "neutral_variant", 50, 60),
    ("outline_variant", "neutral_variant", 80, 30),
    ("inverse_surface", "neutral", 20, 90),
    ("inverse_on_surface", "neutral", 95, 20),
    ("inverse_primary", "primary", 80, 40),
)

ERROR = KeyColor(25, 0.19)


def roles(p: Palettes, dark: bool) -> dict[str, str]:
    result = {}
    for name, palette, light_tone, dark_tone in ROLES:
        result[name] = getattr(p, palette).tone(dark_tone if dark else light_tone).hex()
    result["error"] = ERROR.tone(80 if dark else 40).hex()
    result["on_error"] = ERROR.tone(20 if dark else 100).hex()
    return result


def theme_values(p: Palettes) -> tuple[str, str, int]:
    accent = p.primary.tone(45).hex()
    tone = Color.from_oklch(0.55, MAX_TINT_CHROMA, p.neutral.hue)
    tone_chroma = tone.oklch()[1]
    if tone_chroma < MIN_TONE_CHROMA or p.neutral.chroma <= 0:
        return accent, tone.hex(), 0
    amount = p.neutral.chroma / (min(tone_chroma, MAX_TINT_CHROMA) * TINT_FACTOR)
    return accent, tone.hex(), max(0, min(100, round(amount * 100)))


def from_theme(accent: str, tone: str, amount: int) -> Palettes:
    p = palettes(Color.parse(accent), TONAL)
    tone_chroma, tone_hue = Color.parse(tone).oklch()[1:]
    chroma = min(tone_chroma, MAX_TINT_CHROMA) * max(0, min(100, amount)) / 100 * TINT_FACTOR
    return Palettes(
        p.seed, TONAL, p.primary, p.secondary, p.tertiary,
        KeyColor(tone_hue, chroma), KeyColor(tone_hue, chroma + 2 * HCT if chroma else 0),
    )


ANSI_HUES = (25, 145, 95, 260, 330, 200)
MAX_HARMONIZE_DEGREES = 15


def _harmonize(hue: float, toward: float, limit: float = MAX_HARMONIZE_DEGREES) -> float:
    delta = (toward - hue + 540) % 360 - 180
    return hue + max(-limit, min(limit, delta * 0.5))


def terminal(p: Palettes, dark: bool) -> dict[str, str]:
    n = p.neutral
    colors = {
        "Background": n.tone(6 if dark else 98).hex(),
        "Foreground": n.tone(90 if dark else 10).hex(),
        "TitlebarForeground": n.tone(80 if dark else 30).hex(),
        "Cursor": p.primary.tone(80 if dark else 40).hex(),
    }
    normal_l, bright_l = (0.70, 0.80) if dark else (0.50, 0.60)
    chroma = 0.13 if p.primary.chroma > 0 else 0.0
    for index, base in enumerate(ANSI_HUES, start=1):
        hue = _harmonize(base, p.primary.hue)
        colors[f"Color{index}"] = Color.from_oklch(normal_l, chroma, hue).hex()
        colors[f"Color{index + 8}"] = Color.from_oklch(bright_l, chroma * 0.9, hue).hex()
    colors["Color0"] = n.tone(20).hex()
    colors["Color7"] = n.tone(80).hex()
    colors["Color8"] = n.tone(40).hex()
    colors["Color15"] = n.tone(95).hex()
    return colors
