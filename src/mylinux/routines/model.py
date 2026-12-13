from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field, fields
from typing import Callable, NamedTuple, TypeVar

from mylinux.paths import CONFIG_DIR
from mylinux.smarthome import colors
from mylinux.smarthome.providers.base import (
    AIR_CONDITIONER,
    BRIGHTNESS,
    COLOR,
    LIGHT,
    MODE,
    TEMPERATURE,
    THERMOSTAT,
    TURN_OFF,
    TURN_ON,
    WHITE,
)

FILE = CONFIG_DIR / "routines.json"
VERSION = 1

KINDS = ("app", "sites", "command")
AIR_TYPES = (AIR_CONDITIONER, THERMOSTAT)
DEFAULT_AIR_RANGE = (16, 30)

PLACES: dict[str, tuple[str, list[float] | None]] = {
    "": ("Onde ela abrir", None),
    "full": ("Tela inteira", [0, 0, 1, 1]),
    "left": ("Metade esquerda", [0, 0, 0.5, 1]),
    "right": ("Metade direita", [0.5, 0, 0.5, 1]),
    "top": ("Metade de cima", [0, 0, 1, 0.5]),
    "bottom": ("Metade de baixo", [0, 0.5, 1, 0.5]),
    "third-left": ("Terço esquerdo", [0, 0, 1 / 3, 1]),
    "third-middle": ("Terço do meio", [1 / 3, 0, 1 / 3, 1]),
    "third-right": ("Terço direito", [2 / 3, 0, 1 / 3, 1]),
    "two-thirds-left": ("Dois terços à esquerda", [0, 0, 2 / 3, 1]),
    "two-thirds-right": ("Dois terços à direita", [1 / 3, 0, 2 / 3, 1]),
    "top-left": ("Quarto de cima à esquerda", [0, 0, 0.5, 0.5]),
    "top-right": ("Quarto de cima à direita", [0.5, 0, 0.5, 0.5]),
    "bottom-left": ("Quarto de baixo à esquerda", [0, 0.5, 0.5, 0.5]),
    "bottom-right": ("Quarto de baixo à direita", [0.5, 0.5, 0.5, 0.5]),
}

POWER = {
    "": "Não mudar",
    "performance": "Desempenho",
    "balanced": "Equilibrado",
    "power-saver": "Economia de energia",
}

ICONS = (
    "input-gaming-symbolic",
    "applications-games-symbolic",
    "x-office-document-symbolic",
    "mail-unread-symbolic",
    "accessories-dictionary-symbolic",
    "applications-science-symbolic",
    "utilities-terminal-symbolic",
    "camera-video-symbolic",
    "video-x-generic-symbolic",
    "audio-headphones-symbolic",
    "applications-graphics-symbolic",
    "user-home-symbolic",
    "weather-clear-night-symbolic",
    "starred-symbolic",
)

COLORS = ("#c01c28", "#e66100", "#f5c211", "#2ec27e", "#1c71d8", "#9141ac", "#c061cb", "#5e5c64")

MODE_LABELS = {"ACMode.cool": "Frio", "ACMode.auto": "Automático", "ACMode.dry": "Seco", "FanMode.auto": "Auto",
               "FanMode.low": "Ventilação baixa", "FanMode.medium": "Ventilação média", "FanMode.high": "Ventilação alta"}

Parsed = TypeVar("Parsed")
Number = TypeVar("Number", int, float)


def parse_each(raw_list: object, parse: Callable[[dict], Parsed]) -> list[Parsed]:
    parsed = []
    for raw in raw_list if isinstance(raw_list, list) else []:
        try:
            parsed.append(parse(raw))
        except (TypeError, ValueError):
            continue
    return parsed


def _optional_number(value: object, convert: Callable[[object], Number]) -> Number | None:
    if value is None:
        return None
    try:
        return convert(value)
    except (TypeError, ValueError):
        return None


@dataclass
class Item:
    kind: str
    app: str = ""
    open: str = ""
    then: str = ""
    urls: list[str] = field(default_factory=list)
    browser: str = ""
    profile: str = ""
    as_app: bool = False
    command: str = ""
    monitor: str = ""
    place: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> Item:
        if not isinstance(data, dict) or data.get("kind") not in KINDS:
            raise ValueError(f"item inválido: {data!r}")
        known = {f.name for f in fields(cls)}
        item = cls(**{key: value for key, value in data.items() if key in known})
        item.urls = [str(url) for url in item.urls] if isinstance(item.urls, list) else []
        item.as_app = bool(item.as_app)
        if item.place not in PLACES:
            item.place = ""
        return item

    def has_place(self) -> bool:
        return PLACES[self.place][1] is not None


