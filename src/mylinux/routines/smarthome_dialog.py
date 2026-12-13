from __future__ import annotations

import copy
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.routines import launch  # noqa: E402
from mylinux.routines.model import DEFAULT_AIR_RANGE, SmarthomeAction  # noqa: E402
from mylinux.smarthome.color_picker import ColorPicker  # noqa: E402
from mylinux.smarthome.providers.base import AIR_CONDITIONER, COLOR, LIGHT, THERMOSTAT, WHITE  # noqa: E402

ICONS = {LIGHT: "display-brightness-symbolic", AIR_CONDITIONER: "weather-snow-symbolic",
         THERMOSTAT: "temperature-symbolic", "TV": "video-display-symbolic"}
FALLBACK_ICON = "system-shutdown-symbolic"
NOT_LINKED = "Conecte a casa na página Casa do MyLinux para pôr luzes e ar nas rotinas."
DEFAULT_BRIGHTNESS = 50
DEFAULT_DEGREES = 23


def _read_devices(callback) -> None:
    try:
        registry = launch.smarthome_registry()
        if not registry.is_linked():
            GLib.idle_add(callback, [], NOT_LINKED)
            return
        data = registry.list()
        GLib.idle_add(callback, data.get("devices") or [], data.get("error"))
    except Exception as exc:
        GLib.idle_add(callback, [], str(exc))


def load_devices(callback) -> None:
    threading.Thread(target=_read_devices, args=(callback,), name="mylinux-routine-devices", daemon=True).start()


def mode_names(devices: list[dict]) -> dict[str, str]:
    return {option["id"]: option["name"] for device in devices for mode in device.get("modes") or []
            for option in mode.get("options") or []}


def _escape(text: str) -> str:
    return GLib.markup_escape_text(text)


def _flat_button(icon: str, tooltip: str, callback, sensitive: bool = True) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip, sensitive=sensitive)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: callback())
    return button


class SmarthomeGroup:
    def __init__(self, actions: list[SmarthomeAction]) -> None:
        self.actions = actions
        self._devices: list[dict] = []
        self._rows: list[Gtk.Widget] = []
        self._add = _flat_button("list-add-symbolic", "Acrescentar aparelho", lambda: self._edit(None), sensitive=False)
        self.group = Adw.PreferencesGroup(
            title="Luzes e ar",
            description="Ao começar, a casa deixa cada aparelho assim. Ao parar, volta como estava.",
            header_suffix=self._add,
        )
        self._status: Adw.ActionRow | None = Adw.ActionRow(title="Lendo os aparelhos da casa…")
        self._status.add_prefix(Adw.Spinner())
        self._fill()
        load_devices(self._loaded)

    def _loaded(self, devices: list[dict], error: str | None) -> bool:
        self._devices = devices
        self._status = None if devices else self._empty_status(error)
        self._add.set_sensitive(bool(devices))
        self._fill()
        return GLib.SOURCE_REMOVE

    @staticmethod
    def _empty_status(error: str | None) -> Adw.ActionRow:
        status = Adw.ActionRow(title="Sem os aparelhos agora", subtitle=_escape(error or "A casa não mandou nenhum aparelho."))
        status.set_subtitle_lines(3)
        status.add_prefix(Gtk.Image(icon_name="dialog-information-symbolic"))
        return status

    def _action_row(self, index: int, action: SmarthomeAction, names: dict[str, str]) -> Adw.ActionRow:
        row = Adw.ActionRow(title=_escape(action.name), subtitle=_escape(action.summary(names)))
        row.add_prefix(Gtk.Image(icon_name=ICONS.get(action.type, FALLBACK_ICON)))
        edit = _flat_button("document-edit-symbolic", "Editar", lambda: self._edit(index),
                            sensitive=self._device_for(action) is not None)
        row.add_suffix(edit)
        row.add_suffix(_flat_button("user-trash-symbolic", "Tirar", lambda: self._remove(index)))
        row.set_activatable_widget(edit)
        return row

    def _fill(self) -> None:
        for row in self._rows:
            self.group.remove(row)
        self._rows = []
        if self._status is not None:
            self._rows.append(self._status)
        elif not self.actions:
            self._rows.append(Adw.ActionRow(title="Nenhum ainda", subtitle="Acrescente luzes e o ar no + acima."))
        names = mode_names(self._devices)
        self._rows.extend(self._action_row(index, action, names) for index, action in enumerate(self.actions))
        for row in self._rows:
            self.group.add(row)

    def _device_for(self, action: SmarthomeAction) -> dict | None:
        return next((d for d in self._devices if d.get("id") == action.id), None) or next(
            (d for d in self._devices if d.get("name") == action.name), None)

    def _remove(self, index: int) -> None:
        del self.actions[index]
        self._fill()

    def _edit(self, index: int | None) -> None:
        used = {a.id for i, a in enumerate(self.actions) if i != index}
        free = [d for d in self._devices if d.get("id") not in used and d.get("reachable") is not False]
        action = copy.deepcopy(self.actions[index]) if index is not None else None
        device = self._device_for(action) if action else None
        if (action is not None and device is None) or (action is None and not free):
            return

        def done(changed: SmarthomeAction) -> None:
            if index is None:
                self.actions.append(changed)
            else:
                self.actions[index] = changed
            self._fill()

        SmarthomeActionDialog(action, [device] if device else free, done).present(self.group)


