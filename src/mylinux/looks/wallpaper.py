from __future__ import annotations

import math
import random
from typing import Callable

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from mylinux.looks.catalog import AURORA, BUBBLES, DIAGONAL, LAYERS, WAVES
from mylinux.theme.color import Color, tint

MESH = (160, 90)
SMALL = (640, 360)
FULL_SIZE = (2560, 1440)
LAYERS_REFERENCE_WIDTH = 1280
GRAIN_TILE = 128
GRAIN_STRENGTH = 0.03

Size = tuple[int, int]


def _shade(color: Color, lightness: float, chroma_scale: float = 1.0) -> Color:
    _l, chroma, hue = color.oklch()
    return Color.from_oklch(lightness, chroma * chroma_scale, hue)


def _inverse_distance_mix(labs, u: float, v: float) -> Color:
    total = 0.0
    mix = [0.0, 0.0, 0.0]
    for x, y, lab in labs:
        weight = 1 / ((u - x) ** 2 + ((v - y) * 0.6) ** 2 + 0.002) ** 1.4
        total += weight
        for i in range(3):
            mix[i] += lab[i] * weight
    L, a, b = (m / total for m in mix)
    return Color.from_oklab(L, a, b)


def _mesh(points: list[tuple[float, float, Color]]) -> Image.Image:
    labs = [(x, y, color.oklab()) for x, y, color in points]
    width, height = MESH
    image = Image.new("RGB", MESH)
    pixels = image.load()
    for py in range(height):
        v = py / (height - 1)
        for px in range(width):
            pixels[px, py] = _inverse_distance_mix(labs, px / (width - 1), v).rgb255()
    return image


def _gradient(size: Size, top: Color, bottom: Color) -> Image.Image:
    width, height = size
    a, b = top.oklab(), bottom.oklab()
    column = Image.new("RGB", (1, height))
    for y in range(height):
        t = y / max(1, height - 1)
        L, A, B = (a[i] + (b[i] - a[i]) * t for i in range(3))
        column.putpixel((0, y), Color.from_oklab(L, A, B).rgb255())
    return column.resize(size, Image.Resampling.BILINEAR)


def _layer_palette(look) -> list[Color]:
    palette = [Color.parse(c) for c in look.wallpaper.get("colors", [])]
    if len(palette) >= 4:
        return palette
    accent, tone = Color.parse(look.accent), Color.parse(look.tone)
    return [_shade(tone, 0.16), _shade(accent, 0.3), _shade(accent, 0.6), _shade(tone, 0.5), _shade(accent, 0.42)]


def _back_glow(size: Size, color: Color, k: float) -> Image.Image:
    width, height = size
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    light = _shade(color, 0.75, 0.9)
    ImageDraw.Draw(glow).ellipse(
        [width * 0.3, height * 0.12, width * 1.2, height * 0.85], fill=(*light.rgb255(), 95)
    )
    return glow.filter(ImageFilter.GaussianBlur(140 * k))


def _crest(rng: random.Random, size: Size, depth: float) -> Callable[[float], float]:
    width, height = size
    base = height * (0.3 + 0.5 * depth)
    tilt = height * rng.uniform(0.22, 0.34) * (1 - 0.4 * depth)
    waves = [
        (height * rng.uniform(0.07, 0.12), rng.uniform(0.45, 0.8), rng.uniform(0, math.tau)),
        (height * rng.uniform(0.012, 0.025), rng.uniform(1.5, 2.2), rng.uniform(0, math.tau)),
    ]

    def crest(x: float) -> float:
        u = x / width
        y = base + tilt * (0.5 - u)
        for amplitude, frequency, phase in waves:
            y += amplitude * math.sin(u * math.tau * frequency + phase)
        return y

    return crest


def _band_shape(crest: Callable[[float], float], size: Size, k: float) -> list[tuple[float, float]]:
    width, height = size
    step = max(2, round(4 * k))
    line = [(x, crest(x)) for x in range(-step * 10, width + step * 10, step)]
    return [*line, (width + 40 * k, height + 40 * k), (-40 * k, height + 40 * k)]


def _band_shadow(shape, size: Size, k: float) -> Image.Image:
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).polygon([(x, y - 10 * k) for x, y in shape], fill=(0, 0, 12, 110))
    return shadow.filter(ImageFilter.GaussianBlur(28 * k))


def _band_fill(color: Color, shape, size: Size, depth: float, k: float) -> tuple[Image.Image, Image.Image]:
    lightness, _c, _h = color.oklch()
    top_color = _shade(color, min(0.92, lightness + 0.1))
    bottom_color = _shade(color, max(0.12, lightness * (0.45 - 0.15 * depth)), 0.85)
    fill = _gradient(size, top_color, bottom_color).convert("RGBA")
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon(shape, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(0.8 * k))
    fill.putalpha(mask)
    return fill, mask


def _band_rim(mask: Image.Image, size: Size, depth: float, k: float) -> Image.Image:
    lowered = Image.new("L", size, 0)
    lowered.paste(mask, (0, max(1, round(2.5 * k))))
    rim = ImageChops.subtract(mask, lowered).filter(ImageFilter.GaussianBlur(0.6 * k))
    strength = (90 - 40 * depth) / 255
    edge = Image.new("RGBA", size, (255, 255, 255, 0))
    edge.putalpha(rim.point(lambda value: round(value * strength)))
    return edge


