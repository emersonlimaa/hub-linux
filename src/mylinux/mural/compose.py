from __future__ import annotations

from pathlib import Path

from PIL import Image

from mylinux.mural.layout import Monitor, bounding_box


class ComposeError(RuntimeError):
    pass


def _flatten(image: Image.Image, background: tuple[int, int, int]) -> Image.Image:
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, background)
        canvas.paste(rgba, mask=rgba.split()[-1])
        return canvas
    return image.convert("RGB")


def _cover_size(image: Image.Image, width: int, height: int) -> tuple[int, int]:
    source_ratio = image.width / image.height
    if source_ratio > width / height:
        return max(width, round(height * source_ratio)), height
    return width, max(height, round(width / source_ratio))


def _cover(image: Image.Image, width: int, height: int) -> Image.Image:
    if width <= 0 or height <= 0:
        raise ComposeError(f"tamanho inválido de tela: {width}×{height}")
    new_width, new_height = _cover_size(image, width, height)
    resized = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
    left = (new_width - width) // 2
    top = (new_height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def _open_flat(source: str, background: tuple[int, int, int]) -> Image.Image:
    path = Path(source).expanduser()
    try:
        with Image.open(path) as handle:
            return _flatten(handle, background)
    except (OSError, ValueError) as exc:
        raise ComposeError(f"não consegui ler {path}: {exc}") from exc


def compose(
    monitors: list[Monitor],
    wallpapers: dict[str, str],
    background: tuple[int, int, int] = (0, 0, 0),
) -> Image.Image:
    if not monitors:
        raise ComposeError("nenhuma tela para compor")

    origin_x, origin_y, width, height = bounding_box(monitors)
    supersample = max(1.0, max(m.scale for m in monitors))
    canvas = Image.new("RGB", (round(width * supersample), round(height * supersample)), background)

    for monitor in monitors:
        source = wallpapers.get(monitor.connector)
        if not source:
            continue
        tile = _cover(
            _open_flat(source, background),
            round(monitor.width * supersample),
            round(monitor.height * supersample),
        )
        position = (round((monitor.x - origin_x) * supersample), round((monitor.y - origin_y) * supersample))
        canvas.paste(tile, position)

    return canvas
