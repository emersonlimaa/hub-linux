from __future__ import annotations

import hashlib
import os
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

from mylinux import pyenv
from mylinux.aura import library, paths
from mylinux.aura.files import write_json
from mylinux.aura.library import Item
from mylinux.pyenv import uv_binary

DEPTH_VENV = paths.DATA / "venv"
DEPTH_PYTHON = "3.12"
DEPTH_PACKAGES = ("torch", "transformers", "pillow")
DEPTH_MODULES = ("torch", "transformers", "PIL")
DEPTH_WORKER = paths.PACKAGE_DATA / "depth.py"
DOWNLOAD_FLAG = "--download"
DEPTH_TIMEOUT_SECONDS = 600
DOWNLOAD_TIMEOUT_SECONDS = 1800
NOT_PREPARED = "as fotos em 3D ainda não estão preparadas: clique em Preparar ou rode mylinux aura prepare"
MAX_WIDTH = 3840
THUMBNAIL_SIZE = (384, 216)


class Photo3DError(Exception):
    pass


def available() -> bool:
    return pyenv.has_modules(DEPTH_VENV, *DEPTH_MODULES)


def _folder_name(source: Path) -> str:
    base = unicodedata.normalize("NFKD", source.stem).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-zA-Z0-9]+", "-", base).strip("-").lower()[:40] or "foto"
    digest = hashlib.sha1(str(source.resolve()).encode()).hexdigest()[:6]
    return f"{base}-{digest}"


def _hugging_face_env(offline: bool) -> dict[str, str]:
    hf_home = os.environ.get("HF_HOME") or str(Path.home() / ".cache" / "huggingface")
    switches = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"} if offline else {}
    return {**os.environ, **switches, "HF_HOME": hf_home}


def _worker(*args: str, offline: bool, timeout: int) -> subprocess.CompletedProcess:
    command = [str(pyenv.python_of(DEPTH_VENV)), "-I", str(DEPTH_WORKER), *args]
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=_hugging_face_env(offline))


def prepare(say=print) -> bool:
    uv = uv_binary()
    if uv is None:
        say(pyenv.MISSING_UV)
        return False
    if not pyenv.prepare(uv, DEPTH_VENV, DEPTH_PYTHON, "das fotos em 3D", DEPTH_PACKAGES,
                         "o PyTorch e o Transformers", say):
        return False
    say("baixando o modelo de profundidade (Depth Anything)…")
    try:
        result = _worker(DOWNLOAD_FLAG, offline=False, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        say("não deu: o download do modelo demorou demais")
        return False
    if result.returncode != 0:
        say(f"não deu: {pyenv.last_line(result)}")
        return False
    return available()


def depth_from_gpu(image: Path) -> Image.Image:
    if not available():
        raise Photo3DError(NOT_PREPARED)
    with tempfile.TemporaryDirectory(prefix="aura-") as folder:
        output = Path(folder) / "depth.png"
        try:
            result = _worker(str(image), str(output), offline=True, timeout=DEPTH_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            raise Photo3DError("a profundidade demorou demais") from None
        if result.returncode != 0 or not output.exists():
            raise Photo3DError(f"a profundidade falhou: {pyenv.last_line(result)}")
        with Image.open(output) as depth:
            return depth.convert("L")


def build_alpha(depth: Image.Image, size: tuple[int, int]) -> Image.Image:
    alpha = ImageOps.autocontrast(depth.convert("L").resize(size, Image.Resampling.BICUBIC))
    alpha = alpha.filter(ImageFilter.MaxFilter(9))
    alpha = alpha.filter(ImageFilter.GaussianBlur(radius=max(4, size[0] // 400)))
    return alpha.point(lambda v: 128 + v // 2)


def _load_photo(source: Path) -> Image.Image:
    try:
        with Image.open(source) as original:
            photo = ImageOps.exif_transpose(original).convert("RGB")
    except OSError as e:
        raise Photo3DError(f"não deu para abrir a foto: {e}") from None
    if photo.width > MAX_WIDTH:
        height = round(photo.height * MAX_WIDTH / photo.width)
        photo = photo.resize((MAX_WIDTH, height), Image.Resampling.LANCZOS)
    return photo


def _estimate_depth(photo: Image.Image, folder: Path, depth) -> Image.Image:
    reduced = folder / "input.jpg"
    photo.save(reduced, quality=92)
    try:
        return (depth or depth_from_gpu)(reduced)
    finally:
        reduced.unlink(missing_ok=True)


def generate(source: Path, name: str | None = None, root: Path | None = None, depth=None) -> Item:
    source = Path(source)
    photo = _load_photo(source)
    target = (root or paths.PHOTOS3D) / _folder_name(source)
    target.mkdir(parents=True, exist_ok=True)
    depth_map = _estimate_depth(photo, target, depth)
    image = photo.convert("RGBA")
    image.putalpha(build_alpha(depth_map, photo.size))
    image.save(target / library.PHOTO3D_IMAGE, optimize=False)
    thumbnail = ImageOps.fit(photo, THUMBNAIL_SIZE, Image.Resampling.LANCZOS)
    thumbnail.save(target / library.PHOTO3D_THUMBNAIL, quality=88)
    write_json(target / library.PHOTO3D_META, {"name": name or library.display_name(source), "source": str(source)})
    return library.photo3d_item(target)
