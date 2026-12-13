from __future__ import annotations

import logging
import socket
import subprocess
import threading
import time
from io import BytesIO
from pathlib import Path

from mylinux import __version__
from mylinux.remote import lyrics, media, system
from mylinux.remote.routine_wire import routine_in, routine_out

log = logging.getLogger("mylinux")

ALERT_WAIT_MAX_S = 25
POWER_CACHE_S = 30
SERVICES_CACHE_S = 30
ROUTINE_CONTEXT_CACHE_S = 60
SUSPEND_DELAY_S = 1.5
COVER_SIZE = 512
TRANSFER_THUMBNAIL_SIZE = 384
APP_ICON_SIZE = 96
MAX_TASK_LENGTH = 200
MAX_INTERVAL_MIN = 1440
MAX_UPLOAD_STEM = 60
RECENT_REQUESTS = 3
LISTED_REQUESTS = 10
TODAY_TODO_LIMIT = 30
TODAY_ITEM_KEYS = ("id", "project", "text", "command", "type", "today")
PHONE = "phone"
SELF_UNIT = "mylinux.service"
SERVICE_ACTIONS = {"turn_on": "start", "turn_off": "stop", "restart": "restart"}
WALLPAPER_SUFFIXES = {"jpeg": ".jpg", "png": ".png", "webp": ".webp"}
COLOR_SOURCES = ("wallpaper", "manual")
TODAY_STATES = ("done", "dismissed", "open")
POWER_VERBS = {"turn_off": "desligar", "restart": "reiniciar", "suspend": "suspender"}
POWER_DONE = {
    "turn_off": "{pc} desliga em 1 minuto. Dá para cancelar na tela dele.",
    "restart": "{pc} reinicia em 1 minuto. Dá para cancelar na tela dele.",
    "suspend": "{pc} vai suspender",
}
CLIPBOARD_MISSING = ("Guardado no PC, mas não deu para pôr na área de transferência dele. "
                     "Saia e entre na sessão do PC para ligar a extensão nova do MyLinux.")
TRANSFER_GONE = "esse item não está mais na área de transferência"
ROUTINE_GONE = "essa rotina não existe no PC"
CONNECTION_GONE = "Essa conexão não está mais na lista."


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class TimedValue:
    def __init__(self, seconds: float, clock=time.monotonic) -> None:
        self._seconds = seconds
        self._clock = clock
        self._stamp: float | None = None
        self._value = None

    def get(self, compute):
        if self._stamp is None or self._clock() - self._stamp > self._seconds:
            self.set(compute())
        return self._value

    def set(self, value) -> None:
        self._stamp, self._value = self._clock(), value

    def clear(self) -> None:
        self._stamp = None


def _later(seconds: float, function) -> None:
    timer = threading.Timer(seconds, function)
    timer.daemon = True
    timer.start()


def _number(text: str | None) -> int | None:
    return int(text) if (text or "").isdigit() else None


def _image_kind(data: bytes) -> str:
    from PIL import Image

    try:
        with Image.open(BytesIO(data)) as image:
            image.verify()
            return (image.format or "").lower()
    except Exception as exc:
        raise ApiError(400, "não é uma imagem") from exc


def _as_png(data: bytes) -> bytes | None:
    from PIL import Image

    try:
        with Image.open(BytesIO(data)) as image:
            out = BytesIO()
            image.save(out, "PNG")
        return out.getvalue()
    except Exception:  # noqa: BLE001
        return None


def _free_name(folder: Path, stem: str, suffix: str) -> Path:
    target = folder / f"phone-{stem}{suffix}"
    n = 2
    while target.exists():
        target = folder / f"phone-{stem}-{n}{suffix}"
        n += 1
    return target


def _safe_stem(name: str) -> str:
    stem = "".join(c if c.isalnum() or c in "-_" else "-" for c in Path(name or "photo").stem)
    return stem[:MAX_UPLOAD_STEM] or "photo"


