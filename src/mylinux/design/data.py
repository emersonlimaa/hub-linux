from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass, field

log = logging.getLogger("mylinux")

LIGHT_TYPES = {"LIGHT"}
SWITCHABLE_TYPES = {"LIGHT", "SMARTPLUG", "SWITCH", "FAN", "TV"}
AC_TYPES = {"AIR_CONDITIONER", "THERMOSTAT"}
DEVICE_ICONS = {"LIGHT": "light", "TV": "tv", "FAN": "fan"}
DEFAULT_DEVICE_ICON = "plug"
AC_MODE = "AC.ACMode"
FAN_MODE = "AC.FanMode"
MODE_ORDER = {AC_MODE: 0, FAN_MODE: 1}
AC_RANGE = (16, 30)
CARD_WHITES = ("warm_white", "white", "cool_white")
VOLUME_SINK = "@DEFAULT_AUDIO_SINK@"


def device_icon(device_type: str) -> str:
    return DEVICE_ICONS.get(device_type, DEFAULT_DEVICE_ICON)


@dataclass
class Light:
    id: str
    name: str
    type: str
    on: bool | None
    reachable: bool = True
    brightness: int | None = None
    color: str | None = None
    color_name: str = ""
    has_brightness: bool = False
    has_color: bool = False
    has_white: bool = False

    @property
    def is_bulb(self) -> bool:
        return self.type in LIGHT_TYPES

    @property
    def text(self) -> str:
        if not self.reachable:
            return "Não respondeu"
        if self.on is None:
            return "Sem estado"
        if not self.on:
            return "Apagada" if self.is_bulb else "Desligado"
        parts = [f"{self.brightness}%" if self.has_brightness and self.brightness is not None else "",
                 self.color_name.lower()]
        text = " · ".join(p for p in parts if p)
        return text or ("Acesa" if self.is_bulb else "Ligado")


@dataclass
class AcMode:
    instance: str
    name: str
    current: str | None
    options: list[tuple[str, str]]

    @property
    def current_name(self) -> str:
        return next((n for v, n in self.options if v == self.current), "")


@dataclass
class AirConditioner:
    id: str
    name: str
    on: bool | None
    target: float | None = None
    ambient: float | None = None
    minimum: int = AC_RANGE[0]
    maximum: int = AC_RANGE[1]
    mode: str = ""
    reachable: bool = True
    modes: list[AcMode] = field(default_factory=list)

    def mode_for(self, instance: str) -> AcMode | None:
        return next((m for m in self.modes if m.instance == instance), None)


@dataclass
class Smarthome:
    has_account: bool = False
    has_connections: bool = False
    error: str | None = None
    lights: list[Light] = field(default_factory=list)
    ac: AirConditioner | None = None


@dataclass(frozen=True)
class ColorOption:
    action: str
    value: object
    label: str
    swatch: str


def _white_color(kelvin: int | None) -> tuple[str | None, str]:
    from mylinux.smarthome import colors

    if not kelvin:
        return None, ""
    name = colors.white_for(kelvin)
    white = next(w for w in colors.WHITES if w[0] == name)
    return white[3], f"Branco {white[1].lower()}"


def light_from(item: dict) -> Light:
    capabilities = item.get("capabilities") or {}
    if item.get("color"):
        color, color_name = item.get("color"), item.get("colorLabel") or ""
    else:
        color, color_name = _white_color(item.get("kelvin"))
    return Light(
        id=item["id"], name=item.get("name") or "?", type=item.get("type") or "", on=item.get("on"),
        reachable=item.get("reachable", True), brightness=item.get("brightness"), color=color, color_name=color_name,
        has_brightness=bool(capabilities.get("brightness")), has_color=bool(capabilities.get("color")),
        has_white=bool(capabilities.get("white")),
    )


