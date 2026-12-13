from __future__ import annotations

import math
import re
import shutil
import subprocess
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from gi.repository import GLib
from PIL import Image, ImageDraw, ImageFont

from mylinux import USER_AGENT

APPS_DIR = Path(GLib.get_user_data_dir()) / "applications"
ICONS_DIR = Path(GLib.get_user_data_dir()) / "icons" / "hicolor" / "256x256" / "apps"
PREFIX = "mylinux-webapp-"
ICON_SIZE = 256
FAVICON_URL = "https://www.google.com/s2/favicons?domain={host}&sz=128"
SMALLEST_REAL_FAVICON = 32
INITIAL_FONT = "Ubuntu-B.ttf"
LIGHT_BACKGROUND = (246, 245, 244, 255)
LETTER_BACKGROUND = (53, 132, 228, 255)
DESKTOP_GROUP = "Desktop Entry"

BROWSERS = {
    "google-chrome": ("Google Chrome", ["google-chrome"], "chrome"),
    "google-chrome-stable": ("Google Chrome", ["google-chrome-stable"], "chrome"),
    "chromium": ("Chromium", ["chromium"], "chromium"),
    "chromium-browser": ("Chromium", ["chromium-browser"], "chromium"),
    "brave-browser": ("Brave", ["brave-browser"], "brave"),
    "microsoft-edge": ("Microsoft Edge", ["microsoft-edge"], "msedge"),
    "vivaldi": ("Vivaldi", ["vivaldi"], "vivaldi"),
    "com.google.Chrome": ("Google Chrome (Flatpak)", ["flatpak", "run", "com.google.Chrome"], "chrome"),
    "org.chromium.Chromium": ("Chromium (Flatpak)", ["flatpak", "run", "org.chromium.Chromium"], "chromium"),
    "com.brave.Browser": ("Brave (Flatpak)", ["flatpak", "run", "com.brave.Browser"], "brave"),
    "com.microsoft.Edge": ("Microsoft Edge (Flatpak)", ["flatpak", "run", "com.microsoft.Edge"], "msedge"),
}


@dataclass
class WebApp:
    slug: str
    name: str
    url: str
    browser: str

    @property
    def desktop_id(self) -> str:
        return f"{PREFIX}{self.slug}.desktop"

    @property
    def icon_path(self) -> Path:
        return ICONS_DIR / f"{PREFIX}{self.slug}.png"


def _installed_flatpaks() -> set[str]:
    try:
        result = subprocess.run(
            ["flatpak", "list", "--app", "--columns=application"], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return set(result.stdout.split())


def available_browsers() -> dict[str, str]:
    found: dict[str, str] = {}
    flatpaks: set[str] | None = None
    for browser_id, (name, command, _prefix) in BROWSERS.items():
        if command[0] != "flatpak":
            if shutil.which(command[0]) and name not in found.values():
                found[browser_id] = name
            continue
        if flatpaks is None:
            flatpaks = _installed_flatpaks()
        if browser_id in flatpaks:
            found[browser_id] = name
    return found


def normalize_url(url: str) -> str:
    url = url.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.IGNORECASE):
        url = f"https://{url}"
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("endereço inválido; use algo como https://music.youtube.com")
    return urllib.parse.urlunparse(parsed._replace(path=parsed.path or "/"))


