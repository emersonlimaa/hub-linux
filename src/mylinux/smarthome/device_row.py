from __future__ import annotations

import time
from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.smarthome import colors  # noqa: E402
from mylinux.smarthome.color_picker import ColorPicker  # noqa: E402
from mylinux.smarthome.items import summary  # noqa: E402
from mylinux.smarthome.providers.base import (  # noqa: E402
    AIR_CONDITIONER,
    BRIGHTNESS,
    COLOR,
    FAN,
    LIGHT,
    MODE,
    PLUG,
    SWITCH,
    TEMPERATURE,
    THERMOSTAT,
    TURN_OFF,
    TURN_ON,
    TV,
    WHITE,
)

ICONS = {LIGHT: "display-brightness-symbolic", PLUG: "system-shutdown-symbolic", SWITCH: "system-shutdown-symbolic",
         AIR_CONDITIONER: "weather-snow-symbolic", THERMOSTAT: "temperature-symbolic", FAN: "weather-windy-symbolic",
         TV: "video-display-symbolic"}
HOLD_S = 6.0
BRIGHTNESS_WAIT_MS = 450
TEMPERATURE_WAIT_MS = 700
EXPANDER_ARROW_PX = 19
MANY_OPTIONS = 4

Send = Callable[[str, object], None]


class _Debounce:
    def __init__(self, wait_ms: int) -> None:
        self._wait_ms = wait_ms
        self._timer = 0

    def __call__(self, fire: Callable[[], None]) -> None:
        if self._timer:
            GLib.source_remove(self._timer)

        def run() -> bool:
            self._timer = 0
            fire()
            return GLib.SOURCE_REMOVE

        self._timer = GLib.timeout_add(self._wait_ms, run)


class _Temperature:
    def __init__(self, temperature: dict, send: Send, touch: Callable[[], None]) -> None:
        self._send = send
        self._touch = touch
        self._value: float | None = None
        self._low = int(temperature.get("min", 16))
        self._high = int(temperature.get("max", 30))
        self._debounce = _Debounce(TEMPERATURE_WAIT_MS)
        self.row = Adw.ActionRow(title="Temperatura")
        box = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        less = Gtk.Button(icon_name="list-remove-symbolic", tooltip_text="1 °C a menos", valign=Gtk.Align.CENTER)
        more = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="1 °C a mais", valign=Gtk.Align.CENTER)
        self._label = Gtk.Label(label="– °C", width_chars=6)
        self._label.add_css_class("title-3")
        for button, delta in ((less, -1), (more, 1)):
            button.add_css_class("circular")
            button.connect("clicked", lambda *_a, d=delta: self._step(d))
        box.append(less)
        box.append(self._label)
        box.append(more)
        self.row.add_suffix(box)

    def _step(self, delta: int) -> None:
        if self._value is None:
            return
        self._value = max(self._low, min(self._high, int(round(self._value)) + delta))
        self._label.set_label(f"{self._value} °C")
        self._touch()
        self._debounce(lambda: self._send(TEMPERATURE, self._value))

    def show(self, temperature: dict) -> None:
        if temperature.get("target") is not None:
            self._value = temperature["target"]
            self._label.set_label(f"{self._value:.0f} °C")
        ambient = temperature.get("ambient")
        self.row.set_subtitle(f"Na sala: {ambient:.0f} °C" if ambient is not None else "")


def _mode_box(mode: dict, send: Send) -> tuple[Gtk.Widget, dict[str, Gtk.Button]]:
    many = len(mode["options"]) > MANY_OPTIONS
    if many:
        box = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=6, row_spacing=6,
                          max_children_per_line=8, homogeneous=False)
    else:
        box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
    buttons = {}
    for option in mode["options"]:
        button = Gtk.Button(label=option["name"], valign=Gtk.Align.CENTER)
        button.connect("clicked", lambda *_a, v=option["id"]: send(MODE, v))
        box.append(button)
        buttons[option["id"]] = button
    if not many:
        row = Adw.ActionRow(title=GLib.markup_escape_text(mode["name"]))
        row.add_suffix(box)
        return row, buttons
    row = Adw.PreferencesRow(activatable=False)
    column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=10, margin_bottom=10,
                     margin_start=12, margin_end=12)
    column.append(Gtk.Label(label=mode["name"], xalign=0))
    column.append(box)
    row.set_child(column)
    return row, buttons


