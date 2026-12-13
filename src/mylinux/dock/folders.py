from __future__ import annotations

import io
import subprocess
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from PIL import Image, ImageDraw  # noqa: E402

from mylinux import shell
from mylinux.paths import executable

PREFIX = "mylinux-folder-"
DEFAULT_NAME = "Pasta"
APPS_DIR = Path(GLib.get_user_data_dir()) / "applications"
ICONS_DIR = Path(GLib.get_user_data_dir()) / "icons" / "hicolor"
ICON_SIZES = (32, 48, 64, 128, 256)
ICON_APPS = 4

BUS = (
    "gdbus call --session --dest org.gnome.Shell --object-path /io/github/emersonlimaa/MyLinux "
    "--method io.github.emersonlimaa.MyLinux.ShowFolder"
)


@dataclass
class Folder:
    id: str
    name: str
    apps: list[str] = field(default_factory=list)
    took: list[str] = field(default_factory=list)

    @property
    def desktop_id(self) -> str:
        return f"{PREFIX}{self.id}.desktop"

    @property
    def icon_name(self) -> str:
        return f"{PREFIX}{self.id}"

    @property
    def icon_file(self) -> Path:
        return _icon_path(self, 256)


def _icon_path(folder: Folder, size: int) -> Path:
    return ICONS_DIR / f"{size}x{size}" / "apps" / f"{folder.icon_name}.png"


def _from_dict(raw: dict) -> Folder:
    return Folder(
        id=str(raw["id"]),
        name=str(raw.get("name", DEFAULT_NAME)),
        apps=[str(a) for a in raw.get("apps", [])],
        took=[str(a) for a in raw.get("took", [])],
    )


def load() -> list[Folder]:
    return [
        _from_dict(raw)
        for raw in shell.read_json("folders", [])
        if isinstance(raw, dict) and raw.get("id")
    ]


def _save(folders: list[Folder]) -> None:
    shell.write_json("folders", [asdict(f) for f in folders])


def _shell_settings() -> Gio.Settings:
    return Gio.Settings.new("org.gnome.shell")


def favorites() -> list[str]:
    return list(_shell_settings().get_strv("favorite-apps"))


def _set_favorites(ids: list[str]) -> None:
    unique = list(dict.fromkeys(ids))
    _shell_settings().set_strv("favorite-apps", unique)
    Gio.Settings.sync()


def _refresh_desktop_database() -> None:
    subprocess.run(["update-desktop-database", "-q", str(APPS_DIR)], check=False)


def _refresh_icon_cache() -> None:
    subprocess.run(["gtk-update-icon-cache", "-q", "-t", str(ICONS_DIR)], check=False)


def _write_desktop(folder: Folder) -> None:
    APPS_DIR.mkdir(parents=True, exist_ok=True)
    name = folder.name.replace("\n", " ").strip() or DEFAULT_NAME
    fallback = f"{executable()} folder {folder.id}"
    (APPS_DIR / folder.desktop_id).write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={name}\n"
        "Comment=Pasta do MyLinux\n"
        f"Icon={folder.icon_name}\n"
        f'Exec=sh -c "{BUS} {folder.id} >/dev/null 2>&1 || {fallback}"\n'
        "StartupNotify=false\n"
        "Terminal=false\n",
        encoding="utf-8",
    )
    _refresh_desktop_database()


def desktop_app(app_id: str) -> Gio.DesktopAppInfo | None:
    try:
        return Gio.DesktopAppInfo.new(app_id)
    except TypeError:
        return None


def _themed_icon_path(gicon: Gio.Icon, size: int) -> str | None:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, Gtk

    display = Gdk.Display.get_default()
    if display is None:
        return None
    paintable = Gtk.IconTheme.get_for_display(display).lookup_by_gicon(
        gicon, size, 1, Gtk.TextDirection.NONE, Gtk.IconLookupFlags(0)
    )
    file = paintable.get_file()
    return file.get_path() if file else None


def _icon_file_path(gicon: Gio.Icon, size: int) -> str | None:
    if isinstance(gicon, Gio.FileIcon):
        return gicon.get_file().get_path()
    return _themed_icon_path(gicon, size)