class Api:
    def __init__(self, main=lambda fn: fn(), power=None, later=_later, servers=None, claude=None,
                 transfer=None, clip=None, requests=None, smarthome=None, downloads=None) -> None:
        self._main = main
        self._power = power
        self._later = later
        self._servers = servers
        self._claude = claude
        self._transfer_store = transfer
        self._clipper = clip
        self._requests = requests
        self._smarthome = smarthome
        self._downloads = downloads
        self._cpu = system.CpuMeter()
        self._power_cache = TimedValue(POWER_CACHE_S)
        self._watched = TimedValue(SERVICES_CACHE_S)
        self._templates_cache = TimedValue(ROUTINE_CONTEXT_CACHE_S)
        self._options_cache = TimedValue(ROUTINE_CONTEXT_CACHE_S)
        self._icons: dict[str, bytes | None] = {}

    def hello(self, fingerprint: str) -> dict:
        return {"app": "mylinux", "version": __version__, "name": socket.gethostname(), "fp": fingerprint}

    def state(self) -> dict:
        return {
            "pc": {"name": socket.gethostname(), "version": __version__},
            "theme": self._main(self._theme_state),
            "music": self._music(),
            "volume": system.volume(),
            "wallpaper": self._wallpaper_state(),
            "system": system.system_state(self._cpu),
            "routines": self.routines(),
            "services": self.services(),
            "power": self.power_actions(),
            "downloads": self._optional("downloads", self._downloads_summary, None),
            "requests": self._optional("pedidos", self._recent_requests, []),
            "voice": self._optional("voz", self._voice, None),
            "today": self._optional("hoje", self._today_summary, None),
        }

    @staticmethod
    def _optional(label: str, read, default):
        try:
            return read()
        except Exception as exc:  # noqa: BLE001
            log.warning("controle remoto: sem %s no estado (%s)", label, exc)
            return default

    def _theme_state(self) -> dict:
        from mylinux.theme import system as theme_system
        from mylinux.theme.apply import State
        from mylinux.theme.config import ThemeConfig

        config = ThemeConfig.load()
        return {
            "applied": State.load().applied,
            "dark": theme_system.is_dark(),
            "accent": config.accent,
            "tone": config.tone,
            "intensity": config.amount,
            "palette": config.preset,
            "source": config.source,
            "variant": config.variant,
        }

    def _music(self) -> dict | None:
        playing = media.now_playing()
        if playing is None:
            return None
        lines = lyrics.lines_for(playing["title"], playing["artist"], playing["album"], playing["length_ms"])
        art = playing["art"]
        return {
            "player": playing["player"],
            "title": playing["title"],
            "artist": playing["artist"],
            "album": playing["album"],
            "playing": playing["playing"],
            "position": playing["position_ms"],
            "duration": playing["length_ms"],
            "cover": media.art_id(art) if media.art_file(art) is not None else "",
            "lyrics": lyrics.window(lines, playing["position_ms"]) if lines else None,
            "fetching_lyrics": lines is None,
            "can_previous": playing["can_previous"],
            "can_next": playing["can_next"],
        }

    def _wallpaper_state(self) -> dict:
        from mylinux.wallpapers.config import WallConfig

        config = WallConfig.load()
        return {
            "auto_rotate": config.rotate,
            "interval": config.interval,
            "current": Path(config.last_image).name if config.last_image else "",
        }

    def colors(self) -> dict:
        from mylinux.theme.material import VARIANTS
        from mylinux.theme.palette import PRESETS

        return {
            "palettes": [{"id": p.id, "name": p.name, "accent": p.accent, "tone": p.tone} for p in PRESETS],
            "variants": [{"id": key, "name": name} for key, name in VARIANTS.items()],
        }

    def set_colors(self, body: dict) -> dict:
        def work() -> dict:
            from mylinux.screen import panel
            from mylinux.theme import apply as theme
            from mylinux.theme.config import ThemeConfig

            config = ThemeConfig.load()
            self._apply_color_body(config, body)
            config.save()
            theme.apply(config)
            panel.refresh()
            return self._theme_state()

        return self._main(work)

    @staticmethod
    def _apply_color_body(config, body: dict) -> None:
        from mylinux.theme.color import Color
        from mylinux.theme.material import VARIANTS
        from mylinux.theme.palette import find_preset

        if body.get("palette"):
            preset = find_preset(str(body["palette"]))
            if preset is None:
                raise ApiError(400, "paleta desconhecida")
            config.use_preset(preset)
            config.source = "manual"
        for key in ("accent", "tone"):
            if body.get(key):
                try:
                    setattr(config, key, Color.parse(str(body[key])).hex())
                except ValueError as exc:
                    raise ApiError(400, f"cor inválida: {body[key]}") from exc
                config.preset, config.source = "", "manual"
        if body.get("intensity") is not None:
            config.amount = max(0, min(100, int(body["intensity"])))
            config.preset = ""
        if body.get("source") in COLOR_SOURCES:
            config.source = body["source"]
        if body.get("variant") in VARIANTS:
            config.variant = body["variant"]

    def reset_colors(self) -> dict:
        def work() -> dict:
            from mylinux.screen import panel
            from mylinux.theme import apply as theme

            theme.reset()
            panel.refresh()
            return self._theme_state()

        return self._main(work)

    def set_dark(self, dark: bool) -> dict:
        def work() -> dict:
            from gi.repository import Gio

            Gio.Settings.new("org.gnome.desktop.interface").set_string(
                "color-scheme", "prefer-dark" if dark else "default"
            )
            Gio.Settings.sync()
            return self._theme_state()

        return self._main(work)

    def looks(self) -> list[dict]:
        from mylinux.looks import catalog

        return [
            {"id": look.id, "name": look.name, "description": look.description, "ready": look.builtin}
            for look in (*catalog.BUILTIN, *catalog.user_looks())
        ]

    @staticmethod
    def _look(look_id: str):
        from mylinux.looks import catalog

        look = catalog.find(look_id)
        if look is None:
            raise ApiError(404, "tema não existe")
        return look

    def look_preview(self, look_id: str) -> tuple[bytes, str]:
        from mylinux.looks import preview

        path = preview.path_for(self._look(look_id))
        return path.read_bytes(), "image/jpeg" if path.suffix == ".jpg" else "image/png"

    def apply_look(self, look_id: str) -> dict:
        from mylinux.looks import apply as looks

        look = self._look(look_id)
        return {"done": self._main(lambda: looks.apply(look, set(looks.PARTS)))}

    def wallpapers(self) -> dict:
        from mylinux.wallpapers.config import WallConfig, images

        config = WallConfig.load()
        return {
            "folder": config.folder_path.name,
            "images": [p.name for p in images(config.folder_path)],
            "auto_rotate": config.rotate,
            "interval": config.interval,
        }

    @staticmethod
    def _wallpaper_path(name: str) -> Path:
        from mylinux.wallpapers.config import WallConfig, images

        folder = WallConfig.load().folder_path
        path = next((p for p in images(folder) if p.name == name), None)
        if path is None:
            raise ApiError(404, "imagem não está na pasta")
        return path

    def wallpaper_thumb(self, name: str) -> tuple[bytes, str]:
        from mylinux.wallpapers import thumbs

        return thumbs.local(self._wallpaper_path(name)).read_bytes(), "image/jpeg"

    def _set_wallpaper(self, path: Path) -> dict:
        from mylinux.wallpapers.apply import set_everywhere

        self._main(lambda: set_everywhere(path))
        return {"current": path.name}

    def use_wallpaper(self, name: str) -> dict:
        return self._set_wallpaper(self._wallpaper_path(name))

    def next_wallpaper(self) -> dict:
        from mylinux.wallpapers.watch import change_now

        image = self._main(change_now)
        if image is None:
            raise ApiError(409, "a pasta não tem imagens")
        return {"current": image.name}

    def upload_wallpaper(self, name: str, data: bytes) -> dict:
        from mylinux.wallpapers.config import WallConfig

        suffix = WALLPAPER_SUFFIXES.get(_image_kind(data))
        if suffix is None:
            raise ApiError(400, "use JPEG, PNG ou WebP")
        folder = WallConfig.load().folder_path
        folder.mkdir(parents=True, exist_ok=True)
        target = _free_name(folder, _safe_stem(name), suffix)
        target.write_bytes(data)
        return self._set_wallpaper(target)

    def set_rotation(self, body: dict) -> dict:
        from mylinux.wallpapers.config import WallConfig

        config = WallConfig.load()
        if "on" in body:
            config.rotate = bool(body["on"])
        if body.get("interval"):
            config.interval = max(1, min(MAX_INTERVAL_MIN, int(body["interval"])))
        config.save()
        return self._wallpaper_state()

    def tasks(self) -> list[dict]:
        from mylinux.widgets import todo

        return [{"id": i["id"], "text": i["text"], "done": i["done"]} for i in todo.load()]

    def add_task(self, text: str) -> list[dict]:
        from mylinux.widgets import todo

        if not (text or "").strip():
            raise ApiError(400, "tarefa vazia")
        todo.add(text[:MAX_TASK_LENGTH])
        return self.tasks()

    def toggle_task(self, task_id: str) -> list[dict]:
        from mylinux.widgets import todo

        todo.toggle(task_id)
        return self.tasks()

    def remove_task(self, task_id: str) -> list[dict]:
        from mylinux.widgets import todo

        todo.remove(task_id)
        return self.tasks()

    def music(self, action: str) -> dict:
        if action not in media.ACTIONS:
            raise ApiError(404, "ação desconhecida")
        if not media.control(action):
            raise ApiError(409, "nada tocando")
        return {"music": self._music()}

    def cover(self) -> tuple[bytes, str]:
        from mylinux.wallpapers import thumbs

        playing = media.now_playing()
        path = media.art_file(playing["art"]) if playing else None
        if path is None:
            raise ApiError(404, "sem capa")
        try:
            return thumbs.local(path, COVER_SIZE).read_bytes(), "image/jpeg"
        except OSError as exc:
            raise ApiError(404, "sem capa") from exc

    def volume(self, body: dict) -> dict:
        try:
            if body.get("muted") == "toggle":
                system.toggle_mute()
            elif body.get("step"):
                system.change_volume(int(body["step"]))
        except (OSError, subprocess.SubprocessError) as exc:
            raise ApiError(503, "não consegui mudar o volume") from exc
        return {"volume": system.volume()}

    def routines(self) -> dict:
        from mylinux.routines import launch, model

        active = launch.read_active()

        def card(routine_id: str, routine) -> dict:
            return {"id": routine_id, "name": routine.name, "icon": routine.icon, "color": routine.color,
                    "summary": launch.describe(routine)}

        return {
            "list": [card(r.id, r) for r in model.load()],
            "active": {"id": active["routine"], "name": active.get("name") or active["routine"],
                       "since": int(active.get("started", 0))} if active else None,
            "templates": [card(key, r) for key, r in self._templates()],
        }

    def _context(self) -> tuple[set[str], list[str]]:
        from gi.repository import Gio

        installed = {a.get_id() for a in Gio.AppInfo.get_all() if a.get_id()}
        monitors = sorted(self._monitors(), key=lambda m: (not m.primary, m.x))
        return installed, [m.connector for m in monitors]

    @staticmethod
    def _monitors() -> list:
        try:
            from mylinux.mural.layout import read_monitors

            return read_monitors()
        except Exception:  # noqa: BLE001
            return []

    def _templates(self) -> list:
        from mylinux.routines import model

        def build() -> list:
            installed, screens = self._context()
            return [(key, model.from_template(key, [], installed, screens)) for key in model.TEMPLATES]

        return self._templates_cache.get(build)

    @staticmethod
    def _routine(routines: list, routine_id: str):
        from mylinux.routines import model

        routine = model.find(routines, routine_id)
        if routine is None:
            raise ApiError(404, ROUTINE_GONE)
        return routine

    def routine_detail(self, routine_id: str) -> dict:
        from mylinux.routines import model

        return routine_out(self._routine(model.load(), routine_id))

    def save_routine(self, body: dict) -> dict:
        from mylinux.routines import model, shortcut

        routines = model.load()
        current = model.find(routines, str(body.get("id") or "")) if body.get("id") else None
        name = str(body.get("name", "")).strip()
        try:
            routine = routine_in(body, current.id if current else model.new_id(name or "rotina", routines))
        except ValueError as exc:
            raise ApiError(400, str(exc)) from exc
        if current is None:
            routines.append(routine)
        else:
            routines[routines.index(current)] = routine
        model.save(routines)
        try:
            shortcut.write(routine, shortcut.theme_symbol(routine.icon))
            shortcut.sync(routines)
        except OSError:
            pass
        return {"routine": routine_out(routine), "routines": self.routines()}

    def delete_routine(self, routine_id: str) -> dict:
        from mylinux.routines import launch, model, shortcut

        routines = model.load()
        routine = self._routine(routines, routine_id)
        active = launch.read_active()
        if active and active.get("routine") == routine.id:
            launch.stop()
        model.save([r for r in routines if r.id != routine.id])
        shortcut.remove(routine.id)
        return {"routines": self.routines(), "name": routine.name}

    def routine_options(self) -> dict:
        return self._options_cache.get(self._build_routine_options)

    def _build_routine_options(self) -> dict:
        import shutil

        from gi.repository import Gio

        from mylinux.routines import launch, model

        default = Gio.AppInfo.get_default_for_type("x-scheme-handler/https", False)
        return {
            "apps": [{"id": a.get_id(), "name": a.get_name()} for a in launch.installed_apps() if a.get_id()],
            "browsers": [
                {"id": i, "name": n, "profiles": [{"id": d, "name": p} for d, p in
                                                  launch.browser_profiles(i or launch.default_browser_id())]}
                for i, n in launch.browsers()
            ],
            "default_browser": default.get_id() if default else "",
            "monitors": [
                {"id": m.connector, "name": m.label, "primary": m.primary, "x": m.x, "y": m.y,
                 "width": m.width, "height": m.height}
                for m in sorted(self._monitors(), key=lambda m: m.x)
            ],
            "places": [{"id": k, "name": label, "rect": rect} for k, (label, rect) in model.PLACES.items()],
            "power": [{"id": k, "name": v} for k, v in model.POWER.items()],
            "power_available": shutil.which("powerprofilesctl") is not None,
            "icons": list(model.ICONS),
            "colors": list(model.COLORS),
        }

    def app_icon(self, app_id: str) -> tuple[bytes, str]:
        from mylinux import appicons

        if app_id not in self._icons:
            self._icons[app_id] = appicons.png(app_id, APP_ICON_SIZE)
        data = self._icons[app_id]
        if data is None:
            raise ApiError(404, "app sem ícone")
        return data, "image/png"

    def create_routine(self, template: str) -> dict:
        from mylinux.routines import model, shortcut

        if template not in model.TEMPLATES:
            raise ApiError(404, "esse modelo não existe")
        routines = model.load()
        installed, screens = self._context()
        routine = model.from_template(template, routines, installed, screens)
        model.save([*routines, routine])
        try:
            shortcut.write(routine)
        except OSError:
            pass
        return {"routines": self.routines(), "created": routine.id}

    def start_routine(self, routine_id: str) -> dict:
        from mylinux.routines import launch, model

        problems = launch.start(self._routine(model.load(), routine_id))
        return {"routines": self.routines(), "alerts": problems}

    def stop_routine(self) -> dict:
        from mylinux.routines import launch

        name = launch.stop()
        return {"routines": self.routines(), "name": name}

    def _watched_services(self) -> list:
        from mylinux.status import services

        return self._watched.get(services.load)

    def services(self) -> list[dict]:
        from mylinux.status import services

        return [
            {
                "unit": s.unit,
                "system": s.system,
                "name": s.name,
                "detail": s.detail,
                "state": s.state,
                "time": services.since_text(s.since) if s.state == services.ON else "",
                "url": s.url or "",
                "canControl": not s.system and s.unit != SELF_UNIT and s.exists,
            }
            for s in services.read(self._watched_services())
        ]

    def service_action(self, unit: str, action: str) -> dict:
        from mylinux.status import services

        if action not in SERVICE_ACTIONS:
            raise ApiError(400, "ação desconhecida")
        self._watched.clear()
        watched = self._watched_services()
        if not any(w.unit == unit for w in watched):
            raise ApiError(404, "esse serviço não está na lista do Status do PC")
        if unit == SELF_UNIT:
            raise ApiError(403, "o controle remoto roda no MyLinux: mexa nele pelo PC")
        match = next((w for w in watched if w.unit == unit and not w.system), None)
        if match is None:
            raise ApiError(403, "os serviços do sistema pedem senha no PC")
        [service] = services.read([match])
        ok, error = services.act(service, SERVICE_ACTIONS[action])
        if not ok:
            raise ApiError(503, error or "não deu certo")
        return {"services": self.services()}

    def _server_list(self):
        if self._servers is None:
            from mylinux.remote.servers import Servers

            self._servers = Servers()
        return self._servers

    def servers(self, host: str | None = None) -> dict:
        from mylinux.remote.servers import Unavailable

        try:
            return self._server_list().snapshot(host)
        except Unavailable as exc:
            raise ApiError(404, str(exc)) from exc

    def server_action(self, body: dict) -> dict:
        from mylinux.remote.servers import Refused, Unavailable

        key, action = str(body.get("key", "")), str(body.get("action", ""))
        if not key or not action:
            raise ApiError(400, "falta o servidor ou a ação")
        try:
            return self._server_list().act(key, action, bool(body.get("confirmed")))
        except Unavailable as exc:
            raise ApiError(404, str(exc)) from exc
        except Refused as exc:
            raise ApiError(exc.status, str(exc)) from exc

    def _downloads_reader(self):
        if self._downloads is None:
            from mylinux.downloads.source import Reader

            self._downloads = Reader()
        return self._downloads

    def _downloads_summary(self) -> dict | None:
        from mylinux.downloads import control

        snapshot = self._downloads_reader().read()
        return control.summary(snapshot) if snapshot.configured else None

    def downloads(self) -> dict:
        from mylinux.downloads import control

        return control.view(self._downloads_reader().read())

    def download_action(self, action: str, body: dict) -> dict:
        from mylinux.downloads import control

        try:
            return {"message": control.act(self._downloads_reader(), action, str(body.get("id", "")))}
        except control.DownloadsError as exc:
            raise ApiError(exc.status, exc.message) from exc

    def _claude_sessions(self):
        if self._claude is None:
            from mylinux.claude import sessions

            self._claude = sessions.shared()
        return self._claude

    def _claude_call(self, function):
        from mylinux.claude.sessions import Refused

        try:
            return function(self._claude_sessions())
        except Refused as exc:
            raise ApiError(exc.status, str(exc)) from exc

    def claude_sessions(self) -> dict:
        return self._claude_call(lambda claude: claude.sessions())

    def claude_session(self, session_id: str, since: str = "", generation: str = "", version: str = "",
                       wait: str = "") -> dict:
        seconds = _number(wait) or 0
        return self._claude_call(
            lambda claude: claude.detail(session_id, _number(since), generation or None, seconds, version)
        )

    def claude_reply(self, session_id: str, body: dict) -> dict:
        text = body.get("text")
        if not isinstance(text, str):
            raise ApiError(400, "falta o texto")
        follow = body.get("follow") is True
        return self._claude_call(lambda claude: claude.reply(session_id, text, PHONE, follow=follow))

    def claude_alerts(self, version: str = "", wait: str = "") -> dict:
        from mylinux.claude import alerts

        seconds = min(ALERT_WAIT_MAX_S, _number(wait) or 0)
        data = alerts.shared().wait(_number(version), seconds)
        for item in data["alerts"]:
            item.pop("time", None)
        return data

    def today(self) -> dict:
        from mylinux.today.watch import read_summary

        return read_summary()

    def _today_summary(self) -> dict:
        summary = self.today()
        return {
            "todo": [{k: i.get(k) for k in TODAY_ITEM_KEYS} for i in summary.get("todo", [])[:TODAY_TODO_LIMIT]],
            "unpushed": len(summary.get("unpushed", [])),
            "total": summary.get("total", 0),
        }

    def today_mark(self, item_id: str, body: dict) -> dict:
        from mylinux.today import store, watch

        states = dict(zip(TODAY_STATES, (store.DONE, store.DISMISSED, store.OPEN)))
        state = states.get(str(body.get("state") or "done"))
        if state is None:
            raise ApiError(400, "estado inválido: use done, dismissed ou open")
        if not watch.mark(item_id, state):
            raise ApiError(404, "não achei esse item")
        return self.today()

    def _transfer(self):
        if self._transfer_store is None:
            from mylinux.transfer.store import Store

            self._transfer_store = Store()
        return self._transfer_store

    def _clip(self, mime: str, data: bytes) -> bool:
        if self._clipper is None:
            from mylinux.transfer import shell

            self._clipper = shell.put
        return bool(self._clipper(mime, data))

    def _clip_image(self, data: bytes, mime: str) -> bool:
        png = data if mime == "image/png" else _as_png(data)
        return png is not None and self._clip("image/png", png)

    def _clip_item(self, item) -> bool:
        from mylinux.transfer.shell import TEXT_MIME

        if item.type == "text":
            return self._clip(TEXT_MIME, item.text.encode("utf-8"))
        try:
            data = self._transfer().image_path(item).read_bytes()
        except OSError as exc:
            raise ApiError(404, "a imagem sumiu do PC") from exc
        return self._clip_image(data, item.mime)

    def _transfer_item(self, item_id: str, kind: str | None = None):
        item = self._transfer().get(item_id)
        if item is None or (kind is not None and item.type != kind):
            raise ApiError(404, TRANSFER_GONE)
        return item

    @staticmethod
    def _sent(item, on_pc: bool) -> dict:
        message = "Na área de transferência do PC" if on_pc else CLIPBOARD_MISSING
        return {"id": item.id, "on_pc": on_pc, "message": message}

    def transfer_list(self, version: str = "") -> dict:
        from mylinux.transfer.store import Settings

        store = self._transfer()
        current = store.version()
        if version and version == current:
            return {"version": current, "changed": False}
        return {"version": current, "changed": True, "storing": Settings.load().store_pc_copies,
                "items": [item.summary() for item in store.items()]}

    def transfer_text(self, item_id: str) -> dict:
        item = self._transfer_item(item_id, "text")
        return {"id": item.id, "text": item.text}

    def transfer_image(self, item_id: str, small: bool = False) -> tuple[bytes, str]:
        from mylinux.wallpapers import thumbs

        item = self._transfer_item(item_id, "image")
        path = self._transfer().image_path(item)
        try:
            if small:
                return thumbs.local(path, TRANSFER_THUMBNAIL_SIZE).read_bytes(), "image/jpeg"
            return path.read_bytes(), item.mime
        except OSError as exc:
            raise ApiError(404, "a imagem sumiu do PC") from exc

    def transfer_send_text(self, body: dict) -> dict:
        from mylinux.transfer.shell import TEXT_MIME
        from mylinux.transfer.store import TransferError

        text = body.get("text")
        if not isinstance(text, str):
            raise ApiError(400, "falta o texto")
        try:
            item = self._transfer().add_text(text, PHONE)
        except TransferError as exc:
            raise ApiError(400, str(exc)) from exc
        return self._sent(item, self._clip(TEXT_MIME, text.encode("utf-8")))

    def transfer_send_image(self, data: bytes) -> dict:
        from mylinux.transfer.store import TransferError

        try:
            item = self._transfer().add_image(data, PHONE)
        except TransferError as exc:
            raise ApiError(400, str(exc)) from exc
        return self._sent(item, self._clip_image(data, item.mime))

    def transfer_to_pc(self, item_id: str) -> dict:
        item = self._transfer_item(item_id)
        return self._sent(item, self._clip_item(item))

    def transfer_delete(self, item_id: str) -> dict:
        if not self._transfer().delete(item_id):
            raise ApiError(404, TRANSFER_GONE)
        return {"ok": True}

    def transfer_clear(self) -> dict:
        return {"deleted": self._transfer().clear()}

    def _ask(self):
        if self._requests is None:
            from mylinux.ask.launcher import shared

            self._requests = shared()
        return self._requests

    def _recent_requests(self) -> list[dict]:
        return [p.summary() for p in self._ask().store.items(RECENT_REQUESTS)]

    def requests(self) -> dict:
        return {"items": [p.summary() for p in self._ask().store.items(LISTED_REQUESTS)]}

    @staticmethod
    def _voice() -> dict | None:
        from mylinux.ask import voice

        return voice.summary()

    def voice_switch(self, body: dict) -> dict:
        from mylinux.ask import voice

        on = body.get("on")
        if not isinstance(on, bool):
            raise ApiError(400, "falta on (true ou false)")
        if on and not voice.ready():
            raise ApiError(409, "a voz do PC não está preparada: no PC, abra Pedir ao PC e clique em Preparar")
        voice.set_enabled(on)
        return voice.summary()

    def ask_pc(self, body: dict) -> dict:
        from mylinux.ask.store import RequestError

        text = body.get("text")
        if not isinstance(text, str):
            raise ApiError(400, "falta o texto")
        try:
            return self._ask().ask(text, PHONE, voice=body.get("voice") is True).summary()
        except RequestError as exc:
            raise ApiError(400, str(exc)) from exc

    def _home(self):
        if self._smarthome is None:
            from mylinux.smarthome import shared

            self._smarthome = shared()
        return self._smarthome

    def smarthome(self, fresh: bool = False) -> dict:
        return self._home().list(fresh=fresh)

    def smarthome_action(self, body: dict) -> dict:
        from mylinux.smarthome.providers.base import ACTIONS, SmartHomeError

        device_id, action = body.get("id"), body.get("action")
        if not isinstance(device_id, str) or not device_id:
            raise ApiError(400, "falta o id do aparelho")
        if action not in ACTIONS:
            raise ApiError(400, f"a ação vai entre {', '.join(ACTIONS)}")
        try:
            return self._home().control(device_id, action, body.get("value"))
        except SmartHomeError as exc:
            raise ApiError(exc.status, str(exc)) from exc

    def smarthome_kinds(self) -> dict:
        from mylinux.remote.smarthome_wire import kind_out
        from mylinux.smarthome.registry import ALEXA

        home = self._home()
        has_alexa = any(provider.kind == ALEXA for provider in home.providers())
        kinds = [kind for kind in home.provider_kinds() if not (kind.kind == ALEXA and has_alexa)]
        return {"kinds": [kind_out(kind, ALEXA) for kind in kinds]}

    def smarthome_providers(self) -> dict:
        from mylinux.remote.smarthome_wire import provider_out
        from mylinux.smarthome.registry import ALEXA

        return {"providers": [provider_out(provider, ALEXA) for provider in self._home().providers()]}

    def add_smarthome_provider(self, body: dict) -> dict:
        from mylinux.remote.smarthome_wire import ConnectionInputError, connection_in, provider_out
        from mylinux.smarthome.providers.base import SmartHomeError
        from mylinux.smarthome.registry import ALEXA

        try:
            kind, values = connection_in(body, ALEXA)
            provider = self._home().add_provider(kind, values)
        except ConnectionInputError as exc:
            raise ApiError(400, str(exc)) from exc
        except SmartHomeError as exc:
            raise ApiError(exc.status, exc.message) from exc
        log.info("controle remoto: o celular conectou %s (%s)", provider.name, kind)
        return {"added": provider_out(provider, ALEXA), **self.smarthome_providers()}

    def remove_smarthome_provider(self, body: dict) -> dict:
        provider_id = body.get("id")
        if not isinstance(provider_id, str) or not provider_id:
            raise ApiError(400, "falta a conexão")
        home = self._home()
        if all(provider.id != provider_id for provider in home.providers()):
            raise ApiError(404, CONNECTION_GONE)
        home.remove_provider(provider_id)
        return self.smarthome_providers()

    def _power_session(self):
        if self._power is None:
            from mylinux import power

            self._power = power.Session()
        return self._power

    def power_actions(self) -> list[str]:
        from mylinux import power

        def available() -> list[str]:
            try:
                return self._power_session().available()
            except power.PowerError:
                return []

        return self._power_cache.get(available)

    def power(self, action: str, body: dict) -> dict:
        from mylinux import power

        if action not in power.ACTIONS:
            raise ApiError(404, "ação desconhecida")
        if body.get("confirmed") is not True:
            raise ApiError(400, "confirme no celular antes")
        session = self._power_session()
        try:
            allowed = session.available()
        except power.PowerError as exc:
            raise ApiError(503, "não achei a sessão do GNOME no PC") from exc
        self._power_cache.set(allowed)
        if action not in allowed:
            raise ApiError(409, f"o GNOME não deixa {POWER_VERBS.get(action, action)} o PC agora")
        log.info("controle remoto: o celular pediu para %s o PC", POWER_VERBS.get(action, action))
        if action == "suspend":
            self._later(SUSPEND_DELAY_S, lambda: self._suspend(session))
        else:
            try:
                session.run(action)
            except power.PowerError as exc:
                raise ApiError(409, f"o GNOME recusou: {exc}") from exc
        return {"action": action, "message": POWER_DONE[action].format(pc=socket.gethostname())}

    @staticmethod
    def _suspend(session) -> None:
        from mylinux import power

        try:
            session.run("suspend")
        except power.PowerError as exc:
            log.warning("controle remoto: não deu para suspender: %s", exc)

    def lock(self) -> dict:
        from gi.repository import Gio

        Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "Lock",
            None, None, Gio.DBusCallFlags.NONE, 5000, None,
        )
        return {"locked": True}
