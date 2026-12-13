from __future__ import annotations

import math
import re

ICONS: dict[str, str] = {
    "home": "M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
    "pc": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    "light": "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.7.5 1.1 1.3 1.1 2.2h5c0-.9.4-1.7 1.1-2.2A6 6 0 0 0 12 3z",
    "check": '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="m7.5 10 2 2 4-4M7.5 16h9"/>',
    "server": '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/>'
              '<path d="M7 7.5h.01M7 16.5h.01"/>',
    "palette": '<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.6-.8 1.6-1.6 0-.5-.2-.8-.5-1.2-.3-.3-.5-.7-.5-1.2 0-.9.7-1.6 '
               '1.6-1.6H16a5 5 0 0 0 5-5C21 6.4 17 3 12 3z"/><circle cx="7.5" cy="11" r="1"/>'
               '<circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
    "antenna": '<circle cx="12" cy="12" r="2"/><path d="M8.5 8.5a5 5 0 0 0 0 7M15.5 8.5a5 5 0 0 1 0 7M5.6 5.6a9 9 0 0 0 0 '
               '12.8M18.4 5.6a9 9 0 0 1 0 12.8"/>',
    "settings": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "power": "M12 3v8M6.3 6.8a8 8 0 1 0 11.4 0",
    "lock": '<rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/>',
    "moon": "M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z",
    "restart": "M20 12a8 8 0 1 1-2.3-5.7M20 4v4h-4",
    "sound": "M4 9.5v5h3.5L12 18V6L7.5 9.5zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11",
    "mute": "M4 9.5v5h3.5L12 18V6L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5",
    "play": "M8 5.5v13l10.5-6.5z",
    "pause": "M8 5v14M16 5v14",
    "next": "M6 5.5v13l9-6.5zM18 5v14",
    "previous": "M18 6 8 12l10 6zM6 6v12",
    "window": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/>'
            '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/>'
            '<rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    "bolt": "M13 3 4.5 13.5H11l-1 7.5 8.5-10.5H12z",
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>',
    "folder": "M3 7.5a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    "clip": '<rect x="6" y="4.5" width="12" height="16" rx="2"/><path d="M9.5 4.5V3h5v1.5M9 10h6M9 14h4"/>',
    "phone": '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
    "speaker": '<rect x="5" y="3" width="14" height="18" rx="7"/><circle cx="12" cy="13" r="3"/><path d="M12 7h.01"/>',
    "bar": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 8.5h18M16 6.2h2"/>',
    "arrow": "m9 6 6 6-6 6",
    "x": "M6 6l12 12M18 6 6 18",
    "send": "M4.5 12 20 4.5 15 20l-3.5-6.5zM11.5 13.5 20 4.5",
    "snow": "M12 3v18M4.2 7.5l15.6 9M4.2 16.5l15.6-9M9.5 4.5 12 6l2.5-1.5M9.5 19.5 12 18l2.5 1.5",
    "download": "M12 4v11M7 10.5l5 5 5-5M5 20h14",
    "chat": "M4 5.5h16v11H9.5L5 20v-3.5H4z",
    "star": "m12 3.5 2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z",
    "board": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v11"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6'
             '-3.8-9S9.5 5.6 12 3z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "plus": "M12 5v14M5 12h14",
    "minus": "M5 12h14",
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9.5 2.5V6M14.5 2.5V6M9.5 18v3.5M14.5 18v3.5M2.5 '
           '9.5H6M2.5 14.5H6M18 9.5h3.5M18 14.5h3.5"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5-9 9"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/>',
    "verify": "m5 12.5 4.5 4.5L19 7.5",
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.5h.01"/>',
    "dock": '<rect x="3" y="14" width="18" height="6" rx="2"/><path d="M7 17h.01M10.5 17h.01M14 17h.01M17.5 17h.01M3 4h18"/>',
    "text": "M5 6h14M5 12h14M5 18h9",
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 '
           '19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "plug": "M12 21.5V17M9 7.5v-5M15 7.5v-5M17.5 7.5v5a4.5 4.5 0 0 1-4.5 4.5h-2a4.5 4.5 0 0 1-4.5-4.5v-5z",
    "tv": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="m16 3-4 4-4-4"/>',
    "fan": "M10.8 16.4a6.1 6.1 0 0 1-8.6-7l5.4 1.4a6.1 6.1 0 0 1 7-8.6l-1.4 5.4a6.1 6.1 0 0 1 8.6 7l-5.4-1.4a6.1 6.1 0 0 1-7 "
           "8.6zM12 12h.01",
    "pencil": "M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4",
    "down": "m6 9.5 6 6 6-6",
    "back": "m15 6-6 6 6 6",
    "disk": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 14h18M7 16.5h.01"/>',
}