def _layers(look, rng: random.Random, size: Size) -> Image.Image:
    sky_top, sky_bottom, *bands = _layer_palette(look)
    k = size[0] / LAYERS_REFERENCE_WIDTH

    image = _gradient(size, sky_top, sky_bottom).convert("RGBA")
    image.alpha_composite(_back_glow(size, bands[0], k))

    for index, color in enumerate(bands):
        depth = index / max(1, len(bands) - 1)
        shape = _band_shape(_crest(rng, size, depth), size, k)
        image.alpha_composite(_band_shadow(shape, size, k))
        fill, mask = _band_fill(color, shape, size, depth, k)
        image.alpha_composite(fill)
        image.alpha_composite(_band_rim(mask, size, depth, k))

    return image.convert("RGB")


def _mesh_colors(look, accent: Color, tone: Color) -> tuple[Color, Color, list[Color], tuple[int, int, int, int]]:
    strength = max(0.5, look.amount / 100)
    if look.dark:
        deep = tint(Color.parse("#0b0b0e"), tone, strength)
        night = tint(Color.parse("#18181d"), tone, strength)
        colors = [_shade(accent, 0.5), _shade(tone, 0.36), _shade(accent, 0.28, 0.8)]
        glow = (*_shade(accent, 0.72).rgb255(), 150)
    else:
        deep = tint(Color.parse("#eef0f4"), tone, strength)
        night = tint(Color.parse("#f8f8fa"), tone, strength)
        colors = [_shade(accent, 0.84, 0.6), _shade(tone, 0.9, 0.7), _shade(accent, 0.93, 0.4)]
        glow = (255, 255, 255, 150)
    return deep, night, colors, glow


def _mesh_points(pattern: str, deep: Color, night: Color, colors: list[Color], rng: random.Random):
    points = [(0.0, 0.0, night), (1.0, 1.0, deep), (1.0, 0.0, deep)]
    if pattern == DIAGONAL:
        return points + [(0.15, 0.85, colors[0]), (0.55, 0.45, colors[1]), (0.9, 0.15, colors[2])]
    for color in colors:
        points.append((rng.uniform(0.1, 0.9), rng.uniform(0.35, 1.0), color))
    return points


def _paint_waves(paint: ImageDraw.ImageDraw, glow, rng: random.Random) -> int:
    width, height = SMALL
    for index in range(3):
        base_y = height * (0.52 + 0.13 * index)
        amplitude = height * rng.uniform(0.05, 0.09)
        phase = rng.uniform(0, math.tau)
        crest = [
            (x, base_y + math.sin(x / width * math.tau * 0.8 + phase) * amplitude)
            for x in range(-20, width + 40, 8)
        ]
        paint.polygon([*crest, (width + 40, height + 40), (-20, height + 40)], fill=(*glow[:3], 34 - index * 8))
    return 3


def _paint_aurora(paint: ImageDraw.ImageDraw, glow, rng: random.Random) -> int:
    width, height = SMALL
    phase = rng.uniform(0, math.tau)
    for x in range(-40, width + 40, 4):
        y = height * 0.42 + math.sin(x / width * math.pi * 1.6 + phase) * height * 0.16
        paint.ellipse([x - 30, y - 70, x + 30, y + 30], fill=(*glow[:3], 18))
    return 26


def _paint_bubbles(paint: ImageDraw.ImageDraw, glow, rng: random.Random) -> int:
    width, height = SMALL
    for _ in range(5):
        r = rng.uniform(0.05, 0.16) * width
        cx, cy = rng.uniform(0, width), rng.uniform(0, height)
        paint.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(*glow[:3], rng.randint(20, 46)))
    return 10


PAINTERS = {WAVES: _paint_waves, AURORA: _paint_aurora, BUBBLES: _paint_bubbles}


def _pattern_layer(pattern: str, glow, rng: random.Random) -> Image.Image:
    layer = Image.new("RGBA", SMALL, (0, 0, 0, 0))
    painter = PAINTERS.get(pattern)
    if painter is None:
        return layer
    blur = painter(ImageDraw.Draw(layer), glow, rng)
    return layer.filter(ImageFilter.GaussianBlur(blur))


def render(look, size: Size = FULL_SIZE) -> Image.Image:
    rng = random.Random(look.id)
    pattern = look.wallpaper.get("pattern", BUBBLES)
    if pattern == LAYERS:
        return _grain(_layers(look, rng, size), rng, size)

    deep, night, colors, glow = _mesh_colors(look, Color.parse(look.accent), Color.parse(look.tone))
    points = _mesh_points(pattern, deep, night, colors, rng)
    image = _mesh(points).resize(SMALL, Image.Resampling.BICUBIC).convert("RGBA")
    image.alpha_composite(_pattern_layer(pattern, glow, rng))
    return _grain(image.convert("RGB").resize(size, Image.Resampling.BICUBIC), rng, size)


def _grain(image: Image.Image, rng: random.Random, size: Size) -> Image.Image:
    tile = Image.frombytes(
        "L", (GRAIN_TILE, GRAIN_TILE), bytes(rng.randrange(88, 168) for _ in range(GRAIN_TILE * GRAIN_TILE))
    )
    noise = Image.new("L", size)
    for x in range(0, size[0], GRAIN_TILE):
        for y in range(0, size[1], GRAIN_TILE):
            noise.paste(tile, (x, y))
    return Image.blend(image, noise.convert("RGB"), GRAIN_STRENGTH)
