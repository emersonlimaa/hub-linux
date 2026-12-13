from __future__ import annotations

import json
import logging
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from gi.repository import Gio, GLib

from mylinux.remote import pending, tls
from mylinux.remote.api import Api, ApiError
from mylinux.remote.config import Device, RemoteConfig, token_hash
from mylinux.remote.pairing import ITERATIONS, Pairing, PairingError

log = logging.getLogger("mylinux")

MAX_JSON = 64 * 1024
MAX_UPLOAD = 40 * 1024 * 1024
MAX_TEXT_JSON = 2 * 1024 * 1024
NOTIFICATION_TIMEOUT_MS = 180_000
CLAUDE_ID = r"(?P<id>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
TODAY_ID = r"(?P<id>[0-9a-f]{6,32})"
TRANSFER_ID = r"(?P<id>[0-9a-f]{12})"
NAME_ID = r"(?P<id>[\w-]+)"


def notify(title: str, body: str) -> None:
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
            "Notify",
            GLib.Variant("(susssasa{sv}i)", ("MyLinux", 0, "mylinux", title, body, [],
                                              {"urgency": GLib.Variant("y", 2)}, NOTIFICATION_TIMEOUT_MS)),
            None, Gio.DBusCallFlags.NONE, 3000, None,
        )
    except GLib.Error as exc:
        log.warning("controle remoto: sem notificação (%s)", exc.message)


class RemoteServer:
    def __init__(self, port: int, api: Api) -> None:
        self.api = api
        self.fingerprint = tls.fingerprint()
        self.pairing = Pairing(self.fingerprint)
        self._lock = threading.Lock()

        handler = type("Handler", (_Handler,), {"remote": self})
        self.httpd = _Server(("0.0.0.0", port), handler)
        self.httpd.daemon_threads = True
        self.httpd.socket = tls.server_context().wrap_socket(
            self.httpd.socket, server_side=True, do_handshake_on_connect=False
        )
        self.port = self.httpd.server_address[1]
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self.httpd.serve_forever, name="remote-control", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        pending.clear()

    def start_pairing(self, device: str) -> dict:
        request = self.pairing.start(device)
        spaced = f"{request.code[:3]} {request.code[3:]}"
        notify(f"Parear {request.device} com o MyLinux", f"Código: {spaced} (vale 3 minutos)")
        pending.save(request.device, spaced, request.until)
        return {"request": request.id, "iterations": ITERATIONS, "fp": self.fingerprint}

    def confirm_pairing(self, request_id: str, proof: str) -> dict:
        request = self.pairing.confirm(request_id, proof)
        token = secrets.token_urlsafe(32)
        device = Device(
            id=secrets.token_hex(6),
            name=request.device,
            token_hash=token_hash(token),
            paired_at=time.time(),
            last_seen=time.time(),
        )
        with self._lock:
            config = RemoteConfig.load()
            config.devices.append(device)
            config.save()
        pending.clear()
        notify("Aparelho pareado", f"{request.device} agora controla este PC")
        return {"token": token, "id": device.id, "name": self.api.hello(self.fingerprint)["name"]}

    def authorize(self, header: str) -> Device | None:
        if not header.startswith("Bearer "):
            return None
        token = header.removeprefix("Bearer ").strip()
        with self._lock:
            config = RemoteConfig.load()
            device = config.device_for(token)
            if device is not None:
                config.touch(device)
        return device


@dataclass
class Call:
    remote: RemoteServer
    params: dict[str, str]
    body: dict | bytes
    queries: dict[str, list[str]]
    host: str | None

    @property
    def api(self) -> Api:
        return self.remote.api

    def query(self, name: str) -> str:
        return self.queries.get(name, [""])[0]

    def text(self, name: str) -> str:
        return str(self.body.get(name, ""))


@dataclass(frozen=True)
class Route:
    method: str
    pattern: re.Pattern
    handler: Callable[[Call], object]
    auth: bool = True
    upload: bool = False
    limit: int = MAX_JSON


ROUTES: list[Route] = []


def route(method: str, pattern: str, handler: Callable[[Call], object], *, auth: bool = True,
          upload: bool = False, limit: int = MAX_JSON) -> None:
    ROUTES.append(Route(method, re.compile(f"^{pattern}$"), handler, auth, upload, limit))


