from __future__ import annotations

from dataclasses import dataclass

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

BUS_NAME = "org.gnome.Mutter.DisplayConfig"
OBJECT_PATH = "/org/gnome/Mutter/DisplayConfig"
INTERFACE = "org.gnome.Mutter.DisplayConfig"
ROTATED_TRANSFORMS = frozenset({1, 3, 5, 7})
MODE_WIDTH, MODE_HEIGHT, MODE_PROPERTIES = 1, 2, 6


class LayoutError(RuntimeError):
    pass


@dataclass(frozen=True)
class Monitor:
    connector: str
    x: int
    y: int
    width: int
    height: int
    scale: float
    transform: int
    primary: bool
    vendor: str = ""
    product: str = ""

    @property
    def is_portrait(self) -> bool:
        return self.height > self.width

    @property
    def label(self) -> str:
        name = " ".join(part for part in (self.vendor, self.product) if part)
        return f"{self.connector} — {name}" if name else self.connector

    def describe(self) -> str:
        marks = []
        if self.primary:
            marks.append("primário")
        if self.is_portrait:
            marks.append("retrato")
        if self.scale != 1.0:
            marks.append(f"escala {self.scale:g}×")
        suffix = f"  [{', '.join(marks)}]" if marks else ""
        return f"{self.connector:<10} {self.width}×{self.height} em +{self.x}+{self.y}{suffix}"


def _proxy() -> Gio.DBusProxy:
    try:
        return Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION, Gio.DBusProxyFlags.NONE, None, BUS_NAME, OBJECT_PATH, INTERFACE, None
        )
    except GLib.Error as exc:
        raise LayoutError(f"não consegui falar com o Mutter: {exc.message}") from exc


def _current_mode(modes) -> tuple[int, int] | None:
    for mode in modes:
        if mode[MODE_PROPERTIES].get("is-current", False):
            return int(mode[MODE_WIDTH]), int(mode[MODE_HEIGHT])
    return None


def _physical_details(physical) -> dict[str, tuple[tuple[int, int] | None, str, str]]:
    return {
        connector: (_current_mode(modes), vendor, product)
        for (connector, vendor, product, _serial), modes, _properties in physical
    }


def _monitor(logical, details) -> Monitor | None:
    x, y, scale, transform, primary, assigned, _properties = logical
    if not assigned:
        return None
    connector = assigned[0][0]
    mode, vendor, product = details.get(connector, (None, "", ""))
    if mode is None:
        return None
    width, height = mode
    if transform in ROTATED_TRANSFORMS:
        width, height = height, width
    return Monitor(
        connector=connector,
        x=int(x),
        y=int(y),
        width=round(width / scale),
        height=round(height / scale),
        scale=float(scale),
        transform=int(transform),
        primary=bool(primary),
        vendor=vendor,
        product=product,
    )


def read_monitors() -> list[Monitor]:
    state = _proxy().call_sync("GetCurrentState", None, Gio.DBusCallFlags.NONE, -1, None)
    if state is None:
        raise LayoutError("GetCurrentState não devolveu nada")
    _serial, physical, logical_monitors, _properties = state.unpack()
    details = _physical_details(physical)
    monitors = [m for m in (_monitor(logical, details) for logical in logical_monitors) if m is not None]
    if not monitors:
        raise LayoutError("o Mutter não reportou nenhuma tela ativa")
    monitors.sort(key=lambda m: (m.x, m.y))
    return monitors


def bounding_box(monitors: list[Monitor]) -> tuple[int, int, int, int]:
    min_x = min(m.x for m in monitors)
    min_y = min(m.y for m in monitors)
    max_x = max(m.x + m.width for m in monitors)
    max_y = max(m.y + m.height for m in monitors)
    return min_x, min_y, max_x - min_x, max_y - min_y


def signature(monitors: list[Monitor]) -> str:
    return "|".join(f"{m.connector}:{m.x},{m.y},{m.width}x{m.height}@{m.scale:g}" for m in monitors)
