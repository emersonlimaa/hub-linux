from __future__ import annotations

import copy
import json
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from mylinux import shell
from mylinux.widgets.shapes import NO_SHAPE

TYPES = {
    "clock": "Relógio",
    "worldclock": "Relógios do mundo",
    "calendar": "Calendário",
    "note": "Nota",
    "todo": "Tarefas",
    "timer": "Cronômetro",
    "media": "Música",
    "system": "Sistema",
    "weather": "Clima",
    "user": "Usuário",
    "photo": "Foto",
    "text": "Texto",
}

ICONS = {
    "clock": "preferences-system-time-symbolic",
    "worldclock": "find-location-symbolic",
    "calendar": "x-office-calendar-symbolic",
    "note": "document-edit-symbolic",
    "todo": "checkbox-checked-symbolic",
    "timer": "timer-symbolic",
    "media": "audio-x-generic-symbolic",
    "system": "utilities-system-monitor-symbolic",
    "weather": "weather-few-clouds-symbolic",
    "user": "avatar-default-symbolic",
    "photo": "image-x-generic-symbolic",
    "text": "insert-text-symbolic",
}

THEME = "theme"
DARK = "dark"
TRANSPARENT = "transparent"
STYLES = {
    THEME: "Cores do tema",
    DARK: "Escuro",
    "light": "Claro",
    "glass": "Vidro",
    TRANSPARENT: "Só o conteúdo",
}
NOTE_COLORS = {"yellow": "Amarelo", "pink": "Rosa", "green": "Verde", "blue": "Azul", "purple": "Roxo"}
DIGITAL = "digital"
COOKIE = "cookie"
DAILY = "daily"
CLOCK_LOOKS = {DIGITAL: "Digital", COOKIE: "Biscoito (ponteiros)", DAILY: "Dia da semana"}
CLOCK_MARKS = {"dots": "Pontos", "numbers": "Números", "none": "Nenhuma"}
SYSTEM_LOOKS = {"bars": "Barras", "blocks": "Blocos com anel"}
FOCUS = "focus"
STOPWATCH = "stopwatch"
COUNTDOWN = "countdown"
TIMER_MODES = {FOCUS: "Foco (pomodoro)", STOPWATCH: "Cronômetro", COUNTDOWN: "Contagem regressiva"}
TEXT_ALIGN = {"left": "Esquerda", "center": "Centro", "right": "Direita"}
TEXT_WEIGHT = {"thin": "Fino", "normal": "Normal", "bold": "Negrito"}

DEFAULT_OPTIONS = {
    "clock": {"look": DIGITAL, "seconds": False, "date": True, "sides": 9, "marks": "dots"},
    "worldclock": {"zones": []},
    "calendar": {},
    "note": {"title": "", "text": "Escreva aqui", "color": "yellow"},
    "todo": {"title": "Tarefas", "hideDone": False, "limit": 8},
    "timer": {"mode": FOCUS, "focus": 25, "pause": 5, "longPause": 15, "cycles": 4, "countdown": 5},
    "media": {"lyrics": True, "volume": True, "others": True},
    "system": {"look": "bars", "cpu": True, "ram": True, "disk": True, "temp": False, "battery": False},
    "weather": {"city": "", "lat": None, "lon": None, "forecast": False},
    "user": {},
    "photo": {"path": "", "shape": NO_SHAPE, "render": "", "width": 300, "height": 200},
    "text": {"text": "Bom dia", "size": 2.5, "align": "left", "weight": "thin", "accent": False},
}

DEFAULT_STYLE = {
    "clock": TRANSPARENT,
    "text": TRANSPARENT,
    "note": DARK,
    "photo": DARK,
    "calendar": DARK,
    "system": DARK,
    "weather": DARK,
}

ESTIMATED_SIZE = {
    "clock": (220, 120),
    "worldclock": (250, 130),
    "calendar": (245, 210),
    "note": (220, 100),
    "todo": (290, 220),
    "timer": (230, 300),
    "media": (330, 300),
    "system": (260, 150),
    "weather": (180, 120),
    "user": (300, 170),
    "photo": (300, 210),
    "text": (300, 80),
}

GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
DEFAULT_POSITION = 80
FALLBACK_SIZE = (220, 120)
SIZES_TIMEOUT_MS = 1000


@dataclass
class Widget:
    id: str
    type: str
    monitor: str
    x: int = DEFAULT_POSITION
    y: int = DEFAULT_POSITION
    scale: float = 1.0
    style: str = DARK
    options: dict = field(default_factory=dict)

    @property
    def title(self) -> str:
        return TYPES.get(self.type, self.type)