def tone_label(color: str, white: str) -> str:
    if color:
        return colors.label(color)
    return colors.white_label(white) if white else ""


def degrees_text(temperature: float) -> str:
    degrees = f"{temperature:.0f}" if float(temperature).is_integer() else f"{temperature:.1f}"
    return f"{degrees.replace('.', ',')} °C"


@dataclass
class SmarthomeAction:
    id: str
    name: str
    type: str = ""
    turn_on: bool = True
    brightness: int | None = None
    color: str = ""
    white: str = ""
    temperature: float | None = None
    modes: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> SmarthomeAction:
        if not isinstance(data, dict) or not data.get("id") or not isinstance(data.get("name"), str):
            raise ValueError(f"aparelho inválido: {data!r}")
        action = cls(id=str(data["id"]), name=data["name"], type=str(data.get("type") or ""),
                     turn_on=data.get("turn_on", True) is not False)
        brightness = _optional_number(data.get("brightness"), int)
        action.brightness = brightness if brightness is not None and 1 <= brightness <= 100 else None
        action.color = colors.parse(data.get("color") or "") or ""
        white = data.get("white")
        action.white = white if not action.color and white in {w[0] for w in colors.WHITES} else ""
        action.temperature = _optional_number(data.get("temperature"), float)
        modes = data.get("modes")
        action.modes = {str(k): str(v) for k, v in modes.items() if v} if isinstance(modes, dict) else {}
        return action

    def is_light(self) -> bool:
        return self.type == LIGHT

    def steps(self) -> list[tuple[str, object]]:
        if not self.turn_on:
            return [(TURN_OFF, None)]
        steps: list[tuple[str, object]] = [(TURN_ON, None)]
        if self.color:
            steps.append((COLOR, self.color))
        elif self.white:
            steps.append((WHITE, self.white))
        if self.brightness is not None:
            steps.append((BRIGHTNESS, self.brightness))
        steps.extend((MODE, value) for value in self.modes.values())
        if self.temperature is not None:
            steps.append((TEMPERATURE, self.temperature))
        return steps

    def summary(self, mode_names: dict[str, str] | None = None) -> str:
        if not self.turn_on:
            return "Apagada" if self.is_light() else "Desligado"
        parts = ["Acesa" if self.is_light() else "Ligado"]
        tone = tone_label(self.color, self.white)
        if tone:
            parts.append(tone)
        if self.brightness is not None:
            parts.append(f"{self.brightness}%")
        if self.temperature is not None:
            parts.append(degrees_text(self.temperature))
        names = mode_names or {}
        parts.extend(names.get(value) or MODE_LABELS.get(value) or value for value in self.modes.values())
        return " · ".join(parts)


@dataclass
class Routine:
    id: str
    name: str
    icon: str = "starred-symbolic"
    color: str = "#1c71d8"
    items: list[Item] = field(default_factory=list)
    dnd: bool = False
    power: str = ""
    shortcut: bool = True
    smarthome: list[SmarthomeAction] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> Routine:
        if not isinstance(data, dict) or not data.get("id") or not data.get("name"):
            raise ValueError(f"rotina inválida: {data!r}")
        known = {f.name for f in fields(cls)} - {"items", "smarthome"}
        routine = cls(**{key: value for key, value in data.items() if key in known})
        routine.items = parse_each(data.get("items"), Item.from_dict)
        routine.smarthome = parse_each(data.get("smarthome"), SmarthomeAction.from_dict)
        if routine.power not in POWER:
            routine.power = ""
        routine.dnd = bool(routine.dnd)
        routine.shortcut = bool(routine.shortcut)
        return routine

    def to_dict(self) -> dict:
        return asdict(self)


def load() -> list[Routine]:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return parse_each(data.get("routines") if isinstance(data, dict) else None, Routine.from_dict)


