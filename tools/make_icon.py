from __future__ import annotations

import sys

from PIL import Image, ImageDraw

SIZE = 1024
SUPERSAMPLING = 4

RING = ("#e95420", "#e5a50a", "#2ec27e", "#3584e4", "#7764d8", "#d56199")


def _hex(value: str) -> tuple[int, int, int]:
    return tuple(int(value[i : i + 2], 16) for i in (1, 3, 5))


def main() -> int:
    out = sys.argv[1]
    big = SIZE * SUPERSAMPLING

    image = Image.new("RGB", (big, big))
    top, bottom = _hex("#3a3a40"), _hex("#1d1d20")
    draw = ImageDraw.Draw(image)
    for y in range(big):
        t = y / (big - 1)
        draw.line([(0, y), (big, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))

    center = big / 2
    outer = 330 * SUPERSAMPLING
    inner = 205 * SUPERSAMPLING
    gap_degrees = 7

    step = 360 / len(RING)
    for index, color in enumerate(RING):
        start = -90 + index * step + gap_degrees / 2
        end = start + step - gap_degrees
        draw.pieslice(
            [center - outer, center - outer, center + outer, center + outer],
            start,
            end,
            fill=_hex(color),
        )

    draw.ellipse([center - inner, center - inner, center + inner, center + inner], fill=_hex("#26262a"))
    core = 120 * SUPERSAMPLING
    draw.ellipse([center - core, center - core, center + core, center + core], fill=_hex("#f7f7f7"))

    image.resize((SIZE, SIZE), Image.Resampling.LANCZOS).save(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
