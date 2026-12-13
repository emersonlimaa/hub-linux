from __future__ import annotations

import hashlib
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from mylinux.aura import paths
from mylinux.aura.files import read_json, write_json

SHADER = "shader"
VIDEO = "video"
PHOTO3D = "photo3d"
VIDEO_SUFFIXES = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}
PHOTO3D_IMAGE = "photo3d.png"
PHOTO3D_THUMBNAIL = "thumbnail.jpg"
PHOTO3D_META = "meta.json"
VIDEO_THUMBNAIL_FILTER = "scale=384:216:force_original_aspect_ratio=increase,crop=384:216"


@dataclass(frozen=True)
class Item:
    id: str
    type: str
    name: str
    path: Path
    description: str = ""
    music: bool = False
    thumbnail: Path | None = None


def _existing(path: Path) -> Path | None:
    return path if path.exists() else None


def _read_dict(path: Path) -> dict:
    data = read_json(path, {})
    return data if isinstance(data, dict) else {}


def display_name(file: Path) -> str:
    return file.stem.replace("_", " ").replace("-", " ")


def load_shader(file: Path) -> Item:
    meta = _read_dict(file.with_suffix(".json"))
    return Item(
        id=file.stem,
        type=SHADER,
        name=str(meta.get("name") or file.stem.capitalize()),
        path=file,
        description=str(meta.get("description") or ""),
        music=meta.get("music") is True,
        thumbnail=_existing(file.with_suffix(".jpg")),
    )


def shaders(folder: Path | None = None) -> list[Item]:
    return [load_shader(file) for file in sorted((folder or paths.SHADERS).glob("*.glsl"))]


def _video_id(file: Path) -> str:
    return "video-" + hashlib.sha1(str(file.resolve()).encode()).hexdigest()[:10]


def _video_item(file: Path) -> Item:
    ident = _video_id(file)
    return Item(id=ident, type=VIDEO, name=display_name(file), path=file,
                thumbnail=_existing(paths.THUMBNAILS / f"{ident}.jpg"))


def _is_video(file: Path) -> bool:
    return file.suffix.lower() in VIDEO_SUFFIXES


def _folder_videos(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [file for file in sorted(folder.iterdir(), key=lambda p: p.name.lower()) if _is_video(file) and file.is_file()]


def _listed(listing: Path) -> list[str]:
    entries = read_json(listing, [])
    return [entry for entry in entries if isinstance(entry, str)] if isinstance(entries, list) else []


def videos(folder: Path | None = None, listing: Path | None = None) -> list[Item]:
    listed = [Path(entry) for entry in _listed(listing or paths.VIDEOS)]
    found = dict.fromkeys([*_folder_videos(folder or paths.VIDEO_FOLDER), *(f for f in listed if f.is_file())])
    return [_video_item(file) for file in found]


def add_video(file: Path, listing: Path | None = None) -> Item:
    file = file.resolve()
    if not _is_video(file):
        raise ValueError(f"formato de vídeo não aceito: {file.suffix or '(sem extensão)'}")
    if not file.is_file():
        raise FileNotFoundError(str(file))
    target = listing or paths.VIDEOS
    current = _listed(target)
    if str(file) not in current:
        write_json(target, [*current, str(file)])
    return _video_item(file)


def remove_video(item: Item, listing: Path | None = None) -> None:
    target = listing or paths.VIDEOS
    write_json(target, [entry for entry in _listed(target) if Path(entry).resolve() != item.path.resolve()])


def video_thumbnail(item: Item) -> Path | None:
    target = paths.THUMBNAILS / f"{item.id}.jpg"
    if target.exists():
        return target
    if not shutil.which("ffmpeg"):
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-loglevel", "error", "-y", "-ss", "1", "-i", str(item.path), "-frames:v", "1",
               "-vf", VIDEO_THUMBNAIL_FILTER, str(target)]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return _existing(target)


def photo3d_item(folder: Path) -> Item:
    meta = _read_dict(folder / PHOTO3D_META)
    return Item(
        id=f"photo3d-{folder.name}",
        type=PHOTO3D,
        name=str(meta.get("name") or folder.name),
        path=folder / PHOTO3D_IMAGE,
        description=str(meta.get("source") or ""),
        thumbnail=_existing(folder / PHOTO3D_THUMBNAIL),
    )


def photos3d(root: Path | None = None) -> list[Item]:
    root = root or paths.PHOTOS3D
    if not root.is_dir():
        return []
    folders = sorted(root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
    return [photo3d_item(folder) for folder in folders if (folder / PHOTO3D_IMAGE).is_file()]


def all_items() -> list[Item]:
    return [*shaders(), *videos(), *photos3d()]


def find(ident: str) -> Item | None:
    items = all_items()
    wanted = ident.strip().lower()
    by_id = next((item for item in items if item.id == ident), None)
    return by_id or next((item for item in items if item.name.lower() == wanted), None)