STROKE_WIDTH = 1.8
VIEWBOX = 24

_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_ELEMENT = re.compile(r"<(path|rect|circle)\b([^>]*)/?>")
_ATTRIBUTE = re.compile(r'([a-z-]+)="([^"]*)"')
_PARAMETERS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}

Operation = tuple


def _vector_angle(ux: float, uy: float, vx: float, vy: float) -> float:
    return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)


def _arc_curves(x1, y1, rx, ry, phi, large, sweep, x2, y2) -> list[Operation]:
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [("L", x2, y2)]
    rx, ry = abs(rx), abs(ry)
    cos_p, sin_p = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cos_p * dx + sin_p * dy, -sin_p * dx + cos_p * dy
    scale = (x1p ** 2) / (rx ** 2) + (y1p ** 2) / (ry ** 2)
    if scale > 1:
        rx, ry = rx * math.sqrt(scale), ry * math.sqrt(scale)
    numerator = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    denominator = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    factor = math.sqrt(max(0.0, numerator / denominator)) if denominator else 0.0
    if large == sweep:
        factor = -factor
    cxp, cyp = factor * rx * y1p / ry, -factor * ry * x1p / rx
    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) / 2
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) / 2

    t1 = _vector_angle(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = _vector_angle((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    segments = max(1, math.ceil(abs(dt) / (math.pi / 2) - 1e-9))
    step = dt / segments
    k = 4 / 3 * math.tan(step / 4)

    def point(t: float) -> tuple[float, float]:
        x, y = rx * math.cos(t), ry * math.sin(t)
        return cx + cos_p * x - sin_p * y, cy + sin_p * x + cos_p * y

    def derivative(t: float) -> tuple[float, float]:
        x, y = -rx * math.sin(t), ry * math.cos(t)
        return cos_p * x - sin_p * y, sin_p * x + cos_p * y

    curves: list[Operation] = []
    t = t1
    for _ in range(segments):
        a, b = point(t), point(t + step)
        da, db = derivative(t), derivative(t + step)
        curves.append(("C", a[0] + k * da[0], a[1] + k * da[1], b[0] - k * db[0], b[1] - k * db[1], b[0], b[1]))
        t += step
    return curves


class _PathReader:
    def __init__(self) -> None:
        self.ops: list[Operation] = []
        self.x = self.y = 0.0
        self.start_x = self.start_y = 0.0
        self.control: tuple[float, float] | None = None
        self.quad: tuple[float, float] | None = None

    def close(self) -> None:
        self.ops.append(("Z",))
        self.x, self.y = self.start_x, self.start_y
        self.control = self.quad = None

    def apply(self, command: str, v: list[float]) -> str:
        relative = command.islower()
        kind = command.upper()
        ox, oy = (self.x, self.y) if relative else (0.0, 0.0)
        control = quad = None
        if kind == "M":
            self._move(ox + v[0], oy + v[1])
            command = "l" if relative else "L"
        elif kind == "L":
            self._line(ox + v[0], oy + v[1])
        elif kind == "H":
            self._line(ox + v[0], self.y)
        elif kind == "V":
            self._line(self.x, oy + v[0])
        elif kind == "C":
            control = self._cubic(ox + v[0], oy + v[1], ox + v[2], oy + v[3], ox + v[4], oy + v[5])
        elif kind == "S":
            x1, y1 = self._reflect(self.control)
            control = self._cubic(x1, y1, ox + v[0], oy + v[1], ox + v[2], oy + v[3])
        elif kind == "Q":
            quad = self._quadratic(ox + v[0], oy + v[1], ox + v[2], oy + v[3])
        elif kind == "T":
            qx, qy = self._reflect(self.quad)
            quad = self._quadratic(qx, qy, ox + v[0], oy + v[1])
        elif kind == "A":
            self._arc(v, ox + v[5], oy + v[6])
        self.control, self.quad = control, quad
        return command

    def _move(self, x: float, y: float) -> None:
        self.x, self.y = x, y
        self.start_x, self.start_y = x, y
        self.ops.append(("M", x, y))

    def _line(self, x: float, y: float) -> None:
        self.x, self.y = x, y
        self.ops.append(("L", x, y))

    def _reflect(self, point: tuple[float, float] | None) -> tuple[float, float]:
        return (2 * self.x - point[0], 2 * self.y - point[1]) if point else (self.x, self.y)

    def _cubic(self, x1, y1, x2, y2, x, y) -> tuple[float, float]:
        self.ops.append(("C", x1, y1, x2, y2, x, y))
        self.x, self.y = x, y
        return x2, y2

    def _quadratic(self, qx, qy, fx, fy) -> tuple[float, float]:
        x, y = self.x, self.y
        self.ops.append(("C", x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y), fx + 2 / 3 * (qx - fx), fy + 2 / 3 * (qy - fy),
                         fx, fy))
        self.x, self.y = fx, fy
        return qx, qy

    def _arc(self, v: list[float], fx: float, fy: float) -> None:
        self.ops.extend(_arc_curves(self.x, self.y, v[0], v[1], v[2], bool(v[3]), bool(v[4]), fx, fy))
        self.x, self.y = fx, fy


def parse_path(d: str) -> list[Operation]:
    tokens = _TOKEN.findall(d)
    reader = _PathReader()
    i = 0
    command = ""
    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command in "Zz":
                reader.close()
                continue
        count = _PARAMETERS[command.upper()]
        if i + count > len(tokens):
            break
        values = [float(t) for t in tokens[i:i + count]]
        i += count
        command = reader.apply(command, values)
    return reader.ops


def _number(attributes: dict, name: str) -> float:
    try:
        return float(attributes.get(name, 0))
    except ValueError:
        return 0.0


def _rectangle(a: dict) -> list[Operation]:
    x, y, w, h = _number(a, "x"), _number(a, "y"), _number(a, "width"), _number(a, "height")
    r = min(_number(a, "rx"), w / 2, h / 2)
    if r <= 0:
        return [("M", x, y), ("L", x + w, y), ("L", x + w, y + h), ("L", x, y + h), ("Z",)]
    d = (f"M{x + r} {y}H{x + w - r}A{r} {r} 0 0 1 {x + w} {y + r}V{y + h - r}A{r} {r} 0 0 1 {x + w - r} {y + h}"
         f"H{x + r}A{r} {r} 0 0 1 {x} {y + h - r}V{y + r}A{r} {r} 0 0 1 {x + r} {y}Z")
    return parse_path(d)


def _circle(a: dict) -> list[Operation]:
    cx, cy, r = _number(a, "cx"), _number(a, "cy"), _number(a, "r")
    return parse_path(f"M{cx + r} {cy}A{r} {r} 0 1 1 {cx - r} {cy}A{r} {r} 0 1 1 {cx + r} {cy}Z")


_ELEMENT_READERS = {"path": lambda a: parse_path(a.get("d", "")), "rect": _rectangle, "circle": _circle}


def shapes(name: str) -> list[tuple[list[Operation], bool]]:
    source = ICONS.get(name, "")
    if not source:
        return []
    if not source.startswith("<"):
        return [(parse_path(source), False)]
    found = []
    for element, rest in _ELEMENT.findall(source):
        attributes = dict(_ATTRIBUTE.findall(rest))
        found.append((_ELEMENT_READERS[element](attributes), attributes.get("fill") == "currentColor"))
    return found
