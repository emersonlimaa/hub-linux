from __future__ import annotations

import copy
import re
import shutil
import threading
import time
import urllib.parse
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

from mylinux.routines import launch, model, shortcut, smarthome_dialog  # noqa: E402
from mylinux.routines.model import COLORS, ICONS, PLACES, POWER, Item, Routine  # noqa: E402
from mylinux.shell.banner import ExtensionBanner  # noqa: E402
from mylinux.ui import add_css  # noqa: E402

CSS = """
.ml-routine-tile { border-radius: 10px; color: white; min-width: 38px; min-height: 38px; }
.ml-routine-tile.big { border-radius: 18px; min-width: 72px; min-height: 72px; }
.ml-routine-swatch { border-radius: 999px; min-width: 30px; min-height: 30px; padding: 0; }
.ml-routine-swatch:checked { box-shadow: inset 0 0 0 3px @window_bg_color; }
"""

PLACE_KEYS = list(PLACES)
POWER_KEYS = list(POWER)
ACTIVE_POLL_SECONDS = 3
CLAUDE_PANEL = "{scheme}://anthropic.claude-code/open"
ITEM_TITLES = {"app": "App", "sites": "Sites no navegador", "command": "Comando"}


def _rect(x: float, y: float, w: float, h: float) -> Graphene.Rect:
    rect = Graphene.Rect()
    rect.init(x, y, w, h)
    return rect


def _rounded(x: float, y: float, w: float, h: float, r: float) -> Gsk.RoundedRect:
    rounded = Gsk.RoundedRect()
    rounded.init_from_rect(_rect(x, y, w, h), max(0.0, min(r, w / 2, h / 2)))
    return rounded


def _escape(text: str) -> str:
    return GLib.markup_escape_text(text)


def _color_class(color: str) -> str:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = COLORS[4]
    key = color[1:].lower()
    add_css(f".ml-routine-color-{key} {{ background: linear-gradient(to bottom, shade({color}, 1.18), {color}); }}")
    return f"ml-routine-color-{key}"


def _flat_button(icon: str, tooltip: str, callback) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: callback())
    return button


def _menu_button(tooltip: str, entries: list[tuple[str, str]]) -> Gtk.MenuButton:
    menu = Gio.Menu()
    for label, action in entries:
        menu.append(label, action)
    button = Gtk.MenuButton(icon_name="list-add-symbolic", tooltip_text=tooltip, valign=Gtk.Align.CENTER, menu_model=menu)
    button.add_css_class("flat")
    return button


def _app_image(info, fallback: str) -> Gtk.Image:
    image = Gtk.Image(pixel_size=32)
    if info is not None and info.get_icon() is not None:
        image.set_from_gicon(info.get_icon())
    else:
        image.set_from_icon_name(fallback)
    return image