def slugify(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "site"


def window_class(url: str, browser: str) -> str:
    parsed = urllib.parse.urlparse(url)
    path = (parsed.path or "/").replace("/", "_")
    prefix = BROWSERS.get(browser, ("", [], "chrome"))[2]
    return f"{prefix}-{parsed.netloc}_{path}-Default"


def quote_exec_argument(argument: str) -> str:
    escaped = argument.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
    return '"' + escaped.replace("%", "%%") + '"'


def desktop_entry(app: WebApp) -> str:
    _name, command, _prefix = BROWSERS[app.browser]
    host = urllib.parse.urlparse(app.url).netloc
    keyfile = GLib.KeyFile()
    keyfile.set_string(DESKTOP_GROUP, "Type", "Application")
    keyfile.set_string(DESKTOP_GROUP, "Name", app.name)
    keyfile.set_string(DESKTOP_GROUP, "Comment", f"{host}, como app (MyLinux)")
    keyfile.set_string(DESKTOP_GROUP, "Exec", " ".join([*command, quote_exec_argument(f"--app={app.url}")]))
    keyfile.set_string(DESKTOP_GROUP, "Icon", f"{PREFIX}{app.slug}")
    keyfile.set_string(DESKTOP_GROUP, "StartupWMClass", window_class(app.url, app.browser))
    keyfile.set_string(DESKTOP_GROUP, "Categories", "Network;")
    keyfile.set_string(DESKTOP_GROUP, "X-MyLinux-URL", app.url)
    keyfile.set_string(DESKTOP_GROUP, "X-MyLinux-Browser", app.browser)
    return keyfile.to_data()[0]


def _read_entry(path: Path) -> WebApp | None:
    keyfile = GLib.KeyFile()
    try:
        keyfile.load_from_file(str(path), GLib.KeyFileFlags.NONE)
        return WebApp(
            slug=path.stem.removeprefix(PREFIX),
            name=keyfile.get_string(DESKTOP_GROUP, "Name"),
            url=keyfile.get_string(DESKTOP_GROUP, "X-MyLinux-URL"),
            browser=keyfile.get_string(DESKTOP_GROUP, "X-MyLinux-Browser"),
        )
    except GLib.Error:
        return None


def load() -> list[WebApp]:
    apps = (_read_entry(path) for path in sorted(APPS_DIR.glob(f"{PREFIX}*.desktop")))
    return [app for app in apps if app is not None]


def _favicon(host: str) -> Image.Image | None:
    url = FAVICON_URL.format(host=urllib.parse.quote(host))
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=15) as response:
            image = Image.open(BytesIO(response.read()))
            image.load()
    except Exception:
        return None
    return image.convert("RGBA") if image.width >= SMALLEST_REAL_FAVICON else None


def squircle_mask(size: int) -> Image.Image:
    big = size * 4
    mask = Image.new("L", (big, big), 0)
    points = []
    for i in range(720):
        angle = 2 * math.pi * i / 720
        x = math.copysign(abs(math.cos(angle)) ** 0.4, math.cos(angle))
        y = math.copysign(abs(math.sin(angle)) ** 0.4, math.sin(angle))
        points.append((big / 2 + x * big / 2, big / 2 + y * big / 2))
    ImageDraw.Draw(mask).polygon(points, fill=255)
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def clip_to_squircle(icon: Image.Image) -> Image.Image:
    icon.putalpha(Image.composite(icon.getchannel("A"), Image.new("L", icon.size, 0), squircle_mask(icon.width)))
    return icon


def paste_centered(icon: Image.Image, picture: Image.Image, fraction: float) -> None:
    inner = round(icon.width * fraction)
    picture = picture.resize((inner, inner), Image.Resampling.LANCZOS)
    icon.alpha_composite(picture, ((icon.width - inner) // 2, (icon.height - inner) // 2))


def draw_initial(icon: Image.Image, name: str, fraction: float) -> None:
    font_size = round(icon.width * fraction)
    try:
        font = ImageFont.truetype(INITIAL_FONT, font_size)
    except OSError:
        font = ImageFont.load_default(font_size)
    letter = (name.strip()[:1] or "?").upper()
    ImageDraw.Draw(icon).text((icon.width / 2, icon.height / 2), letter, fill="white", font=font, anchor="mm")


def make_icon(name: str, host: str) -> Image.Image:
    favicon = _favicon(host)
    if favicon is not None:
        icon = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), LIGHT_BACKGROUND)
        paste_centered(icon, favicon, 0.6)
    else:
        icon = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), LETTER_BACKGROUND)
        draw_initial(icon, name, 0.55)
    return clip_to_squircle(icon)


def touch_icon_theme(icons_dir: Path) -> None:
    hicolor = icons_dir.parent.parent
    if hicolor.exists():
        hicolor.touch()


def _free_slug(name: str) -> str:
    base = slugify(name)
    existing = {app.slug for app in load()}
    slug, n = base, 2
    while slug in existing:
        slug, n = f"{base}-{n}", n + 1
    return slug


def create(name: str, url: str, browser: str) -> WebApp:
    if browser not in BROWSERS:
        raise ValueError("navegador desconhecido")
    url = normalize_url(url)
    host = urllib.parse.urlparse(url).netloc
    name = name.strip() or host
    app = WebApp(slug=_free_slug(name), name=name, url=url, browser=browser)

    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    make_icon(name, host).save(app.icon_path)
    touch_icon_theme(ICONS_DIR)
    APPS_DIR.mkdir(parents=True, exist_ok=True)
    (APPS_DIR / app.desktop_id).write_text(desktop_entry(app), encoding="utf-8")
    return app


def remove(app: WebApp) -> None:
    (APPS_DIR / app.desktop_id).unlink(missing_ok=True)
    app.icon_path.unlink(missing_ok=True)
    touch_icon_theme(ICONS_DIR)