def _new_id() -> str:
    return uuid.uuid4().hex[:8]


def _default_options(widget_type: str) -> dict:
    return copy.deepcopy(DEFAULT_OPTIONS[widget_type])


def _from_raw(raw: dict) -> Widget:
    return Widget(
        id=str(raw.get("id") or _new_id()),
        type=raw["type"],
        monitor=str(raw.get("monitor", "")),
        x=int(raw.get("x", DEFAULT_POSITION)),
        y=int(raw.get("y", DEFAULT_POSITION)),
        scale=float(raw.get("scale", 1.0)),
        style=str(raw.get("style", DARK)),
        options={**_default_options(raw["type"]), **dict(raw.get("options") or {})},
    )


def load() -> list[Widget]:
    raws = shell.read_json("widgets", [])
    return [_from_raw(raw) for raw in raws if isinstance(raw, dict) and raw.get("type") in TYPES]


def save(widgets: list[Widget]) -> None:
    shell.write_json("widgets", [asdict(w) for w in widgets])


def new(widget_type: str, monitor: str, count: int) -> Widget:
    step = 40 * (count % 8)
    return Widget(
        id=_new_id(),
        type=widget_type,
        monitor=monitor,
        x=120 + step,
        y=100 + step,
        style=DEFAULT_STYLE.get(widget_type, THEME),
        options=_default_options(widget_type),
    )


def live_sizes() -> dict[str, tuple[int, int]]:
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = bus.call_sync(
            "org.gnome.Shell",
            "/io/github/emersonlimaa/MyLinux",
            "io.github.emersonlimaa.MyLinux",
            "GetWidgetSizes",
            None,
            GLib.VariantType.new("(s)"),
            Gio.DBusCallFlags.NO_AUTO_START,
            SIZES_TIMEOUT_MS,
            None,
        )
        (text,) = reply.unpack()
        return {key: (int(v[0]), int(v[1])) for key, v in json.loads(text).items()}
    except (GLib.Error, ValueError, TypeError):
        return {}


def size_of(widget: Widget, live: dict[str, tuple[int, int]]) -> tuple[int, int]:
    if widget.id in live:
        return live[widget.id]
    width, height = ESTIMATED_SIZE.get(widget.type, FALLBACK_SIZE)
    return round(width * widget.scale), round(height * widget.scale)


def clamp(x: int, y: int, width: int, height: int, screen_w: int, screen_h: int) -> tuple[int, int]:
    return max(0, min(x, screen_w - width)), max(0, min(y, screen_h - height))


def region(x: int, y: int, width: int, height: int, screen_w: int, screen_h: int) -> str:
    col = min(2, max(0, int((x + width / 2) * 3 // max(1, screen_w))))
    row = min(2, max(0, int((y + height / 2) * 3 // max(1, screen_h))))
    return REGIONS[row][col]


REGIONS = (
    ("em cima à esquerda", "em cima, no meio", "em cima à direita"),
    ("à esquerda, no meio", "no centro", "à direita, no meio"),
    ("embaixo à esquerda", "embaixo, no meio", "embaixo à direita"),
)


def anchor(row: int, col: int, width: int, height: int, screen_w: int, screen_h: int, margin: int) -> tuple[int, int]:
    xs = (margin, (screen_w - width) // 2, screen_w - width - margin)
    ys = (margin, (screen_h - height) // 2, screen_h - height - margin)
    return clamp(xs[col], ys[row], width, height, screen_w, screen_h)


def _place(item: dict, name: str) -> dict:
    parts = [item.get("name"), item.get("admin1"), item.get("country")]
    return {
        "label": ", ".join(p for p in parts if p),
        "city": item.get("name", name),
        "lat": round(float(item["latitude"]), 4),
        "lon": round(float(item["longitude"]), 4),
        "timezone": item.get("timezone", ""),
    }


def geocode(name: str) -> list[dict]:
    query = urllib.parse.urlencode({"name": name, "count": 5, "language": "pt", "format": "json"})
    with urllib.request.urlopen(f"{GEOCODING}?{query}", timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
    return [_place(item, name) for item in data.get("results") or []]


def load_prefs() -> dict:
    return shell.read_json("widget-prefs", {})


def save_prefs(prefs: dict) -> None:
    shell.write_json("widget-prefs", prefs)
