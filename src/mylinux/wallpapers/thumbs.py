from __future__ import annotations

import hashlib
import urllib.request
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from mylinux import USER_AGENT
from mylinux.paths import CACHE_DIR

THUMB_DIR = CACHE_DIR / "thumbnails"
WIDTH = 320


def _target(key: str) -> Path:
    return THUMB_DIR / f"{hashlib.sha1(key.encode()).hexdigest()}.jpg"


def _save(image: Image.Image, target: Path, width: int = WIDTH) -> Path:
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((width, width * 2))
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(".tmp")
    image.save(temp, "JPEG", quality=85)
    temp.replace(target)
    return target


def local(path: Path, width: int = WIDTH) -> Path:
    stat = path.stat()
    target = _target(f"{path}|{stat.st_mtime_ns}|{width}")
    if not target.exists():
        with Image.open(path) as image:
            image.draft("RGB", (width * 2, width * 2))
            _save(image, target, width)
    return target


def remote(url: str) -> Path:
    target = _target(url)
    if not target.exists():
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read()
        with Image.open(BytesIO(data)) as image:
            _save(image, target)
    return target