def _load_png(path: str, size: int) -> Image.Image | None:
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    try:
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
        _ok, data = pixbuf.save_to_bufferv("png", [], [])
    except GLib.Error:
        return None
    return Image.open(io.BytesIO(data)).convert("RGBA")


def app_icon(app_id: str, size: int) -> Image.Image | None:
    info = desktop_app(app_id)
    gicon = info.get_icon() if info else None
    if gicon is None:
        return None
    path = _icon_file_path(gicon, size)
    return _load_png(path, size) if path else None


def _translucent_tile(size: int) -> Image.Image:
    scale = 4
    big = size * scale
    tile = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    inset = round(big * 0.04)
    ImageDraw.Draw(tile).rounded_rectangle(
        [inset, inset, big - inset, big - inset],
        radius=round(big * 0.24),
        fill=(255, 255, 255, 52),
        outline=(255, 255, 255, 90),
        width=round(big * 0.012),
    )
    return tile.resize((size, size), Image.Resampling.LANCZOS)


def render_icon(apps: list[str], size: int = 256) -> Image.Image:
    tile = _translucent_tile(size)
    cell = round(size * 0.34)
    gap = round(size * 0.06)
    start = (size - 2 * cell - gap) // 2
    for index, app_id in enumerate(apps[:ICON_APPS]):
        image = app_icon(app_id, cell)
        if image is None:
            continue
        image = image.resize((cell, cell), Image.Resampling.LANCZOS)
        x = start + (index % 2) * (cell + gap)
        y = start + (index // 2) * (cell + gap)
        tile.alpha_composite(image, (x, y))
    return tile


def _write_icon(folder: Folder) -> None:
    image = render_icon(folder.apps)
    for size in ICON_SIZES:
        target = _icon_path(folder, size)
        target.parent.mkdir(parents=True, exist_ok=True)
        image.resize((size, size), Image.Resampling.LANCZOS).save(target)
    _refresh_icon_cache()


def _remove_files(folder: Folder) -> None:
    (APPS_DIR / folder.desktop_id).unlink(missing_ok=True)
    for size in ICON_SIZES:
        _icon_path(folder, size).unlink(missing_ok=True)
    _refresh_desktop_database()
    _refresh_icon_cache()


def _place_in_dock(favs: list[str], folder: Folder, taking: list[str], returning: list[str]) -> list[str]:
    favs = list(favs)
    if folder.desktop_id not in favs:
        spots = [favs.index(a) for a in taking]
        favs.insert(min(spots) if spots else len(favs), folder.desktop_id)

    favs = [a for a in favs if a not in taking]
    position = favs.index(folder.desktop_id)
    for offset, app_id in enumerate(a for a in returning if a not in favs):
        favs.insert(position + 1 + offset, app_id)
    return favs


def save(folder: Folder, take_from_dock: bool) -> Folder:
    folders = load()
    existing = next((f for f in folders if f.id == folder.id), None)
    took = existing.took if existing else []

    favs = favorites()
    returning = [a for a in took if not take_from_dock or a not in folder.apps]
    taking = [a for a in folder.apps if take_from_dock and a in favs and a not in took]
    favs = _place_in_dock(favs, folder, taking, returning)
    folder.took = [a for a in took if a not in returning] + taking

    _write_desktop(folder)
    _write_icon(folder)
    _save([folder if f.id == folder.id else f for f in folders] + ([] if existing else [folder]))
    _set_favorites(favs)
    return folder


def delete(folder: Folder) -> None:
    favs = favorites()
    position = favs.index(folder.desktop_id) if folder.desktop_id in favs else len(favs)
    favs = [a for a in favs if a != folder.desktop_id]
    for offset, app_id in enumerate(a for a in folder.took if a not in favs):
        favs.insert(position + offset, app_id)
    _set_favorites(favs)

    _save([f for f in load() if f.id != folder.id])
    _remove_files(folder)


def new(name: str, apps: list[str]) -> Folder:
    return Folder(id=uuid.uuid4().hex[:8], name=name, apps=apps)


def find(folder_id: str) -> Folder | None:
    return next((f for f in load() if f.id == folder_id), None)