def _ac_mode(raw: dict) -> AcMode:
    options = [(o.get("id"), o.get("name") or o.get("id")) for o in raw.get("options") or [] if o.get("id")]
    return AcMode(instance=raw.get("id") or "", name=raw.get("name") or "", current=raw.get("current"), options=options)


def _mode_name(raw_modes: list[dict]) -> str:
    name = ""
    for raw in raw_modes:
        if raw.get("id") == AC_MODE or not name:
            current = next((o["name"] for o in raw.get("options", []) if o.get("id") == raw.get("current")), "")
            name = current or name
    return name


def ac_from(item: dict) -> AirConditioner:
    temperature = item.get("temperature") or {}
    raw_modes = item.get("modes") or []
    modes = sorted((_ac_mode(m) for m in raw_modes if m.get("options")), key=lambda m: MODE_ORDER.get(m.instance, 2))
    return AirConditioner(
        id=item["id"], name=item.get("name") or "Ar", on=item.get("on"), target=temperature.get("target"),
        ambient=temperature.get("ambient"), minimum=int(temperature.get("min") or AC_RANGE[0]),
        maximum=int(temperature.get("max") or AC_RANGE[1]), mode=_mode_name(raw_modes),
        reachable=item.get("reachable", True), modes=modes,
    )


def smarthome_from(listing: dict) -> Smarthome:
    account = listing.get("account") or {}
    error = listing.get("error")
    if account.get("needsSignIn"):
        error = "A Alexa pediu para entrar de novo: abra Casa e clique em Entrar de novo."
    home = Smarthome(has_account=bool(account.get("linked")), error=error)
    for item in listing.get("devices") or []:
        device_type = item.get("type")
        if device_type in AC_TYPES and home.ac is None:
            home.ac = ac_from(item)
        elif device_type in SWITCHABLE_TYPES:
            home.lights.append(light_from(item))
    home.lights.sort(key=lambda light: not light.is_bulb)
    return home


def _registry():
    from mylinux.smarthome.registry import shared

    return shared()


def read_smarthome(fresh: bool = False) -> Smarthome:
    try:
        registry = _registry()
        if not registry.is_linked():
            return Smarthome(has_account=False, has_connections=bool(registry.providers()))
        home = smarthome_from(registry.list(fresh=fresh))
        home.has_account = home.has_connections = True
        return home
    except Exception as exc:  # noqa: BLE001
        log.debug("home: smarthome: %s", exc)
        return Smarthome(has_account=True, has_connections=True, error=str(exc))


def send_to_smarthome(device_id: str, action: str, value=None) -> str | None:
    try:
        _registry().control(device_id, action, value)
    except Exception as exc:  # noqa: BLE001
        return str(exc)
    return None


def color_options(light: Light) -> tuple[list[ColorOption], list[ColorOption]]:
    from mylinux.smarthome import colors

    quick = [ColorOption("color", colors.ALEXA.get(name, swatch), text, swatch) for name, text, swatch in colors.QUICK]
    whites = [ColorOption("white", kelvin, f"Branco {text.lower()}", swatch)
              for name, text, kelvin, swatch in colors.WHITES if name in CARD_WHITES]
    return (quick if light.has_color else []), (whites if light.has_white else [])


@dataclass
class Server:
    key: str
    name: str
    state: str
    text: str = ""
    type: str = ""
    detail: str = ""
    can_control: bool = False

    @property
    def is_stopped(self) -> bool:
        return self.state == "failed"


@dataclass
class Servers:
    items: list[Server] = field(default_factory=list)
    error: str | None = None
    groups: list[tuple[str, str]] = field(default_factory=list)

    @property
    def running_count(self) -> int:
        return sum(1 for s in self.items if s.state == "on")

    @property
    def stopped(self) -> list[Server]:
        return [s for s in self.items if s.is_stopped]


def _server_from(raw: dict, group_type: str) -> Server:
    return Server(key=raw.get("key", ""), name=raw.get("name") or "?", state=raw.get("state") or "off",
                  text=raw.get("text") or "", type=raw.get("type") or group_type, detail=raw.get("detail") or "",
                  can_control=bool(raw.get("canControl")))