class RoutineTile(Gtk.CenterBox):
    def __init__(self, routine: Routine, big: bool = False) -> None:
        super().__init__(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.add_css_class("ml-routine-tile")
        if big:
            self.add_css_class("big")
        self._color_class = _color_class(routine.color)
        self.add_css_class(self._color_class)
        self.image = Gtk.Image(icon_name=routine.icon, pixel_size=36 if big else 20,
                               halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.set_center_widget(self.image)

    def show_icon(self, icon: str) -> None:
        self.image.set_from_icon_name(icon)

    def show_color(self, color: str) -> None:
        self.remove_css_class(self._color_class)
        self._color_class = _color_class(color)
        self.add_css_class(self._color_class)


def _monitors() -> list:
    try:
        from mylinux.mural.layout import read_monitors

        return read_monitors()
    except Exception:
        return []


def _primary(monitors: list):
    return next((m for m in monitors if m.primary), None)


def _primary_label(monitors: list) -> str:
    primary = _primary(monitors)
    return f"Principal ({primary.label})" if primary else "Principal"


def _place_text(item: Item, monitors: list) -> str:
    if not item.has_place():
        return PLACES[""][0]
    monitor = next((m for m in monitors if m.connector == item.monitor), None)
    if monitor is not None:
        where = monitor.label
    elif item.monitor:
        where = item.monitor
    else:
        where = _primary_label(monitors)
    return f"{where} · {PLACES[item.place][0]}"


def _hosts(urls: list[str]) -> str:
    return ", ".join(urllib.parse.urlparse(u).netloc or u for u in urls) or "Sem sites"


def render_symbol(widget: Gtk.Widget, icon_name: str, size: int = 256) -> bytes | None:
    try:
        theme = Gtk.IconTheme.get_for_display(widget.get_display())
        paintable = theme.lookup_icon(
            icon_name, None, size, 1, Gtk.TextDirection.NONE, Gtk.IconLookupFlags.FORCE_SYMBOLIC
        )
        white = Gdk.RGBA()
        white.parse("#ffffff")
        snapshot = Gtk.Snapshot()
        paintable.snapshot_symbolic(snapshot, size, size, [white])
        node = snapshot.to_node()
        native = widget.get_native()
        renderer = native.get_renderer() if native else None
        if node is None or renderer is None:
            return None
        texture = renderer.render_texture(node, _rect(0, 0, size, size))
        return texture.save_to_png_bytes().get_data()
    except Exception:
        return None


def _in_background(work, done) -> None:
    def run() -> None:
        result = work()
        GLib.idle_add(lambda: (done(result), GLib.SOURCE_REMOVE)[1])

    threading.Thread(target=run, daemon=True).start()


def _installed_and_screens() -> tuple[set[str], list[str]]:
    installed = {a.get_id() for a in Gio.AppInfo.get_all() if a.get_id()}
    monitors = sorted(_monitors(), key=lambda m: (not m.primary, m.x))
    return installed, [m.connector for m in monitors]


def _routines_fingerprint():
    state = launch.read_active()
    try:
        changed = model.FILE.stat().st_mtime
    except OSError:
        changed = 0
    return (state or {}).get("started"), changed


class RoutinesPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Rotinas", tag="routines")
        add_css(CSS)
        self._window = window
        self._rows: list[Gtk.Widget] = []
        self._active_rows: list[Gtk.Widget] = []
        self._fingerprint = None
        self._poll = 0
        self._devices: list[dict] = []
        self._template_rows: dict[str, Adw.ActionRow] = {}
        self._banner = ExtensionBanner()

        page = Adw.PreferencesPage()
        self._active_group = Adw.PreferencesGroup(title="Agora")
        self._list_group = self._routines_group()
        for group in (self._active_group, self._list_group, self._templates_group()):
            page.add(group)

        actions = Gio.SimpleActionGroup()
        new_action = Gio.SimpleAction.new("new", GLib.VariantType.new("s"))
        new_action.connect("activate", lambda _a, value: self._new(value.get_string()))
        actions.add_action(new_action)
        self.insert_action_group("routines", actions)

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.add_top_bar(self._banner.widget)
        content.set_content(page)
        self.set_child(content)

        self.connect("map", lambda *_: self._watch(True))
        self.connect("unmap", lambda *_: self._watch(False))
        self._refresh()
        smarthome_dialog.load_devices(self._devices_loaded)

    def _routines_group(self) -> Adw.PreferencesGroup:
        new_button = _menu_button("Nova rotina", [(name, f"routines.new('{key}')") for key, name in model.TEMPLATE_NAMES.items()])
        return Adw.PreferencesGroup(
            title="Suas rotinas",
            description="Começar abre tudo e põe cada janela no lugar. O atalho de cada rotina fica na grade "
            "de aplicativos: fixe na dock para começar de lá.",
            header_suffix=new_button,
        )

    def _templates_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Começar de um modelo",
            description="Vêm com os apps que você tem instalados e as telas que estão ligadas; dá para mudar tudo.",
        )
        installed, screens = _installed_and_screens()
        for key, name in model.TEMPLATE_NAMES.items():
            if not key:
                continue
            example = model.from_template(key, [], installed, screens)
            row = Adw.ActionRow(title=name, subtitle=_escape(launch.describe(example)))
            row.add_prefix(RoutineTile(example))
            create = Gtk.Button(label="Criar", valign=Gtk.Align.CENTER)
            create.connect("clicked", lambda _b, k=key: self._new(k))
            row.add_suffix(create)
            row.set_activatable_widget(create)
            self._template_rows[key] = row
            group.add(row)
        return group

    def _devices_loaded(self, devices: list[dict], _error: str | None) -> bool:
        self._devices = devices
        installed, screens = _installed_and_screens()
        for key, row in self._template_rows.items():
            example = model.from_template(key, [], installed, screens, devices)
            row.set_subtitle(_escape(launch.describe(example)))
        return GLib.SOURCE_REMOVE

    def _watch(self, on: bool) -> None:
        if self._poll:
            GLib.source_remove(self._poll)
            self._poll = 0
        if on:
            self._poll = GLib.timeout_add_seconds(ACTIVE_POLL_SECONDS, self._check_active)

    def _check_active(self) -> bool:
        if _routines_fingerprint() != self._fingerprint:
            self._refresh()
        return GLib.SOURCE_CONTINUE

    def _refresh(self) -> None:
        self._banner.refresh()
        state = launch.read_active()
        self._fingerprint = _routines_fingerprint()
        routines = model.load()
        self._refresh_active(state, routines)
        self._refresh_list(routines, (state or {}).get("routine"))

    def _stop_button(self) -> Gtk.Button:
        stop = Gtk.Button(label="Parar", valign=Gtk.Align.CENTER)
        stop.add_css_class("destructive-action")
        stop.connect("clicked", lambda *_: self._stop())
        return stop

    def _refresh_active(self, state: dict | None, routines: list[Routine]) -> None:
        for row in self._active_rows:
            self._active_group.remove(row)
        self._active_rows = []
        self._active_group.set_visible(state is not None)
        if state is None:
            return
        active_id = state.get("routine")
        since = time.strftime("%H:%M", time.localtime(state.get("started", time.time())))
        note = ("ao parar, o não perturbe e o perfil de energia voltam ao que eram" if state.get("restore")
                else "os apps continuam abertos ao parar")
        row = Adw.ActionRow(title=_escape(f"{state.get('name', active_id)} está ativa"), subtitle=f"Desde {since} · {note}")
        current = model.find(routines, active_id or "")
        if current is not None:
            row.add_prefix(RoutineTile(current))
        row.add_suffix(self._stop_button())
        self._active_group.add(row)
        self._active_rows.append(row)

    def _routine_row(self, routine: Routine, active_id: str | None) -> Adw.ActionRow:
        row = Adw.ActionRow(title=_escape(routine.name), subtitle=_escape(launch.describe(routine)))
        row.add_prefix(RoutineTile(routine))
        if routine.id == active_id:
            go = self._stop_button()
        else:
            go = Gtk.Button(label="Começar", valign=Gtk.Align.CENTER)
            go.add_css_class("suggested-action")
            go.connect("clicked", lambda *_: self._start(routine))
        edit = _flat_button("document-edit-symbolic", "Editar", lambda: self._edit(routine, False))
        row.add_suffix(go)
        row.add_suffix(edit)
        row.set_activatable_widget(edit)
        return row

    def _refresh_list(self, routines: list[Routine], active_id: str | None) -> None:
        for row in self._rows:
            self._list_group.remove(row)
        self._rows = [self._routine_row(routine, active_id) for routine in routines]
        if not routines:
            self._rows = [Adw.ActionRow(title="Nenhuma ainda", subtitle="Crie a partir de um modelo aqui embaixo ou no + acima.")]
        for row in self._rows:
            self._list_group.add(row)

    def _start(self, routine: Routine) -> None:
        def work() -> list[str]:
            try:
                return launch.start(routine)
            except Exception as exc:
                return [str(exc)]

        def done(problems: list[str]) -> None:
            self._refresh()
            self._window.toast(f"{routine.name}: {problems[0]}" if problems else f"{routine.name} começou")

        _in_background(work, done)

    def _stop(self) -> None:
        def done(name: str | None) -> None:
            self._refresh()
            if name:
                self._window.toast(f"{name} parou")

        _in_background(launch.stop, done)

    def _new(self, key: str) -> None:
        installed, screens = _installed_and_screens()
        self._edit(model.from_template(key, model.load(), installed, screens, self._devices), True)

    def _edit(self, routine: Routine, is_new: bool) -> None:
        RoutineDialog(routine, is_new, self._save, None if is_new else self._delete).present(self._window)

    def _save(self, routine: Routine) -> None:
        routines = model.load()
        index = next((i for i, r in enumerate(routines) if r.id == routine.id), None)
        if index is None:
            routines.append(routine)
        else:
            routines[index] = routine
        model.save(routines)
        try:
            shortcut.write(routine, render_symbol(self._window, routine.icon))
            shortcut.sync(routines)
        except OSError as exc:
            self._window.toast(f"Salvei, mas o atalho não: {exc}")
        self._refresh()
        self._window.toast(f"“{routine.name}” salva")

    def _remove_routine(self, routine: Routine) -> None:
        active = launch.read_active()
        if active and active.get("routine") == routine.id:
            launch.stop()
        model.save([r for r in model.load() if r.id != routine.id])
        shortcut.remove(routine.id)
        self._refresh()
        self._window.toast(f"“{routine.name}” apagada")

    def _delete(self, routine: Routine) -> None:
        dialog = Adw.AlertDialog(
            heading=f"Apagar “{routine.name}”?",
            body="A rotina e o atalho dela somem. Os apps não são desinstalados.",
        )
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("delete", "Apagar")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_dialog, response: str) -> None:
            if response == "delete":
                self._remove_routine(routine)

        dialog.connect("response", answered)
        dialog.present(self._window)