def save(routines: list[Routine]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {"version": VERSION, "routines": [r.to_dict() for r in routines]}
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(FILE)


def find(routines: list[Routine], routine_id: str) -> Routine | None:
    wanted = slugify(routine_id)
    return next((r for r in routines if r.id == routine_id or r.id == wanted), None)


def slugify(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "routine"


def new_id(name: str, routines: list[Routine]) -> str:
    taken = {r.id for r in routines}
    base = slugify(name)
    candidate, n = base, 2
    while candidate in taken:
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def normalize_url(url: str) -> str:
    url = url.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.IGNORECASE):
        url = f"https://{url}"
    if not re.match(r"^https?://[^\s/]+\.[^\s/]+", url, re.IGNORECASE) and not re.match(
        r"^https?://(localhost|\d+\.\d+\.\d+\.\d+)(:\d+)?", url, re.IGNORECASE
    ):
        raise ValueError(f"endereço inválido: {url}")
    return url


def parse_urls(text: str) -> list[str]:
    return [normalize_url(part) for part in re.split(r"[\s,]+", text) if part.strip()]


def _counted(count: int, one: str, many: str) -> str:
    return f"1 {one}" if count == 1 else f"{count} {many}"


def _lights_part(lights: list[SmarthomeAction]) -> str:
    how_many = _counted(len(lights), "luz", "luzes")
    if all(not light.turn_on for light in lights):
        return f"{how_many} {'apagada' if len(lights) == 1 else 'apagadas'}"
    tones = {(light.color, light.white) for light in lights if light.turn_on}
    tone = tone_label(*next(iter(tones))).lower() if len(tones) == 1 else ""
    return f"{how_many} em {tone}" if tone else how_many


def _air_part(air: SmarthomeAction) -> str:
    if not air.turn_on:
        return "ar desligado"
    if air.temperature is not None:
        return f"ar {air.temperature:.0f} °C"
    return "ar ligado"


def smarthome_parts(routine: Routine) -> list[str]:
    lights = [a for a in routine.smarthome if a.is_light()]
    others = [a for a in routine.smarthome if a.type != LIGHT and a.type not in AIR_TYPES]
    parts = [_lights_part(lights)] if lights else []
    parts.extend(_air_part(a) for a in routine.smarthome if a.type in AIR_TYPES)
    if others:
        parts.append(_counted(len(others), "aparelho", "aparelhos"))
    return parts


def summary(routine: Routine) -> str:
    apps = sum(1 for i in routine.items if i.kind == "app")
    windows = [i for i in routine.items if i.kind == "sites"]
    sites = sum(len(i.urls) for i in windows)
    commands = sum(1 for i in routine.items if i.kind == "command")
    parts = []
    if apps:
        parts.append(_counted(apps, "app", "apps"))
    if windows:
        window_count = _counted(len(windows), "janela", "janelas")
        parts.append(f"{window_count} com {_counted(sites, 'site', 'sites')}" if sites else f"{window_count} do navegador")
    if commands:
        parts.append(_counted(commands, "comando", "comandos"))
    parts.extend(smarthome_parts(routine))
    if routine.dnd:
        parts.append("não perturbe")
    if routine.power:
        parts.append(POWER[routine.power])
    return " · ".join(parts) or "Vazia"


class TemplateItem(NamedTuple):
    screen: int
    place: str
    apps: tuple[str, ...] = ()
    urls: tuple[str, ...] = ()


STEAM = ("steam.desktop", "steam_steam.desktop", "com.valvesoftware.Steam.desktop")
DISCORD = ("discord.desktop", "discord_discord.desktop", "com.discordapp.Discord.desktop")
EDITOR = ("cursor.desktop", "code.desktop", "code_code.desktop", "com.visualstudio.code.desktop")
SLACK = ("slack.desktop", "slack_slack.desktop", "com.slack.Slack.desktop")
TERMINAL = ("org.gnome.Ptyxis.desktop", "org.gnome.Terminal.desktop", "org.gnome.Console.desktop")
NOTES = ("md.obsidian.Obsidian.desktop", "obsidian.desktop", "obsidian_obsidian.desktop")
MUSIC = ("spotify.desktop", "spotify_spotify.desktop", "com.spotify.Client.desktop")

TEMPLATES = {
    "gamer": {
        "name": "Modo gamer",
        "icon": "input-gaming-symbolic",
        "color": "#c01c28",
        "dnd": True,
        "power": "performance",
        "items": [TemplateItem(0, "full", apps=STEAM), TemplateItem(1, "full", apps=DISCORD)],
        "smarthome": {"light": {"color": "purple", "brightness": 40},
                      "air": {"temperature": 21, "modes": ["ACMode.cool"]}},
    },
    "cinema": {
        "name": "Cinema",
        "icon": "video-x-generic-symbolic",
        "color": "#9141ac",
        "dnd": True,
        "power": "",
        "items": [],
        "smarthome": {"light": {"white": "warm_white", "brightness": 10},
                      "air": {"temperature": 23, "modes": ["ACMode.cool", "FanMode.low"]}},
    },
    "sleep": {
        "name": "Dormir",
        "icon": "weather-clear-night-symbolic",
        "color": "#5e5c64",
        "dnd": True,
        "power": "power-saver",
        "items": [],
        "smarthome": {"light": {"turn_on": False},
                      "air": {"temperature": 24, "modes": ["ACMode.cool", "FanMode.low"]}},
    },
    "work": {
        "name": "Trabalho",
        "icon": "x-office-document-symbolic",
        "color": "#1c71d8",
        "dnd": False,
        "power": "",
        "items": [
            TemplateItem(0, "left", urls=("https://mail.google.com", "https://calendar.google.com")),
            TemplateItem(0, "right", apps=SLACK),
            TemplateItem(1, "full", apps=EDITOR),
            TemplateItem(2, "full", apps=TERMINAL),
        ],
    },
    "study": {
        "name": "Estudo",
        "icon": "accessories-dictionary-symbolic",
        "color": "#2ec27e",
        "dnd": True,
        "power": "",
        "items": [
            TemplateItem(0, "left", apps=NOTES),
            TemplateItem(0, "right", urls=("https://www.youtube.com", "https://translate.google.com")),
            TemplateItem(1, "full", apps=MUSIC),
        ],
    },
}

BLANK_NAME = "Nova rotina"
TEMPLATE_NAMES = {key: spec["name"] for key, spec in TEMPLATES.items()} | {"": "Em branco"}


def _light_from_template(device: dict, light: dict) -> SmarthomeAction:
    capabilities = device.get("capabilities") or {}
    action = SmarthomeAction(id=device["id"], name=device.get("name", ""), type=LIGHT,
                             turn_on=light.get("turn_on", True))
    if not action.turn_on:
        return action
    if light.get("color") and capabilities.get("color"):
        action.color = light["color"]
    elif light.get("white") and capabilities.get("white"):
        action.white = light["white"]
    if light.get("brightness") and capabilities.get("brightness"):
        action.brightness = light["brightness"]
    return action


def _mode_instance(device: dict, value: str) -> str | None:
    return next((mode["id"] for mode in device.get("modes") or []
                 if any(option.get("id") == value for option in mode.get("options") or [])), None)


def _air_from_template(device: dict, air: dict) -> SmarthomeAction:
    capabilities = device.get("capabilities") or {}
    action = SmarthomeAction(id=device["id"], name=device.get("name", ""), type=device["type"],
                             turn_on=air.get("turn_on", True))
    if not action.turn_on:
        return action
    if air.get("temperature") is not None and capabilities.get("temperature"):
        limits = device.get("temperature") or {}
        low, high = limits.get("min", DEFAULT_AIR_RANGE[0]), limits.get("max", DEFAULT_AIR_RANGE[1])
        action.temperature = float(min(max(air["temperature"], low), high))
    for value in air.get("modes", []):
        instance = _mode_instance(device, value)
        if instance:
            action.modes[instance] = value
    return action


def smarthome_from_template(spec: dict, devices) -> list[SmarthomeAction]:
    actions = []
    for device in devices or []:
        if not isinstance(device, dict) or device.get("reachable") is False or not device.get("id"):
            continue
        if device.get("type") == LIGHT and "light" in spec:
            actions.append(_light_from_template(device, spec["light"]))
        elif device.get("type") in AIR_TYPES and "air" in spec:
            actions.append(_air_from_template(device, spec["air"]))
    return actions


def _template_items(spec: dict, installed: set[str], monitors: list[str]) -> list[Item]:
    items = []
    for template_item in spec["items"]:
        monitor = monitors[min(template_item.screen, len(monitors) - 1)] if monitors else ""
        if template_item.urls:
            items.append(Item(kind="sites", urls=list(template_item.urls), monitor=monitor, place=template_item.place))
            continue
        app = next((candidate for candidate in template_item.apps if candidate in installed), None)
        if app:
            items.append(Item(kind="app", app=app, monitor=monitor, place=template_item.place))
    return items


def from_template(key: str, routines: list[Routine], installed: set[str], monitors: list[str],
                  devices=()) -> Routine:
    spec = TEMPLATES.get(key)
    if spec is None:
        return Routine(id=new_id(BLANK_NAME, routines), name=BLANK_NAME)
    return Routine(
        id=new_id(spec["name"], routines),
        name=spec["name"],
        icon=spec["icon"],
        color=spec["color"],
        items=_template_items(spec, installed, monitors),
        dnd=spec["dnd"],
        power=spec["power"],
        smarthome=smarthome_from_template(spec.get("smarthome") or {}, devices),
    )
