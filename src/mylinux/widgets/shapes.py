from __future__ import annotations

import hashlib
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from mylinux.paths import DATA_DIR

NO_SHAPE = "none"
ROUNDED = "rounded"
CIRCLE = "circle"
COOKIE = "cookie"
FLOWER = "flower"
CLOVER = "clover"
ARCH = "arch"
HEART = "heart"

SHAPES = {
    NO_SHAPE: "Retângulo (sem recorte)",
    ROUNDED: "Cantos arredondados",
    CIRCLE: "Círculo",
    COOKIE: "Biscoito",
    FLOWER: "Flor",
    CLOVER: "Trevo",
    ARCH: "Arco",
    HEART: "Coração",
}

RENDER_DIR = DATA_DIR / "widgets"

SQUARE = {CIRCLE, COOKIE, FLOWER, CLOVER, HEART}
WAVY = {COOKIE: (9, 0.06), FLOWER: (8, 0.14), CLOVER: (4, 0.2)}
SIZE = 640
SUPERSAMPLE = 4
MAX_RENDER_WIDTH = 900
WIDGET_SIDE = 260


def _wavy(size: int, waves: int, depth: float, steps: int = 720) -> list[tuple[float, float]]:
    center = size / 2
    base = center / (1 + depth)
    points = []
    for i in range(steps):
        angle = 2 * math.pi * i / steps
        radius = base * (1 + depth * math.cos(waves * angle))
        points.append((center + radius * math.cos(angle - math.pi / 2), center + radius * math.sin(angle - math.pi / 2)))
    return points


def _heart(size: int, steps: int = 720) -> list[tuple[float, float]]:
    raw = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        raw.append((x, y))
    xs, ys = [p[0] for p in raw], [p[1] for p in raw]
    span = max(max(xs) - min(xs), max(ys) - min(ys))
    scale = size * 0.98 / span
    offset_x = (size - (max(xs) - min(xs)) * scale) / 2 - min(xs) * scale
    offset_y = (size - (max(ys) - min(ys)) * scale) / 2 - min(ys) * scale
    return [(x * scale + offset_x, y * scale + offset_y) for x, y in raw]


def _draw_shape(draw: ImageDraw.ImageDraw, shape: str, w: int, h: int) -> None:
    if shape == CIRCLE:
        draw.ellipse((0, 0, w - 1, h - 1), fill=255)
    elif shape in WAVY:
        waves, depth = WAVY[shape]
        draw.polygon(_wavy(w, waves, depth), fill=255)
    elif shape == HEART:
        draw.polygon(_heart(w), fill=255)
    elif shape == ARCH:
        radius = w / 2
        draw.rectangle((0, radius, w - 1, h - 1), fill=255)
        draw.ellipse((0, 0, w - 1, 2 * radius), fill=255)
    elif shape == ROUNDED:
        draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=min(w, h) * 0.12, fill=255)
    else:
        draw.rectangle((0, 0, w - 1, h - 1), fill=255)


def mask(shape: str, width: int, height: int) -> Image.Image:
    big = Image.new("L", (width * SUPERSAMPLE, height * SUPERSAMPLE), 0)
    _draw_shape(ImageDraw.Draw(big), shape, *big.size)
    return big.resize((width, height), Image.Resampling.LANCZOS)


def _target_size(shape: str, image: Image.Image) -> tuple[int, int]:
    if shape in SQUARE:
        return SIZE, SIZE
    if shape == ARCH:
        return SIZE * 3 // 4, SIZE
    ratio = image.height / image.width
    width = min(MAX_RENDER_WIDTH, image.width)
    return width, max(1, round(width * ratio))


def _render_path(source: Path, shape: str, key: str) -> Path:
    digest = hashlib.sha1(f"{source}|{source.stat().st_mtime_ns}|{shape}".encode()).hexdigest()[:10]
    return RENDER_DIR / f"{key}-{digest}.png"


def _forget_others(key: str, keep: Path) -> None:
    for old in RENDER_DIR.glob(f"{key}-*.png"):
        if old != keep:
            old.unlink(missing_ok=True)


def render(source: Path | str, shape: str, key: str) -> tuple[Path, int, int]:
    source = Path(source)
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    out = _render_path(source, shape, key)
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert("RGBA")
    width, height = _target_size(shape, image)
    if not out.exists():
        fitted = ImageOps.fit(image, (width, height), Image.Resampling.LANCZOS)
        fitted.putalpha(mask(shape, width, height))
        fitted.save(out)
    _forget_others(key, out)
    scale = WIDGET_SIDE / max(width, height)
    return out, round(width * scale), round(height * scale)


def forget(key: str) -> None:
    for old in RENDER_DIR.glob(f"{key}-*.png"):
        old.unlink(missing_ok=True)