def _toggle_buttons(values, current: str, style, on_toggled) -> list[Gtk.ToggleButton]:
    buttons = []
    for value in values:
        button = Gtk.ToggleButton(active=value == current, tooltip_text=value)
        style(button, value)
        if buttons:
            button.set_group(buttons[0])
        button.connect("toggled", on_toggled, value)
        buttons.append(button)
    return buttons


def _dialog_header(dialog: Adw.Dialog, confirm_label: str, on_confirm) -> tuple[Adw.HeaderBar, Gtk.Button]:
    cancel = Gtk.Button(label="Cancelar")
    cancel.connect("clicked", lambda *_: dialog.close())
    confirm = Gtk.Button(label=confirm_label)
    confirm.add_css_class("suggested-action")
    confirm.connect("clicked", lambda *_: on_confirm())
    header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
    header.pack_start(cancel)
    header.pack_end(confirm)
    return header, confirm


def _set_content(dialog: Adw.Dialog, header: Adw.HeaderBar, page: Adw.PreferencesPage) -> None:
    view = Adw.ToolbarView()
    view.add_top_bar(header)
    view.set_content(page)
    dialog.set_child(view)


class RoutineDialog(Adw.Dialog):
    def __init__(self, routine: Routine, is_new: bool, on_save, on_delete) -> None:
        super().__init__(title="Nova rotina" if is_new else "Editar rotina")
        self.set_content_width(620)
        self.set_content_height(780)
        self._routine = copy.deepcopy(routine)
        self._on_save = on_save
        self._item_rows: list[Gtk.Widget] = []
        self._monitors = _monitors()
        header, self._save_button = _dialog_header(self, "Salvar", self._save)

        page = Adw.PreferencesPage()
        page.add(self._basics_group())
        page.add(self._looks_group())
        page.add(self._items_group())
        self._smarthome = smarthome_dialog.SmarthomeGroup(self._routine.smarthome)
        page.add(self._smarthome.group)
        page.add(self._extras_group())
        page.add(self._launcher_group())
        if on_delete is not None:
            page.add(self._delete_group(lambda: on_delete(routine)))

        actions = Gio.SimpleActionGroup()
        add_action = Gio.SimpleAction.new("add", GLib.VariantType.new("s"))
        add_action.connect("activate", lambda _a, value: self._edit_item(None, value.get_string()))
        actions.add_action(add_action)
        self.insert_action_group("routine", actions)

        _set_content(self, header, page)
        self._fill_items()
        self._validate()

    def _basics_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup()
        self._name = Adw.EntryRow(title="Nome", text=self._routine.name)
        self._name.connect("changed", lambda *_: self._validate())
        group.add(self._name)
        return group

    def _items_group(self) -> Adw.PreferencesGroup:
        add = _menu_button("Acrescentar", [(ITEM_TITLES[kind], f"routine.add('{kind}')") for kind in model.KINDS])
        self._items = Adw.PreferencesGroup(
            title="O que abre",
            description="Na ordem da lista. App que já está aberto não abre de novo: só vai para o lugar dele.",
            header_suffix=add,
        )
        return self._items

    def _extras_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Ao começar")
        self._dnd = Adw.SwitchRow(
            title="Não perturbe", subtitle="Os avisos não aparecem na tela até a rotina parar", active=self._routine.dnd
        )
        group.add(self._dnd)
        self._power = Adw.ComboRow(title="Perfil de energia", model=Gtk.StringList.new(list(POWER.values())))
        self._power.set_selected(POWER_KEYS.index(self._routine.power))
        if shutil.which("powerprofilesctl") is None:
            self._power.set_sensitive(False)
            self._power.set_subtitle("Este PC não tem perfis de energia (power-profiles-daemon)")
        else:
            self._power.set_subtitle("Volta ao que era quando a rotina parar")
        group.add(self._power)
        return group

    def _launcher_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup()
        self._shortcut = Adw.SwitchRow(
            title="Atalho na grade de aplicativos",
            subtitle="Para fixar na dock: um clique começa a rotina e o botão direito tem “Parar a rotina”",
            active=self._routine.shortcut,
        )
        group.add(self._shortcut)
        return group

    def _delete_group(self, on_delete) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup()
        delete = Adw.ButtonRow(title="Apagar rotina")
        delete.add_css_class("destructive-action")
        delete.connect("activated", lambda *_: (self.close(), on_delete()))
        group.add(delete)
        return group

    def _looks_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Ícone e cor")
        box = Gtk.Box(spacing=18)
        self._preview = RoutineTile(self._routine, big=True)
        box.append(self._preview)
        choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, hexpand=True)

        icons = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=7, min_children_per_line=7,
                            column_spacing=4, row_spacing=4, homogeneous=True)
        for button in _toggle_buttons(ICONS, self._routine.icon, self._style_icon_button, self._on_icon):
            icons.append(button)
        choices.append(icons)

        swatches = Gtk.Box(spacing=8)
        for button in _toggle_buttons(COLORS, self._routine.color, self._style_swatch, self._on_color):
            swatches.append(button)
        choices.append(swatches)
        box.append(choices)
        group.add(box)
        return group

    @staticmethod
    def _style_icon_button(button: Gtk.ToggleButton, icon: str) -> None:
        button.set_icon_name(icon)
        button.add_css_class("flat")

    @staticmethod
    def _style_swatch(button: Gtk.ToggleButton, color: str) -> None:
        button.add_css_class("ml-routine-swatch")
        button.add_css_class(_color_class(color))

    def _on_icon(self, button: Gtk.ToggleButton, icon: str) -> None:
        if button.get_active():
            self._routine.icon = icon
            self._preview.show_icon(icon)

    def _on_color(self, button: Gtk.ToggleButton, color: str) -> None:
        if button.get_active():
            self._routine.color = color
            self._preview.show_color(color)

    def _fill_items(self) -> None:
        for row in self._item_rows:
            self._items.remove(row)
        self._item_rows = [self._item_row(index, item) for index, item in enumerate(self._routine.items)]
        if not self._routine.items:
            self._item_rows = [Adw.ActionRow(title="Nada ainda", subtitle="Acrescente apps, sites ou comandos no + acima.")]
        for row in self._item_rows:
            self._items.add(row)
        self._validate()

    def _app_row(self, item: Item, place: str) -> Adw.ActionRow:
        name = launch.app_name(item.app) + (f" ({Path(item.open).name})" if item.open else "")
        extra = " · Claude junto" if item.then else ""
        row = Adw.ActionRow(title=_escape(name), subtitle=_escape(place + extra))
        row.add_prefix(_app_image(launch.desktop_info(item.app), "application-x-executable-symbolic"))
        return row

    def _sites_row(self, item: Item, place: str) -> Adw.ActionRow:
        browser = launch.app_name(item.browser) if item.browser else "Navegador padrão"
        if item.urls:
            title = _hosts(item.urls)
            how = "cada site como app" if item.as_app else "uma janela com abas"
        else:
            profiles = dict(launch.browser_profiles(item.browser or launch.default_browser_id()))
            title = f"Página inicial · {profiles.get(item.profile, item.profile)}" if item.profile else "Página inicial"
            how = "janela nova"
        row = Adw.ActionRow(title=_escape(title), subtitle=_escape(f"{browser}, {how} · {place}"))
        info = launch.desktop_info(item.browser) or launch.default_browser_info()
        row.add_prefix(_app_image(info, "web-browser-symbolic"))
        return row

    @staticmethod
    def _command_row(item: Item) -> Adw.ActionRow:
        row = Adw.ActionRow(title=_escape(item.command), subtitle="Comando")
        row.add_prefix(Gtk.Image(icon_name="utilities-terminal-symbolic", pixel_size=24))
        return row

    def _item_row(self, index: int, item: Item) -> Adw.ActionRow:
        place = _place_text(item, self._monitors)
        if item.kind == "app":
            row = self._app_row(item, place)
        elif item.kind == "sites":
            row = self._sites_row(item, place)
        else:
            row = self._command_row(item)
        row.set_title_lines(1)
        if index > 0:
            row.add_suffix(_flat_button("go-up-symbolic", "Subir", lambda: self._move_up(index)))
        edit = _flat_button("document-edit-symbolic", "Editar", lambda: self._edit_item(index, item.kind))
        row.add_suffix(edit)
        row.add_suffix(_flat_button("user-trash-symbolic", "Tirar", lambda: self._remove(index)))
        row.set_activatable_widget(edit)
        return row

    def _move_up(self, index: int) -> None:
        items = self._routine.items
        items[index - 1], items[index] = items[index], items[index - 1]
        self._fill_items()

    def _remove(self, index: int) -> None:
        del self._routine.items[index]
        self._fill_items()

    def _edit_item(self, index: int | None, kind: str) -> None:
        item = copy.deepcopy(self._routine.items[index]) if index is not None else Item(kind=kind)

        def done(changed: Item) -> None:
            if index is None:
                self._routine.items.append(changed)
            else:
                self._routine.items[index] = changed
            self._fill_items()

        ItemDialog(item, self._routine.color, self._monitors, index is None, done).present(self)

    def _validate(self) -> None:
        self._save_button.set_sensitive(bool(self._name.get_text().strip()))

    def _save(self) -> None:
        routine = self._routine
        routine.name = self._name.get_text().strip()
        routine.dnd = self._dnd.get_active()
        routine.power = POWER_KEYS[self._power.get_selected()]
        routine.shortcut = self._shortcut.get_active()
        routine.smarthome = self._smarthome.actions
        self.close()
        self._on_save(routine)