class DeviceRow:
    def __init__(self, item: dict, send: Callable[[str, str, object], None]) -> None:
        self.id = item["id"]
        self._send_action = send
        self._held_at = 0.0
        self._syncing = False
        caps = item["capabilities"]
        expandable = any(caps.get(key) for key in ("brightness", "color", "white", "temperature", "modes"))
        title = GLib.markup_escape_text(item["name"])
        self.widget = Adw.ExpanderRow(title=title) if expandable else Adw.ActionRow(title=title)
        self._icon = Gtk.Image(icon_name=ICONS.get(item["type"], "system-shutdown-symbolic"))
        self.widget.add_prefix(self._icon)
        self._switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self._switch.connect("notify::active", self._switched)
        self.widget.add_suffix(self._switch)
        if not expandable:
            self.widget.add_suffix(Gtk.Box(width_request=EXPANDER_ARROW_PX))
        self._scale = self._add_brightness() if caps["brightness"] else None
        self._picker = self._add_colors(caps) if caps["color"] or caps["white"] else None
        self._temperature = self._add_temperature(item) if caps.get("temperature") else None
        self._modes = {mode["id"]: self._add_mode(mode) for mode in item.get("modes") or []}

    def _add_brightness(self) -> Gtk.Scale:
        row = Adw.ActionRow(title="Brilho")
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        scale.set_hexpand(True)
        scale.set_size_request(240, -1)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        debounce = _Debounce(BRIGHTNESS_WAIT_MS)

        def slid(*_args) -> None:
            if not self._syncing:
                self.hold()
                debounce(lambda: self._send(BRIGHTNESS, int(scale.get_value())))

        scale.connect("value-changed", slid)
        row.add_suffix(scale)
        self.widget.add_row(row)
        return scale

    def _add_colors(self, caps: dict) -> ColorPicker:
        picker = ColorPicker(self._send, color=caps["color"], white=caps["white"])
        holder = Adw.PreferencesRow(activatable=False, focusable=False)
        holder.set_child(picker)
        self.widget.add_row(holder)
        return picker

    def _add_temperature(self, item: dict) -> _Temperature:
        temperature = _Temperature(item.get("temperature") or {}, self._send, self.hold)
        self.widget.add_row(temperature.row)
        return temperature

    def _add_mode(self, mode: dict) -> dict[str, Gtk.Button]:
        row, buttons = _mode_box(mode, self._send)
        self.widget.add_row(row)
        return buttons

    @property
    def held(self) -> bool:
        return time.monotonic() - self._held_at < HOLD_S

    def hold(self) -> None:
        self._held_at = time.monotonic()

    def release(self) -> None:
        self._held_at = 0.0

    def _send(self, action: str, value: object = None) -> None:
        self.hold()
        self._send_action(self.id, action, value)

    def _switched(self, switch, _property) -> None:
        if not self._syncing:
            self._send(TURN_ON if switch.get_active() else TURN_OFF)

    def update(self, item: dict) -> None:
        self.widget.set_subtitle(GLib.markup_escape_text(summary(item)))
        if self.held:
            return
        self._syncing = True
        self._switch.set_active(bool(item["on"]))
        self._switch.set_sensitive(item["reachable"])
        if self._scale is not None and item["brightness"] is not None:
            self._scale.set_value(item["brightness"])
        if self._temperature is not None:
            self._temperature.show(item.get("temperature") or {})
        self._show_modes(item)
        self._syncing = False
        self._icon.set_opacity(1.0 if item["on"] else 0.45)
        self._show_color(item)

    def _show_modes(self, item: dict) -> None:
        current = {mode["id"]: mode["current"] for mode in item.get("modes") or []}
        for instance, buttons in self._modes.items():
            for value, button in buttons.items():
                if value == current.get(instance):
                    button.add_css_class("suggested-action")
                else:
                    button.remove_css_class("suggested-action")

    def _show_color(self, item: dict) -> None:
        if self._picker is None:
            return
        if item["color"] and item.get("colorName"):
            self._picker.select(COLOR, item["colorName"])
        elif item["kelvin"]:
            self._picker.select(WHITE, colors.white_for(item["kelvin"]))
        else:
            self._picker.select(None, None)