route("GET", "/hello", lambda c: c.api.hello(c.remote.fingerprint), auth=False)
route("POST", "/pair/request", lambda c: c.remote.start_pairing(c.text("device")), auth=False)
route("POST", "/pair/confirm", lambda c: c.remote.confirm_pairing(c.text("request"), c.text("proof")), auth=False)

route("GET", "/state", lambda c: c.api.state())
route("GET", "/colors", lambda c: c.api.colors())
route("POST", "/colors", lambda c: c.api.set_colors(c.body))
route("POST", "/colors/reset", lambda c: c.api.reset_colors())
route("POST", "/mode", lambda c: c.api.set_dark(bool(c.body.get("dark"))))
route("GET", "/themes", lambda c: c.api.looks())
route("GET", f"/themes/{NAME_ID}/preview", lambda c: c.api.look_preview(c.params["id"]))
route("POST", f"/themes/{NAME_ID}/apply", lambda c: c.api.apply_look(c.params["id"]))

route("GET", "/wallpapers", lambda c: c.api.wallpapers())
route("GET", "/wallpapers/thumbnail", lambda c: c.api.wallpaper_thumb(c.query("name")))
route("POST", "/wallpapers/use", lambda c: c.api.use_wallpaper(c.text("name")))
route("POST", "/wallpapers/next", lambda c: c.api.next_wallpaper())
route("POST", "/wallpapers/auto-rotate", lambda c: c.api.set_rotation(c.body))
route("POST", "/wallpapers/upload", lambda c: c.api.upload_wallpaper(c.query("name"), c.body), upload=True,
      limit=MAX_UPLOAD)

route("GET", "/tasks", lambda c: c.api.tasks())
route("POST", "/tasks", lambda c: c.api.add_task(c.text("text")))
route("POST", f"/tasks/{NAME_ID}/toggle", lambda c: c.api.toggle_task(c.params["id"]))
route("DELETE", f"/tasks/{NAME_ID}", lambda c: c.api.remove_task(c.params["id"]))

route("POST", r"/music/(?P<action>\w+)", lambda c: c.api.music(c.params["action"]))
route("GET", "/music/cover", lambda c: c.api.cover())
route("POST", "/volume", lambda c: c.api.volume(c.body))
route("POST", "/lock", lambda c: c.api.lock())
route("POST", r"/pc/(?P<action>\w+)", lambda c: c.api.power(c.params["action"], c.body))

route("POST", "/routines/stop", lambda c: c.api.stop_routine())
route("GET", "/routines/options", lambda c: c.api.routine_options())
route("POST", "/routines", lambda c: c.api.save_routine(c.body))
route("GET", f"/routines/{NAME_ID}/edit", lambda c: c.api.routine_detail(c.params["id"]))
route("DELETE", f"/routines/{NAME_ID}", lambda c: c.api.delete_routine(c.params["id"]))
route("POST", f"/routines/templates/{NAME_ID}/create", lambda c: c.api.create_routine(c.params["id"]))
route("POST", f"/routines/{NAME_ID}/start", lambda c: c.api.start_routine(c.params["id"]))
route("GET", "/apps/icon", lambda c: c.api.app_icon(c.query("id")))
route("POST", r"/services/(?P<unit>[\w@.:%-]+)/(?P<action>\w+)",
      lambda c: c.api.service_action(unquote(c.params["unit"]), c.params["action"]))

route("GET", "/servers", lambda c: c.api.servers(c.host))
route("POST", "/servers/action", lambda c: c.api.server_action(c.body))
route("GET", "/downloads", lambda c: c.api.downloads())
route("POST", r"/downloads/(?P<action>[\w-]+)", lambda c: c.api.download_action(c.params["action"], c.body))

route("GET", "/today", lambda c: c.api.today())
route("POST", f"/today/{TODAY_ID}", lambda c: c.api.today_mark(c.params["id"], c.body))

route("GET", "/claude", lambda c: c.api.claude_sessions())
route("GET", "/claude/alerts", lambda c: c.api.claude_alerts(c.query("version"), c.query("wait")))
route("GET", f"/claude/{CLAUDE_ID}", lambda c: c.api.claude_session(
    c.params["id"], c.query("since"), c.query("generation"), c.query("version"), c.query("wait")))
route("POST", f"/claude/{CLAUDE_ID}/reply", lambda c: c.api.claude_reply(c.params["id"], c.body))

route("GET", "/requests", lambda c: c.api.requests())
route("POST", "/requests", lambda c: c.api.ask_pc(c.body))
route("POST", "/requests/voice", lambda c: c.api.voice_switch(c.body))