class PlacePreview(Gtk.Widget):
    def __init__(self, monitors: list, color: str) -> None:
        super().__init__(hexpand=True, height_request=150)
        self._monitors = monitors
        self._color = Gdk.RGBA()
        self._color.parse(color)
        self._color.alpha = 0.85
        self._monitor = ""
        self._place = ""

    def show(self, monitor: str, place: str) -> None:
        self._monitor, self._place = monitor, place
        self.queue_draw()

    def _target(self):
        target = next((m for m in self._monitors if m.connector == self._monitor), None)
        return target or next((m for m in self._monitors if m.primary), self._monitors[0])

    def _layout(self, width: int, height: int) -> tuple[float, float, float, float, float]:
        left = min(m.x for m in self._monitors)
        top = min(m.y for m in self._monitors)
        right = max(m.x + m.width for m in self._monitors)
        bottom = max(m.y + m.height for m in self._monitors)
        scale = min((width - 16) / (right - left), (height - 16) / (bottom - top))
        return left, top, scale, (width - (right - left) * scale) / 2, (height - (bottom - top) * scale) / 2

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        if not self._monitors or width <= 0:
            return
        left, top, scale, dx, dy = self._layout(width, height)
        target = self._target()
        rect = PLACES.get(self._place, ("", None))[1]
        fg = self.get_color()
        for monitor in self._monitors:
            x, y = dx + (monitor.x - left) * scale + 2, dy + (monitor.y - top) * scale + 2
            w, h = monitor.width * scale - 4, monitor.height * scale - 4
            highlighted = rect if monitor is target else None
            self._draw_monitor(snapshot, fg, (x, y, w, h), highlighted)
            self._draw_label(snapshot, fg, monitor, (x, y, w, h))

    def _draw_monitor(self, snapshot: Gtk.Snapshot, fg: Gdk.RGBA, box: tuple, place: list[float] | None) -> None:
        x, y, w, h = box
        shape = _rounded(x, y, w, h, 6)
        fill = Gdk.RGBA()
        fill.red, fill.green, fill.blue = fg.red, fg.green, fg.blue
        fill.alpha = 0.13 if place else 0.06
        snapshot.push_rounded_clip(shape)
        snapshot.append_color(fill, _rect(x, y, w, h))
        if place:
            rx, ry, rw, rh = place
            inner = _rounded(x + 5 + rx * (w - 10), y + 5 + ry * (h - 10), rw * (w - 10) - 2, rh * (h - 10) - 2, 4)
            snapshot.push_rounded_clip(inner)
            snapshot.append_color(self._color, inner.bounds)
            snapshot.pop()
        snapshot.pop()
        border = Gdk.RGBA()
        border.red, border.green, border.blue, border.alpha = fg.red, fg.green, fg.blue, 0.35
        snapshot.append_border(shape, [1] * 4, [border] * 4)

    def _draw_label(self, snapshot: Gtk.Snapshot, fg: Gdk.RGBA, monitor, box: tuple) -> None:
        x, y, w, h = box
        layout = self.create_pango_layout(("★ " if monitor.primary else "") + monitor.connector)
        font = Pango.FontDescription()
        font.set_size(int(8.5 * Pango.SCALE))
        layout.set_font_description(font)
        text_width, text_height = layout.get_pixel_size()
        point = Graphene.Point()
        point.init(x + (w - text_width) / 2, y + h - text_height - 6)
        snapshot.save()
        snapshot.translate(point)
        snapshot.append_layout(layout, fg)
        snapshot.restore()


