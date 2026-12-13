from __future__ import annotations

import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.design import data  # noqa: E402
from mylinux.design.components import (  # noqa: E402
    Block, Icon, box, button, children, label, set_current, toggle_class,
)
from mylinux.design.dashboard import run_in_background  # noqa: E402
from mylinux.home.format import mode_label  # noqa: E402

LIGHT_PREFIX = "light:"
HOLD_S = 8
BRIGHTNESS_DELAY_MS = 450
TEMPERATURE_DELAY_MS = 600
UNLIT_BULB = "#fff1d6"
UNLIT_DEVICE = "#9ba1ab"
NO_ACCOUNT = "Conecte a conta da casa para ver as luzes e o ar aqui."
NO_DEVICES = "Nenhuma luz nem ar nas contas da casa."
SMARTHOME = "smarthome"


def _popover_title(text: str, **props) -> Gtk.Label:
    return label(text, "ml-popover-title", **props)


class LightCard:
    def __init__(self, cards: "SmarthomeCards", light: data.Light) -> None:
        self.light_id = light.id
        self.painting = False
        block = Block(classes=("ml-light",), on_tap=lambda: cards.toggle_light(light.id))
        column = box(True, 12, vexpand=True, valign=Gtk.Align.START)
        self.lamp = Gtk.Button(css_classes=["ml-lamp", "round"], halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.lamp.set_child(Icon(data.device_icon(light.type), 28))
        self.lamp.connect("clicked", lambda _b: cards.toggle_light(light.id))
        column.append(self.lamp)
        texts = box(True, 2)
        self.name = label(light.name, "ml-light-name", xalign=0.5)
        self.text = label("", "ml-light-text", xalign=0.5)
        texts.append(self.name)
        texts.append(self.text)
        column.append(texts)
        self.brightness = self._brightness(cards, light) if light.has_brightness else None
        if self.brightness is not None:
            column.append(self.brightness)
        overlay = Gtk.Overlay(child=column, vexpand=True)
        self.color_item: Gtk.MenuButton | None = None
        self.swatch: Gtk.Box | None = None
        self.color_buttons: list[tuple[Gtk.Button, data.ColorOption]] = []
        quick, whites = data.color_options(light)
        if quick or whites:
            overlay.add_overlay(self._color_item(cards, light, quick, whites))
        self.card = cards.page.add_card(LIGHT_PREFIX + light.id, block, overlay, light.name)
        self.card.set_editing(cards.page.editing)

    def _brightness(self, cards: "SmarthomeCards", light: data.Light) -> Gtk.Scale:
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.add_css_class("ml-brightness")
        scale.set_tooltip_text(f"Brilho: {light.name}")
        scale.connect("value-changed", lambda s: cards.brightness_moved(light.id, s))
        return scale

    def _color_item(self, cards: "SmarthomeCards", light: data.Light, quick, whites) -> Gtk.MenuButton:
        self.swatch = Gtk.Box(css_classes=["ml-swatch"], halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.color_item = Gtk.MenuButton(css_classes=["ml-color-item"], halign=Gtk.Align.END, valign=Gtk.Align.START,
                                         tooltip_text=f"Cor: {light.name}")
        self.color_item.set_child(self.swatch)
        popover = Gtk.Popover(css_classes=["ml-popover"])
        body = box(True, 8)
        for title, options in (("Cores", quick), ("Brancos", whites)):
            if options:
                body.append(_popover_title(title))
                body.append(self._color_grid(cards, popover, options))
        popover.set_child(body)
        self.color_item.set_popover(popover)
        return self.color_item

    def _color_grid(self, cards: "SmarthomeCards", popover: Gtk.Popover, options) -> Gtk.Grid:
        grid = Gtk.Grid(column_spacing=10, row_spacing=10, column_homogeneous=True, margin_bottom=4)
        for k, option in enumerate(options):
            widget = Gtk.Button(css_classes=["ml-color-button", cards.window.visual.color_class(option.swatch)],
                                tooltip_text=option.label, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            widget.connect("clicked", lambda _b, o=option: (popover.popdown(), cards.choose_color(self.light_id, o)))
            grid.attach(widget, k % 3, k // 3, 1, 1)
            self.color_buttons.append((widget, option))
        return grid

    def paint(self, cards: "SmarthomeCards", light: data.Light) -> None:
        self.name.set_label(light.name)
        self.text.set_label(light.text)
        lit = bool(light.on) and light.reachable
        block = self.card.block
        cards.window.visual.paint(block, light.color or (UNLIT_BULB if light.is_bulb else UNLIT_DEVICE))
        toggle_class(block, "lit", lit)
        toggle_class(block, "unresponsive", not light.reachable)
        self._paint_brightness(cards, light)
        self._paint_color(cards, light, lit)
        block.set_tooltip_text(f"{light.name}: clique para {'apagar' if lit else 'acender'}")
        self.lamp.set_tooltip_text("Apagar" if lit else "Acender")

    def _paint_brightness(self, cards: "SmarthomeCards", light: data.Light) -> None:
        if self.brightness is None:
            return
        self.painting = True
        if not cards.brightness_pending(light.id):
            self.brightness.set_value(light.brightness or 100)
        self.brightness.set_sensitive(light.reachable)
        self.brightness.set_opacity(1 if light.reachable else 0)
        self.brightness.set_can_target(light.reachable)
        self.painting = False

    def _paint_color(self, cards: "SmarthomeCards", light: data.Light, lit: bool) -> None:
        if self.color_item is None:
            return
        cards.window.visual.paint(self.swatch, light.color or UNLIT_BULB)
        self.color_item.set_sensitive(light.reachable)
        self.color_item.set_tooltip_text(f"Cor: {light.color_name or 'escolher'}" if light.reachable else None)
        color = (light.color or "").lower()
        for widget, option in self.color_buttons:
            set_current(widget, lit and bool(color) and color in (option.swatch.lower(), str(option.value).lower()))


class AcCard:
    def __init__(self, cards: "SmarthomeCards") -> None:
        self._cards = cards
        self._from_reading = False
        self._modes_signature: tuple = ()
        self._mode_items: dict[str, tuple[Gtk.MenuButton, Gtk.Label, dict[str, Gtk.Button]]] = {}
        self.block = Block("Ar", "snow", classes=("ml-climate",))
        self.switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch.connect("notify::active", lambda s, _p: None if self._from_reading else cards.switch_ac(s.get_active()))
        self.block.head.append(self.switch)
        self.content = box(True, 6, vexpand=True, valign=Gtk.Align.CENTER)
        self.content.append(self._temperature_row())
        self.mode = label("", "ml-light-text", xalign=0.5)
        self.content.append(self.mode)
        self.modes = Adw.WrapBox(child_spacing=8, line_spacing=8, align=0.5, css_classes=["ml-climate-modes"])
        self.content.append(self.modes)

    def _temperature_row(self) -> Gtk.Box:
        row = box(False, 18, halign=Gtk.Align.CENTER)
        row.append(button(None, "minus", "ml-icon-button", "tinted", "round",
                          on_click=lambda: self._cards.step_temperature(-1), hint="Menos"))
        number = box(False, 0, halign=Gtk.Align.CENTER)
        self.temperature = Gtk.Label(label="—", css_classes=["ml-climate-temperature", "ml-num"])
        number.append(self.temperature)
        number.append(Gtk.Label(label="°", css_classes=["ml-climate-degree"], valign=Gtk.Align.START))
        row.append(number)
        row.append(button(None, "plus", "ml-icon-button", "tinted", "round",
                          on_click=lambda: self._cards.step_temperature(1), hint="Mais"))
        return row

    def paint(self, ac: data.AirConditioner) -> None:
        self._from_reading = True
        self.switch.set_active(bool(ac.on))
        self._from_reading = False
        self.temperature.set_label(f"{ac.target:.0f}" if ac.target is not None else "—")
        parts = [("" if ac.modes else ac.mode) if ac.on else "Desligado"]
        if ac.ambient is not None:
            parts.append(f"sala {ac.ambient:.0f}°")
        if not ac.reachable:
            parts = ["Não respondeu"]
        self.mode.set_label(" · ".join(p for p in parts if p))
        self._paint_modes(ac)
        self.block.set_tooltip_text(ac.name)
        toggle_class(self.block, "on", bool(ac.on))

    def _paint_modes(self, ac: data.AirConditioner) -> None:
        signature = tuple((m.instance, tuple(m.options)) for m in ac.modes)
        if signature != self._modes_signature:
            self._modes_signature = signature
            self._mode_items = {}
            for child in list(children(self.modes)):
                self.modes.remove(child)
            for mode in ac.modes:
                self._mode_items[mode.instance] = self._mode_item(mode)
                self.modes.append(self._mode_items[mode.instance][0])
        for mode in ac.modes:
            item = self._mode_items.get(mode.instance)
            if item is None:
                continue
            widget, text, options = item
            text.set_label(mode_label(mode))
            widget.set_sensitive(ac.reachable)
            for value, option in options.items():
                set_current(option, value == mode.current)
        self.modes.set_visible(bool(ac.modes))

    def _mode_item(self, mode: data.AcMode) -> tuple[Gtk.MenuButton, Gtk.Label, dict[str, Gtk.Button]]:
        item = Gtk.MenuButton(css_classes=["ml-choice"], tooltip_text=mode.name or "Modo")
        inner = box(False, 6)
        text = Gtk.Label(label=mode_label(mode))
        inner.append(text)
        inner.append(Icon("down", 14, css_classes=["ml-icon", "ml-dim"]))
        item.set_child(inner)
        popover = Gtk.Popover(css_classes=["ml-popover"])
        body = box(True, 2)
        body.append(_popover_title(mode.name or "Modo", margin_bottom=4))
        options: dict[str, Gtk.Button] = {}
        for value, name in mode.options:
            option = Gtk.Button(css_classes=["ml-popover-option"])
            row = box(False, 10)
            row.append(label(name, hexpand=True))
            row.append(Icon("verify", 16, css_classes=["ml-icon", "ml-current-mark"]))
            option.set_child(row)
            option.connect("clicked", lambda _b, i=mode.instance, v=value: (popover.popdown(),
                                                                           self._cards.choose_mode(i, v)))
            options[value] = option
            body.append(option)
        popover.set_child(body)
        item.set_popover(popover)
        return item, text, options


class SmarthomeCards:
    def __init__(self, page, window) -> None:
        self.page = page
        self.window = window
        self.smarthome = data.Smarthome()
        self._hold_until: dict[str, float] = {}
        self._brightness_wait: dict[str, int] = {}
        self._temperature_wait = 0
        self._lights: dict[str, LightCard] = {}
        self.ac = AcCard(self)
        page.add_card("ac", self.ac.block, self.ac.content)
        empty = Block("Casa", "light", on_tap=self.open_smarthome)
        content = box(True, 12, vexpand=True, valign=Gtk.Align.CENTER)
        self.empty_text = label(NO_ACCOUNT, "ml-row-subtitle", lines=3, wrap=True)
        content.append(self.empty_text)
        self.add_button = button("Adicionar dispositivo", "plus", "ml-button", "primary", icon_size=16,
                                 on_click=lambda: self.open_smarthome(add=True))
        self.open_button = button("Abrir a Casa", "arrow", "ml-button", icon_size=16, on_click=self.open_smarthome)
        for widget in (self.add_button, self.open_button):
            widget.set_halign(Gtk.Align.START)
            content.append(widget)
        page.add_card(SMARTHOME, empty, content)

    def open_smarthome(self, add: bool = False) -> None:
        self.window.show_page(SMARTHOME)
        smarthome_page = self.window.feature_page(SMARTHOME) if add else None
        if smarthome_page is not None:
            smarthome_page.open_add()

    def light_card_ids(self) -> list[str]:
        return [LIGHT_PREFIX + light_id for light_id in self._lights]

    def _held(self, device_id: str, now: float) -> bool:
        return self._hold_until.get(device_id, 0) > now

    def _hold(self, device_id: str) -> None:
        self._hold_until[device_id] = time.monotonic() + HOLD_S

    def _keep_recent_changes(self, fresh: data.Smarthome) -> None:
        now = time.monotonic()
        previous = {light.id: light for light in self.smarthome.lights}
        fresh.lights = [previous[light.id] if self._held(light.id, now) and light.id in previous else light
                        for light in fresh.lights]
        if fresh.ac and self._held(fresh.ac.id, now) and self.smarthome.ac:
            fresh.ac = self.smarthome.ac

    def show(self, fresh: data.Smarthome) -> None:
        self._keep_recent_changes(fresh)
        self.smarthome = fresh
        visible = self.page.visible
        present = set()
        for light in fresh.lights:
            card = self._lights.get(light.id)
            if card is None:
                card = self._lights[light.id] = LightCard(self, light)
            card.paint(self, light)
            present.add(light.id)
        for light_id in self._lights:
            visible[LIGHT_PREFIX + light_id] = light_id in present
        visible["ac"] = fresh.ac is not None
        if fresh.ac is not None:
            self.ac.paint(fresh.ac)
        empty = not fresh.lights and fresh.ac is None
        visible[SMARTHOME] = empty
        if empty:
            self.empty_text.set_label(fresh.error or (NO_DEVICES if fresh.has_account else NO_ACCOUNT))
            self.add_button.set_visible(not fresh.has_connections)
            self.open_button.set_visible(fresh.has_connections)

    def _light(self, light_id: str) -> data.Light | None:
        return next((light for light in self.smarthome.lights if light.id == light_id), None)

    def _send(self, device_id: str, action: str, value=None, refresh_on_error: bool = True) -> None:
        def after(error) -> None:
            if not error:
                return
            self.window.toast(error)
            if refresh_on_error:
                self.page.refresh()

        run_in_background(lambda: data.send_to_smarthome(device_id, action, value), after)

    def _repaint(self, light: data.Light) -> None:
        self._hold(light.id)
        self._lights[light.id].paint(self, light)

    def toggle_light(self, light_id: str) -> None:
        light = self._light(light_id)
        if light is None or self.page.editing:
            return
        light.on, light.reachable = not light.on, True
        self._repaint(light)

        def after(error) -> None:
            if error:
                self._hold_until.pop(light_id, None)
                self.window.toast(error)
                self.page.refresh()

        run_in_background(lambda: data.send_to_smarthome(light_id, "turn_on" if light.on else "turn_off"), after)

    def brightness_pending(self, light_id: str) -> bool:
        return bool(self._brightness_wait.get(light_id))

    def brightness_moved(self, light_id: str, scale: Gtk.Scale) -> None:
        card, light = self._lights.get(light_id), self._light(light_id)
        if card is None or light is None or card.painting or self.page.editing:
            return
        value = int(scale.get_value())
        light.brightness, light.on, light.reachable = value, True, True
        waiting = self._brightness_wait.get(light_id)
        if waiting:
            GLib.source_remove(waiting)
        self._brightness_wait[light_id] = GLib.timeout_add(BRIGHTNESS_DELAY_MS,
                                                          lambda: self._send_brightness(light_id, value))
        self._repaint(light)

    def _send_brightness(self, light_id: str, value: int) -> bool:
        self._brightness_wait.pop(light_id, None)
        self._send(light_id, "brightness", value)
        return GLib.SOURCE_REMOVE

    def choose_color(self, light_id: str, option: data.ColorOption) -> None:
        light = self._light(light_id)
        if light is None or self.page.editing:
            return
        light.on, light.reachable, light.color, light.color_name = True, True, option.swatch, option.label
        self._repaint(light)
        self._send(light_id, option.action, option.value)

    def switch_ac(self, on: bool) -> None:
        ac = self.smarthome.ac
        if ac is None:
            return
        ac.on = on
        self._hold(ac.id)
        self.ac.paint(ac)
        self._send(ac.id, "turn_on" if on else "turn_off", refresh_on_error=False)

    def step_temperature(self, step: int) -> None:
        ac = self.smarthome.ac
        if ac is None or ac.target is None:
            return
        target = max(ac.minimum, min(ac.maximum, round(ac.target) + step))
        if target == ac.target:
            return
        ac.target = target
        self._hold(ac.id)
        self.ac.paint(ac)
        if self._temperature_wait:
            GLib.source_remove(self._temperature_wait)
        self._temperature_wait = GLib.timeout_add(TEMPERATURE_DELAY_MS, lambda: self._send_temperature(ac.id, target))

    def _send_temperature(self, ac_id: str, target: float) -> bool:
        self._temperature_wait = 0
        self._send(ac_id, "temperature", target, refresh_on_error=False)
        return GLib.SOURCE_REMOVE

    def choose_mode(self, instance: str, value: str) -> None:
        ac = self.smarthome.ac
        if ac is None or self.page.editing:
            return
        mode = ac.mode_for(instance)
        if mode is None or mode.current == value:
            return
        mode.current = value
        if instance == data.AC_MODE:
            ac.mode = mode.current_name
        self._hold(ac.id)
        self.ac.paint(ac)
        self._send(ac.id, "mode", value)