class SmarthomeActionDialog(Adw.Dialog):
    def __init__(self, action: SmarthomeAction | None, devices: list[dict], on_done) -> None:
        super().__init__(title="Aparelho na rotina" if action is None else action.name)
        self.set_content_width(560)
        self.set_content_height(720)
        self._devices = devices
        self._on_done = on_done
        self._action = action
        self._rows: list[Gtk.Widget] = []
        self._setting_rows: list[Gtk.Widget] = []

        cancel = Gtk.Button(label="Cancelar")
        cancel.connect("clicked", lambda *_: self.close())
        ok = Gtk.Button(label="Pronto")
        ok.add_css_class("suggested-action")
        ok.connect("clicked", lambda *_: self._done())
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        header.pack_start(cancel)
        header.pack_end(ok)

        page = Adw.PreferencesPage()
        if action is None:
            page.add(self._device_group(devices))
        self._group = Adw.PreferencesGroup(title="Quando a rotina começar")
        page.add(self._group)

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(page)
        self.set_child(view)
        self._build()

    def _device_group(self, devices: list[dict]) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup()
        self._device = Adw.ComboRow(title="Aparelho", model=Gtk.StringList.new([d.get("name", "") for d in devices]))
        self._device.connect("notify::selected", lambda *_: self._build())
        group.add(self._device)
        return group

    def _selected_device(self) -> dict | None:
        if not self._devices:
            return None
        if self._action is not None:
            return self._devices[0]
        return self._devices[min(self._device.get_selected(), len(self._devices) - 1)]

    def _starting_action(self, device: dict) -> SmarthomeAction:
        if self._action is not None and self._action.id == device.get("id"):
            return self._action
        return SmarthomeAction(id=device["id"], name=device.get("name", ""), type=device.get("type", ""))

    def _build(self) -> None:
        for row in self._rows:
            self._group.remove(row)
        self._rows = []
        self._setting_rows = []
        self._brightness = self._color_row = self._temperature = None
        self._color_choice: tuple[str, str] | None = None
        self._modes: dict[str, tuple[Adw.ComboRow, list[str]]] = {}
        device = self._selected_device()
        if device is None:
            return
        action = self._starting_action(device)
        capabilities = device.get("capabilities") or {}
        is_light = device.get("type") == LIGHT
        self._add(self._power_row(action, is_light))
        if capabilities.get("brightness"):
            self._add(self._brightness_row(action), setting=True)
        if capabilities.get("color") or capabilities.get("white"):
            self._add(self._color_setting_row(action, capabilities), setting=True)
        if capabilities.get("temperature"):
            self._add(self._temperature_row(action, device.get("temperature") or {}), setting=True)
        for mode in [] if is_light else device.get("modes") or []:
            self._add(self._mode_row(action, mode), setting=True)
        self._update_sensitivity()

    def _power_row(self, action: SmarthomeAction, is_light: bool) -> Adw.SwitchRow:
        self._power = Adw.SwitchRow(title="Acesa" if is_light else "Ligado", active=action.turn_on,
                                    subtitle="Apagada, o resto não muda" if is_light else "Desligado, o resto não muda")
        self._power.connect("notify::active", lambda *_: self._update_sensitivity())
        return self._power

    def _brightness_row(self, action: SmarthomeAction) -> Adw.ExpanderRow:
        chosen = action.brightness is not None
        self._brightness = Adw.ExpanderRow(title="Brilho", show_enable_switch=True, enable_expansion=chosen, expanded=chosen)
        level = Adw.ActionRow(title="Nível")
        self._scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 1, 100, 1)
        self._scale.set_value(action.brightness or DEFAULT_BRIGHTNESS)
        self._scale.set_hexpand(True)
        self._scale.set_size_request(260, -1)
        self._scale.set_draw_value(True)
        self._scale.set_value_pos(Gtk.PositionType.RIGHT)
        level.add_suffix(self._scale)
        self._brightness.add_row(level)
        return self._brightness

    def _color_setting_row(self, action: SmarthomeAction, capabilities: dict) -> Adw.ExpanderRow:
        self._color_choice = (COLOR, action.color) if action.color else (WHITE, action.white) if action.white else None
        chosen = self._color_choice is not None
        self._color_row = Adw.ExpanderRow(title="Cor", show_enable_switch=True, enable_expansion=chosen, expanded=chosen)
        picker = ColorPicker(self._color_picked, color=bool(capabilities.get("color")),
                             white=bool(capabilities.get("white")))
        if self._color_choice:
            picker.select(*self._color_choice)
        holder = Adw.PreferencesRow(activatable=False, focusable=False)
        holder.set_child(picker)
        self._color_row.add_row(holder)
        return self._color_row

    def _temperature_row(self, action: SmarthomeAction, limits: dict) -> Adw.ExpanderRow:
        low, high = limits.get("min", DEFAULT_AIR_RANGE[0]), limits.get("max", DEFAULT_AIR_RANGE[1])
        chosen = action.temperature is not None
        self._temperature = Adw.ExpanderRow(title="Temperatura", show_enable_switch=True,
                                            enable_expansion=chosen, expanded=chosen)
        self._degrees = Adw.SpinRow.new_with_range(low, high, 1)
        self._degrees.set_title("Graus (°C)")
        self._degrees.set_value(action.temperature if chosen else min(max(DEFAULT_DEGREES, low), high))
        self._temperature.add_row(self._degrees)
        return self._temperature

    def _mode_row(self, action: SmarthomeAction, mode: dict) -> Adw.ComboRow:
        options = mode.get("options") or []
        values = [""] + [option["id"] for option in options]
        labels = ["Não mudar"] + [option.get("name") or option["id"] for option in options]
        combo = Adw.ComboRow(title=mode.get("name") or "Modo", model=Gtk.StringList.new(labels))
        current = action.modes.get(mode["id"], "")
        combo.set_selected(values.index(current) if current in values else 0)
        self._modes[mode["id"]] = (combo, values)
        return combo

    def _add(self, row: Gtk.Widget, setting: bool = False) -> None:
        self._group.add(row)
        self._rows.append(row)
        if setting:
            self._setting_rows.append(row)

    def _update_sensitivity(self) -> None:
        on = self._power.get_active()
        for row in self._setting_rows:
            row.set_sensitive(on)

    def _color_picked(self, kind: str, value: str) -> None:
        self._color_choice = (kind, value)
        if self._color_row is not None:
            self._color_row.set_enable_expansion(True)

    def _apply_settings(self, action: SmarthomeAction) -> None:
        if self._brightness is not None and self._brightness.get_enable_expansion():
            action.brightness = int(self._scale.get_value())
        if self._color_row is not None and self._color_row.get_enable_expansion() and self._color_choice:
            kind, value = self._color_choice
            if kind == COLOR:
                action.color = value
            else:
                action.white = value
        if self._temperature is not None and self._temperature.get_enable_expansion():
            action.temperature = float(round(self._degrees.get_value()))
        for instance, (combo, values) in self._modes.items():
            value = values[combo.get_selected()] if combo.get_selected() < len(values) else ""
            if value:
                action.modes[instance] = value

    def _done(self) -> None:
        device = self._selected_device()
        self.close()
        if device is None:
            return
        action = SmarthomeAction(id=device["id"], name=device.get("name", ""), type=device.get("type", ""),
                                 turn_on=self._power.get_active())
        if action.turn_on:
            self._apply_settings(action)
        self._on_done(action)