class AppRow(Adw.ActionRow):
    def __init__(self, info) -> None:
        super().__init__(title=_escape(info.get_name()))
        image = Gtk.Image(pixel_size=32)
        if info.get_icon() is not None:
            image.set_from_gicon(info.get_icon())
        self.add_prefix(image)
        self.app_id = info.get_id()
        self.search_name = info.get_name().lower()


class ItemDialog(Adw.Dialog):
    def __init__(self, item: Item, color: str, monitors: list, is_new: bool, on_done) -> None:
        verb = "Acrescentar" if is_new else "Editar"
        super().__init__(title=f"{verb}: {ITEM_TITLES[item.kind].lower()}")
        self.set_content_width(560)
        self.set_content_height(720 if item.kind == "app" else 640)
        self._item = item
        self._on_done = on_done
        self._monitors = monitors
        self._ready = False
        header, self._ok = _dialog_header(self, "Pronto", self._done)

        page = Adw.PreferencesPage()
        if item.kind == "app":
            page.add(self._app_group())
            page.add(self._open_group())
        elif item.kind == "sites":
            page.add(self._sites_group())
        else:
            page.add(self._command_group())
        if item.kind != "command":
            page.add(self._place_group(color))

        _set_content(self, header, page)
        self._ready = True
        self._validate()

    def _app_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Qual app")
        self._search = Gtk.SearchEntry(placeholder_text="Procurar app", margin_bottom=8)
        self._search.connect("search-changed", lambda *_: self._apps.invalidate_filter())
        group.add(self._search)
        self._apps = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self._apps.add_css_class("boxed-list")
        self._apps.set_filter_func(self._filter_app)
        selected = None
        for info in sorted(launch.installed_apps(), key=lambda a: a.get_id() != self._item.app):
            row = AppRow(info)
            self._apps.append(row)
            if row.app_id == self._item.app:
                selected = row
        self._apps.connect("row-selected", lambda *_: self._validate())
        scroller = Gtk.ScrolledWindow(child=self._apps, min_content_height=300, max_content_height=380,
                                      propagate_natural_height=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        group.add(scroller)
        if selected is not None:
            self._apps.select_row(selected)
        return group

    def _open_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Abrir junto",
            description="Pastas do mesmo app abrem uma de cada vez, na ordem da lista.",
        )
        self._open = Adw.EntryRow(title="Pasta ou arquivo para abrir (opcional)", text=self._item.open)
        self._open.add_suffix(_flat_button("folder-open-symbolic", "Escolher a pasta", self._pick_folder))
        self._open.connect("changed", lambda *_: self._validate())
        group.add(self._open)
        self._claude = Adw.SwitchRow(
            title="Abrir o Claude junto",
            subtitle="O painel do Claude Code abre na janela da pasta, logo que ela aparece",
            active=bool(self._item.then),
        )
        group.add(self._claude)
        return group

    def _pick_folder(self) -> None:
        dialog = Gtk.FileDialog(title="Pasta para abrir")
        typed = self._open.get_text().strip()
        if typed:
            dialog.set_initial_folder(Gio.File.new_for_path(str(Path(typed).expanduser())))

        def chosen(source, result) -> None:
            try:
                folder = source.select_folder_finish(result)
            except GLib.Error:
                return
            if folder is not None and folder.get_path():
                self._open.set_text(folder.get_path())

        dialog.select_folder(self.get_root(), None, chosen)

    def _app_id(self) -> str:
        row = self._apps.get_selected_row()
        return row.app_id if row is not None else ""

    def _filter_app(self, row: AppRow) -> bool:
        text = self._search.get_text().strip().lower()
        return not text or text in row.search_name

    def _sites_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Quais sites",
            description="Um por linha, ex.: mail.google.com. Sem nenhum, abre a página inicial do perfil.",
        )
        self._browsers = launch.browsers()
        keys = [key for key, _name in self._browsers]
        self._browser = Adw.ComboRow(title="Navegador", model=Gtk.StringList.new([name for _key, name in self._browsers]))
        self._browser.set_selected(keys.index(self._item.browser) if self._item.browser in keys else 0)
        self._browser.connect("notify::selected", lambda *_: self._fill_profiles())
        group.add(self._browser)
        self._profile = Adw.ComboRow(title="Perfil", subtitle="A conta do navegador (só a família Chromium)")
        self._profile_keys: list[str] = []
        group.add(self._profile)
        self._as_app = Adw.SwitchRow(
            title="Cada site como app",
            subtitle="Uma janela por site, sem a barra do navegador (só Chrome, Chromium, Brave, Edge e Vivaldi)",
            active=self._item.as_app,
        )
        group.add(self._as_app)

        self._urls = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=8, bottom_margin=8,
                                  left_margin=10, right_margin=10, accepts_tab=False)
        self._urls.get_buffer().set_text("\n".join(self._item.urls))
        self._urls.get_buffer().connect("changed", lambda *_: self._validate())
        group.add(Gtk.Frame(child=Gtk.ScrolledWindow(child=self._urls, min_content_height=120,
                                                     hscrollbar_policy=Gtk.PolicyType.NEVER), margin_top=12))
        self._url_error = Gtk.Label(xalign=0, wrap=True, margin_top=6)
        self._url_error.add_css_class("error")
        self._url_error.add_css_class("caption")
        group.add(self._url_error)
        self._fill_profiles(self._item.profile)
        return group

    def _selected_profile(self) -> str:
        return self._profile_keys[self._profile.get_selected()] if self._profile_keys else ""

    def _fill_profiles(self, wanted: str | None = None) -> None:
        current = wanted if wanted is not None else self._selected_profile()
        profiles = launch.browser_profiles(self._effective_browser())
        self._profile_keys = [""] + [directory for directory, _name in profiles]
        self._profile.set_model(Gtk.StringList.new(["O de sempre"] + [name for _directory, name in profiles]))
        self._profile.set_selected(self._profile_keys.index(current) if current in self._profile_keys else 0)
        self._profile.set_sensitive(bool(profiles))
        self._validate()

    def _browser_id(self) -> str:
        return self._browsers[self._browser.get_selected()][0]

    def _effective_browser(self) -> str:
        return self._browser_id() or launch.default_browser_id()

    def _url_text(self) -> str:
        buffer = self._urls.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)

    def _command_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Comando",
            description="Roda no terminal sem janela. Ex.: steam steam://rungameid/570 · nautilus ~/Projetos · "
            "pactl set-sink-volume @DEFAULT_SINK@ 40%",
        )
        self._command = Adw.EntryRow(title="Comando", text=self._item.command)
        self._command.connect("changed", lambda *_: self._validate())
        group.add(self._command)
        return group

    def _place_group(self, color: str) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Onde a janela fica",
            description="Precisa da extensão do MyLinux. A janela que demora a abrir é esperada até um minuto.",
        )
        self._monitor_keys = [""] + [m.connector for m in self._monitors]
        labels = [_primary_label(self._monitors)] + [m.label for m in self._monitors]
        self._monitor = Adw.ComboRow(title="Monitor", model=Gtk.StringList.new(labels))
        self._monitor.set_selected(self._monitor_keys.index(self._item.monitor) if self._item.monitor in self._monitor_keys else 0)
        self._monitor.connect("notify::selected", lambda *_: self._update_preview())
        group.add(self._monitor)
        self._place = Adw.ComboRow(title="Pedaço da tela", model=Gtk.StringList.new([label for label, _r in PLACES.values()]))
        self._place.set_selected(PLACE_KEYS.index(self._item.place))
        self._place.connect("notify::selected", lambda *_: self._update_preview())
        group.add(self._place)
        self._preview = PlacePreview(self._monitors, color)
        self._preview.set_margin_top(12)
        group.add(self._preview)
        self._update_preview()
        return group

    def _update_preview(self) -> None:
        place = PLACE_KEYS[self._place.get_selected()]
        self._monitor.set_sensitive(bool(place))
        self._preview.show(self._monitor_keys[self._monitor.get_selected()], place)

    def _app_is_valid(self) -> bool:
        app = self._app_id().lower()
        self._claude.set_visible("cursor" in app or "code" in app)
        return self._apps.get_selected_row() is not None

    def _sites_are_valid(self) -> bool:
        try:
            urls = model.parse_urls(self._url_text())
        except ValueError as exc:
            self._url_error.set_label(str(exc).capitalize())
            return False
        self._as_app.set_sensitive(bool(urls) and launch.is_chromium(self._effective_browser()))
        self._url_error.set_label("")
        return True

    def _validate(self) -> None:
        if not self._ready:
            return
        if self._item.kind == "app":
            ok = self._app_is_valid()
        elif self._item.kind == "sites":
            ok = self._sites_are_valid()
        else:
            ok = bool(self._command.get_text().strip())
        self._ok.set_sensitive(ok)

    def _claude_then(self, app: str) -> str:
        if not (self._claude.get_visible() and self._claude.get_active()):
            return ""
        scheme = "cursor" if "cursor" in app.lower() else "vscode"
        return self._item.then if self._item.then.startswith(scheme) else CLAUDE_PANEL.format(scheme=scheme)

    def _done(self) -> None:
        item = self._item
        if item.kind == "app":
            item.app = self._app_id()
            item.open = self._open.get_text().strip()
            item.then = self._claude_then(item.app)
        elif item.kind == "sites":
            item.urls = model.parse_urls(self._url_text())
            item.browser = self._browser_id()
            item.profile = self._selected_profile()
            item.as_app = self._as_app.get_active() and self._as_app.get_sensitive()
        else:
            item.command = self._command.get_text().strip()
        if item.kind != "command":
            item.place = PLACE_KEYS[self._place.get_selected()]
            item.monitor = self._monitor_keys[self._monitor.get_selected()] if item.place else ""
        self.close()
        self._on_done(item)