def servers_from(snapshot: dict) -> Servers:
    items, groups = [], []
    for group in snapshot.get("groups") or []:
        group_type = group.get("type") or ""
        if group_type:
            groups.append((group_type, group.get("title") or group_type.capitalize()))
        items += [_server_from(raw, group_type) for raw in group.get("items") or []]
    return Servers(items=items, groups=groups)


_servers = None


def _server_registry():
    global _servers
    if _servers is None:
        from mylinux.remote.servers import Servers as ServerRegistry

        _servers = ServerRegistry()
    return _servers


def read_servers() -> Servers:
    try:
        return servers_from(_server_registry().snapshot())
    except Exception as exc:  # noqa: BLE001
        return Servers(error=str(exc))


@dataclass
class Scene:
    id: str
    name: str
    summary: str = ""
    active: bool = False
    since: int = 0


def read_scenes() -> list[Scene]:
    try:
        from mylinux.routines import launch, model

        active = launch.read_active() or {}
        return [Scene(id=r.id, name=r.name, summary=model.summary(r), active=active.get("routine") == r.id,
                      since=int(active.get("started", 0) or 0))
                for r in model.load()]
    except Exception as exc:  # noqa: BLE001
        log.debug("home: routines: %s", exc)
        return []


TASK = "task"


def read_today() -> tuple[list[dict], int]:
    try:
        from mylinux.today import watch

        summary = json.loads(watch.cache().read_text(encoding="utf-8"))
    except (OSError, ValueError, ImportError):
        return [], 0
    tasks = [i for i in summary.get("todo", []) if isinstance(i, dict)]
    for_today = [i for i in tasks if i.get("today")] or tasks
    items = [{"text": i.get("text") or "", "project": i.get("project") or "", "type": i.get("type") or TASK}
             for i in for_today]
    return items, len(items)


def read_today_problem() -> str:
    try:
        from mylinux.today import availability

        return availability.current_problem()
    except ImportError:
        return ""


@dataclass
class Downloading:
    name: str
    fraction: float | None
    speed: float
    others: int = 0


def read_downloading(reader) -> Downloading | None:
    try:
        running = reader.read().running
    except Exception:  # noqa: BLE001
        return None
    if not running:
        return None
    first = max(running, key=lambda d: d.speed or 0)
    return Downloading(name=first.title or "Download", fraction=first.fraction,
                       speed=sum(d.speed or 0 for d in running), others=len(running) - 1)


@dataclass
class Music:
    title: str
    artist: str
    player: str
    playing: bool
    cover: str | None = None
    can_previous: bool = True
    can_next: bool = True


def read_music() -> Music | None:
    try:
        from mylinux.remote import media

        now = media.now_playing()
        if not now:
            return None
        cover = media.art_file(now["art"]) if now.get("art") else None
        return Music(title=now.get("title") or "Sem título", artist=now.get("artist") or "",
                     player=(now.get("player") or "").capitalize(), playing=bool(now.get("playing")),
                     cover=str(cover) if cover else None, can_previous=now.get("can_previous", True),
                     can_next=now.get("can_next", True))
    except Exception:  # noqa: BLE001
        return None


def read_volume() -> tuple[float, bool] | None:
    try:
        out = subprocess.run(["wpctl", "get-volume", VOLUME_SINK], capture_output=True, text=True, timeout=3).stdout
        return float(out.split()[1]), "[MUTED]" in out
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None


def set_volume(level: float | None = None, muted: bool | None = None) -> None:
    try:
        if level is not None:
            subprocess.run(["wpctl", "set-volume", "-l", "1.0", VOLUME_SINK, f"{max(0.0, min(1.0, level)):.2f}"],
                           timeout=3, check=False)
        if muted is not None:
            subprocess.run(["wpctl", "set-mute", VOLUME_SINK, "1" if muted else "0"], timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        pass
