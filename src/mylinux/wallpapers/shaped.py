from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image, ImageOps

from mylinux.paths import CACHE_DIR, DATA_DIR
from mylinux.theme import material
from mylinux.widgets import shapes

OUT_DIR = DATA_DIR / "wallpapers"
PREVIEW_DIR = CACHE_DIR / "previews"
FILE_PREFIX = "shape-"
KEEP_RECENT = 3

COLORS = {
    "dark": "Escura, da imagem",
    "light": "Clara, da imagem",
    "vivid": "Viva, da imagem",
}

SHAPES = {key: label for key, label in shapes.SHAPES.items() if key != shapes.NO_SHAPE}


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def material_hex(source: Path, mode: str) -> str:
    palettes = material.from_image(source, "tonal")
    if mode == "light":
        return palettes.primary.tone(90).hex()
    if mode == "vivid":
        return material.palettes(palettes.seed, "vibrant").primary.tone(40).hex()
    return palettes.primary.tone(15).hex()


def _shape_box(shape: str, side: int, image: Image.Image, width: int) -> tuple[int, int]:
    if shape in shapes.SQUARE:
        return side, side
    if shape == shapes.ARCH:
        return side * 3 // 4, side
    ratio = image.width / image.height
    return min(round(side * ratio), round(width * 0.9)), side


def _output_path(source: Path, shape: str, size: int, mode: str, width: int, height: int, folder: Path) -> Path:
    key = f"{source}|{source.stat().st_mtime_ns}|{shape}|{size}|{mode}|{width}x{height}"
    return folder / f"{FILE_PREFIX}{hashlib.sha1(key.encode()).hexdigest()[:12]}.png"


def compose(
    source: Path | str, shape: str, size: int, mode: str, width: int, height: int, preview: bool = False
) -> Path:
    source = Path(source)
    folder = PREVIEW_DIR if preview else OUT_DIR
    folder.mkdir(parents=True, exist_ok=True)
    out = _output_path(source, shape, size, mode, width, height, folder)
    if out.exists():
        return out

    side = max(16, round(min(width, height) * max(10, min(95, size)) / 100))
    with Image.open(source) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
    box = _shape_box(shape, side, image, width)
    fitted = ImageOps.fit(image, box, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (width, height), _rgb(material_hex(source, mode)))
    canvas.paste(fitted, ((width - box[0]) // 2, (height - box[1]) // 2), shapes.mask(shape, *box))
    canvas.save(out)
    _cleanup(folder)
    return out


def _cleanup(folder: Path) -> None:
    from mylinux.mural.config import Config as MuralConfig

    in_use = set(MuralConfig.load().wallpapers.values())
    files = sorted(folder.glob(f"{FILE_PREFIX}*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[KEEP_RECENT:]:
        if str(old) not in in_use:
            old.unlink(missing_ok=True)
