from __future__ import annotations

import json
import shutil
import zipfile
from dataclasses import asdict
from pathlib import Path, PurePosixPath

from PIL import Image

from mylinux.looks import catalog
from mylinux.looks.catalog import Look
from mylinux.screen import panel as top_panel

MANIFEST = "mylinux-look.json"
ARCHIVE_IMAGES = "wallpapers"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}
MAX_FILES = 32
MAX_TOTAL_BYTES = 300 * 1024 * 1024
MAX_NAME = 60
MAX_DESCRIPTION = 300
MAX_BUTTONS = 80
MAX_CORNER_RADIUS = 48
SCALE_RANGE = (0.5, 2.5)
DEFAULT_ACCENT = "#3584e4"
DEFAULT_WIDGET_STYLE = "dark"
DEFAULT_MARGIN = [56, 64]
DEFAULT_POSITION = 80
DOCK_KEYS = {
    "position": str,
    "icon_size": int,
    "visibility": int,
    "extend": bool,
    "background": str,
    "opacity": (int, float),
}


class ShareError(ValueError):
    pass


def _forget_weather_place(data: dict) -> None:
    for widget in data.get("widgets", []):
        if widget.get("type") == "weather":
            widget.setdefault("options", {}).update(city="", lat=None, lon=None)


def _pack_images(archive: zipfile.ZipFile, mural: dict) -> None:
    packed: dict[str, str] = {}
    for connector, source in list(mural.items()):
        path = Path(source)
        if not path.is_file():
            mural.pop(connector)
            continue
        if source not in packed:
            packed[source] = f"{ARCHIVE_IMAGES}/{len(packed) + 1}{path.suffix.lower()}"
            archive.write(path, packed[source])
        mural[connector] = packed[source]


def export(look: Look, target: Path) -> Path:
    data = asdict(look)
    data["builtin"] = False
    _forget_weather_place(data)

    target = target if target.suffix == ".zip" else target.with_suffix(".zip")
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        _pack_images(archive, (data.get("wallpaper") or {}).get("mural") or {})
        archive.writestr(MANIFEST, json.dumps(data, indent=2, ensure_ascii=False))
    return target


def _color(value) -> str:
    from mylinux.theme.color import Color

    try:
        return Color.parse(str(value)).hex()
    except (ValueError, TypeError) as exc:
        raise ShareError(f"cor inválida: {value!r}") from exc


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _clean_panel(raw: dict) -> dict | None:
    panel = _dict(raw.get("panel"))
    if panel.get("style") not in top_panel.STYLES:
        return None
    return {"style": panel["style"], "opacity": max(0.0, min(1.0, float(panel.get("opacity", 1.0))))}


def _clean_dock(raw: dict) -> dict:
    dock = _dict(raw.get("dock"))
    clean = {key: dock[key] for key, kind in DOCK_KEYS.items() if isinstance(dock.get(key), kind)}
    if isinstance(dock.get("color"), str):
        clean["color"] = _color(dock["color"])
    return clean


def _clean_clock(raw: dict) -> dict:
    clock = _dict(raw.get("clock"))
    return {key: bool(clock[key]) for key in ("weekday", "seconds", "date") if key in clock}


def _clean_corners(raw: dict) -> dict | None:
    corners = raw.get("corners")
    if not isinstance(corners, dict):
        return None
    return {
        "enabled": bool(corners.get("enabled", False)),
        "radius": max(0, min(MAX_CORNER_RADIUS, int(corners.get("radius", top_panel.DEFAULT_CORNER_RADIUS)))),
        "hideFullscreen": bool(corners.get("hideFullscreen", True)),
    }


def _clean_margin(margin) -> list[int]:
    if isinstance(margin, list) and len(margin) == 2:
        return [int(margin[0]), int(margin[1])]
    return list(DEFAULT_MARGIN)


def _clean_widget(widget, model) -> dict | None:
    if not isinstance(widget, dict) or widget.get("type") not in model.TYPES:
        return None
    low, high = SCALE_RANGE
    item = {
        "type": widget["type"],
        "style": widget.get("style") if widget.get("style") in model.STYLES else DEFAULT_WIDGET_STYLE,
        "scale": max(low, min(high, float(widget.get("scale", 1.0)))),
        "options": dict(_dict(widget.get("options"))),
    }
    if "anchor" in widget:
        item["anchor"] = str(widget["anchor"])
        item["margin"] = _clean_margin(widget.get("margin", DEFAULT_MARGIN))
    else:
        item.update(
            monitor=str(widget.get("monitor", "")),
            x=int(widget.get("x", DEFAULT_POSITION)),
            y=int(widget.get("y", DEFAULT_POSITION)),
        )
    return item