route("GET", "/smarthome", lambda c: c.api.smarthome(c.query("fresh") == "1"))
route("POST", "/smarthome/action", lambda c: c.api.smarthome_action(c.body))
route("GET", "/smarthome/kinds", lambda c: c.api.smarthome_kinds())
route("GET", "/smarthome/providers", lambda c: c.api.smarthome_providers())
route("POST", "/smarthome/providers/add", lambda c: c.api.add_smarthome_provider(c.body))
route("POST", "/smarthome/providers/remove", lambda c: c.api.remove_smarthome_provider(c.body))

route("GET", "/transfer", lambda c: c.api.transfer_list(c.query("version")))
route("DELETE", "/transfer", lambda c: c.api.transfer_clear())
route("POST", "/transfer/text", lambda c: c.api.transfer_send_text(c.body), limit=MAX_TEXT_JSON)
route("POST", "/transfer/image", lambda c: c.api.transfer_send_image(c.body), upload=True, limit=MAX_UPLOAD)
route("GET", f"/transfer/{TRANSFER_ID}/text", lambda c: c.api.transfer_text(c.params["id"]))
route("GET", f"/transfer/{TRANSFER_ID}/image", lambda c: c.api.transfer_image(c.params["id"]))
route("GET", f"/transfer/{TRANSFER_ID}/thumbnail", lambda c: c.api.transfer_image(c.params["id"], small=True))
route("POST", f"/transfer/{TRANSFER_ID}/pc", lambda c: c.api.transfer_to_pc(c.params["id"]))
route("DELETE", f"/transfer/{TRANSFER_ID}", lambda c: c.api.transfer_delete(c.params["id"]))


def host_without_port(value: str) -> str | None:
    value = (value or "").strip()
    if value.startswith("["):
        return value[: value.find("]") + 1] or None
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value or None


class _Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address) -> None:
        log.debug("controle remoto: conexão de %s caiu", client_address[0], exc_info=True)


class _Handler(BaseHTTPRequestHandler):
    remote: RemoteServer
    protocol_version = "HTTP/1.1"
    server_version = "MyLinux"
    timeout = 30

    def setup(self) -> None:
        self.request.settimeout(self.timeout)
        self.request.do_handshake()
        super().setup()

    def log_message(self, format, *args) -> None:  # noqa: A002
        log.debug("remoto: %s %s", self.address_string(), format % args)

    def host(self) -> str | None:
        return host_without_port(self.headers.get("Host"))

    def _send(self, status: int, payload, content_type: str = "application/json; charset=utf-8") -> None:
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self, target: Route) -> dict | bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length > target.limit:
            raise ApiError(413, "grande demais")
        raw = self.rfile.read(length) if length else b""
        if target.upload:
            return raw
        if not raw:
            return {}
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ApiError(400, "JSON inválido") from exc
        if not isinstance(body, dict):
            raise ApiError(400, "esperava um objeto JSON")
        return body

    def _find(self, method: str, path: str) -> tuple[Route, re.Match] | None:
        for target in ROUTES:
            match = target.pattern.match(path)
            if match and target.method == method:
                return target, match
        return None

    def _run(self, target: Route, match: re.Match, url) -> object:
        if target.auth and self.remote.authorize(self.headers.get("Authorization", "")) is None:
            raise ApiError(401, "aparelho não pareado")
        call = Call(self.remote, match.groupdict(), self._body(target), parse_qs(url.query), self.host())
        return target.handler(call)

    def _handle(self, method: str) -> None:
        url = urlparse(self.path)
        found = self._find(method, url.path)
        if found is None:
            self._send(404, {"error": "não existe"})
            return
        try:
            result = self._run(*found, url)
        except ApiError as exc:
            self.close_connection = True
            self._send(exc.status, {"error": str(exc)})
        except PairingError as exc:
            self._send(403, {"error": str(exc), "remaining": exc.remaining})
        except Exception:
            log.exception("controle remoto: erro em %s %s", method, url.path)
            self.close_connection = True
            self._send(500, {"error": "erro no PC"})
        else:
            if isinstance(result, tuple):
                self._send(200, *result)
            else:
                self._send(200, result)

    def do_GET(self) -> None:  # noqa: N802
        self._handle("GET")

    def do_POST(self) -> None:  # noqa: N802
        self._handle("POST")

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle("DELETE")