def _clean(raw: dict) -> dict:
    from mylinux.widgets import model

    if not isinstance(raw, dict):
        raise ShareError("o tema não é um objeto JSON")
    clean = {
        "name": str(raw.get("name") or "Tema importado")[:MAX_NAME],
        "description": str(raw.get("description") or "")[:MAX_DESCRIPTION],
        "accent": _color(raw.get("accent", DEFAULT_ACCENT)),
        "tone": _color(raw.get("tone", raw.get("accent", DEFAULT_ACCENT))),
        "amount": max(0, min(100, int(raw.get("amount", 0)))),
        "dark": bool(raw.get("dark", True)),
    }
    panel = _clean_panel(raw)
    if panel is not None:
        clean["panel"] = panel
    clean["dock"] = _clean_dock(raw)
    if isinstance(raw.get("buttons"), str) and len(raw["buttons"]) < MAX_BUTTONS:
        clean["buttons"] = raw["buttons"]
    clean["clock"] = _clean_clock(raw)
    corners = _clean_corners(raw)
    if corners is not None:
        clean["corners"] = corners
    widgets = (_clean_widget(widget, model) for widget in raw.get("widgets") or [])
    clean["widgets"] = [widget for widget in widgets if widget is not None]
    return clean


def _read_manifest(archive: zipfile.ZipFile) -> dict:
    entries = archive.infolist()
    if len(entries) > MAX_FILES or sum(e.file_size for e in entries) > MAX_TOTAL_BYTES:
        raise ShareError("o arquivo é grande demais para um tema")
    try:
        return json.loads(archive.read(MANIFEST).decode("utf-8"))
    except KeyError as exc:
        raise ShareError("o zip não tem um tema do MyLinux") from exc
    except (ValueError, UnicodeDecodeError) as exc:
        raise ShareError("o tema está corrompido") from exc


def _safe_image_name(name) -> PurePosixPath | None:
    inner = PurePosixPath(str(name))
    if inner.is_absolute() or ".." in inner.parts or inner.suffix.lower() not in IMAGE_SUFFIXES:
        return None
    return inner


def _is_image(path: Path) -> bool:
    try:
        with Image.open(path) as image:
            image.verify()
    except Exception:
        return False
    return True


def _extract_image(archive: zipfile.ZipFile, inner: PurePosixPath, target: Path) -> bool:
    try:
        data = archive.read(str(inner))
    except KeyError:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    if _is_image(target):
        return True
    target.unlink(missing_ok=True)
    return False


def _archived_mural(raw: dict) -> dict:
    mural = _dict(raw.get("wallpaper")).get("mural") or {}
    return _dict(mural)


def _extract_mural(archive: zipfile.ZipFile, raw: dict, folder: Path) -> dict[str, str]:
    saved: dict[str, str] = {}
    mural: dict[str, str] = {}
    for connector, name in _archived_mural(raw).items():
        inner = _safe_image_name(name)
        if inner is None:
            continue
        if str(inner) not in saved:
            target = folder / f"{len(saved) + 1}{inner.suffix.lower()}"
            if not _extract_image(archive, inner, target):
                continue
            saved[str(inner)] = str(target)
        mural[str(connector)] = saved[str(inner)]
    return mural


def import_zip(source: Path) -> Look:
    try:
        archive = zipfile.ZipFile(source)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ShareError("não é um arquivo .zip") from exc

    with archive:
        raw = _read_manifest(archive)
        try:
            clean = _clean(raw)
        except (TypeError, ValueError) as exc:
            raise ShareError(f"o tema tem um campo inválido ({exc})") from exc
        look_id = catalog.new_id()
        folder = catalog.IMPORT_DIR / look_id
        try:
            mural = _extract_mural(archive, raw, folder)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    look = catalog.from_dict({**clean, "id": look_id, "builtin": False})
    look.wallpaper = {"mural": _for_these_screens(mural)} if mural else catalog.generated_wallpaper()
    catalog.save_user_look(look)
    return look


def _for_these_screens(mural: dict[str, str]) -> dict[str, str]:
    try:
        from mylinux.mural.layout import read_monitors

        monitors = read_monitors()
    except Exception:
        return mural
    first = next(iter(mural.values()))
    return {m.connector: mural.get(m.connector, first) for m in monitors} or mural
