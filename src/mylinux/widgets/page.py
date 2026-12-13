from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from mylinux import shell
from mylinux.mural.config import Config as MuralConfig
from mylinux.mural.layout import Monitor, read_monitors
from mylinux.shell.banner import ExtensionBanner
from mylinux.ui import add_css
from mylinux.widgets import model, shapes, todo
from mylinux.widgets.deskmap import MARGIN, DesktopMap, monitor_name

CSS = """
.ml-widget-map { padding: 10px; border-radius: 14px; }
.ml-note-text { min-height: 90px; padding: 8px; }
.ml-quick button { min-width: 30px; min-height: 26px; padding: 0; }
"""

QUICK = {
    (0, 0): "↖", (0, 1): "↑", (0, 2): "↗",
    (1, 0): "←", (1, 1): "•", (1, 2): "→",
    (2, 0): "↙", (2, 1): "↓", (2, 2): "↘",
}
HINT = (
    "Arraste um widget para mudar de lugar: ele gruda nas bordas e no centro. Dois cliques numa tela mostram só ela."
)
EMPTY_HINT = "Nenhum widget ainda: clique no + no alto, à direita, para adicionar o primeiro."
ALL_SCREENS = "all"
TODO_EVENTS = (
    Gio.FileMonitorEvent.CHANGES_DONE_HINT,
    Gio.FileMonitorEvent.CREATED,
    Gio.FileMonitorEvent.DELETED,
)
TYPING_DELAY_MS = 500
SPIN_DELAY_MS = 300
SIZES_AFTER_SAVE_MS = 400


class WidgetsPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Widgets", tag="widgets")
        add_css(CSS)
        self._window = window
        self._widgets = model.load()
        self._sizes: dict[str, tuple[int, int]] = {}
        self._selected: str | None = self._widgets[0].id if self._widgets else None
        self._monitors: list[Monitor] = []
        self._options_group: Adw.PreferencesGroup | None = None
        self._rows: list[Gtk.Widget] = []
        self._save_pending: int | None = None

        self._banner = ExtensionBanner()
        self._map = DesktopMap(self._select, self._move, self._show_hint, self._focus_from_map)
        self._tabs = Adw.ToggleGroup()
        self._tabs.connect("notify::active-name", self._tab_changed)

        body = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=28, margin_top=24, margin_bottom=32, margin_start=12,
            margin_end=12,
        )
        body.append(Adw.Clamp(maximum_size=1200, tightening_threshold=900, child=self._map_area()))
        body.append(Adw.Clamp(maximum_size=640, child=self._settings_groups()))
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=body)

        content = Adw.ToolbarView()
        content.add_top_bar(self._header())
        content.add_top_bar(self._banner.widget)
        content.set_content(scroller)
        self.set_child(content)

        self._load_monitors()
        self._refresh(fetch_sizes=True)

        self._store = shell.settings()
        self._store.connect("changed::widgets", self._external_change)
        self._todo_monitor = Gio.File.new_for_path(str(todo.TODO_FILE)).monitor_file(Gio.FileMonitorFlags.NONE, None)
        self._todo_monitor.connect("changed", self._todo_changed)
        self._todo_seen = todo.load()

    def _header(self) -> Adw.HeaderBar:
        add_menu = Gio.Menu()
        for widget_type, title in model.TYPES.items():
            add_menu.append(title, f"widgets.add::{widget_type}")
        header = Adw.HeaderBar()
        add_button = Gtk.MenuButton(icon_name="list-add-symbolic", menu_model=add_menu, tooltip_text="Adicionar widget")
        header.pack_end(add_button)

        actions = Gio.SimpleActionGroup()
        add_action = Gio.SimpleAction.new("add", GLib.VariantType.new("s"))
        add_action.connect("activate", lambda _a, widget_type: self._add(widget_type.get_string()))
        actions.add_action(add_action)
        self.insert_action_group("widgets", actions)
        return header

    def _quick_positions(self) -> Gtk.Box:
        self._quick = Gtk.Grid(column_spacing=2, row_spacing=2, valign=Gtk.Align.START, css_classes=["ml-quick"])
        for (row, col), arrow in QUICK.items():
            button = Gtk.Button(label=arrow, tooltip_text=f"Levar o widget para {model.REGIONS[row][col]}")
            button.add_css_class("flat")
            button.connect("clicked", lambda *_a, r=row, c=col: self._to_anchor(r, c))
            self._quick.attach(button, col, row, 1, 1)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.START)
        box.append(Gtk.Label(label="Posição rápida", css_classes=["caption", "dim-label"]))
        box.append(self._quick)
        return box

    def _map_area(self) -> Gtk.Box:
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True, valign=Gtk.Align.CENTER)
        titles.append(Gtk.Label(label="Área de trabalho", xalign=0, css_classes=["title-4"]))
        self._empty_hint = Gtk.Label(label=EMPTY_HINT, xalign=0, wrap=True, css_classes=["dim-label"])
        titles.append(self._empty_hint)
        heading = Gtk.Box(spacing=12)
        heading.append(titles)
        heading.append(self._tabs)

        frame = Gtk.Frame(child=self._map)
        frame.add_css_class("ml-widget-map")
        self._hint = Gtk.Label(
            label=HINT, xalign=0, wrap=True, hexpand=True, valign=Gtk.Align.START, css_classes=["dim-label"]
        )
        below = Gtk.Box(spacing=16)
        below.append(self._hint)
        below.append(self._quick_positions())

        area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        area.append(heading)
        area.append(frame)
        area.append(below)
        return area

    def _settings_groups(self) -> Gtk.Box:
        self._groups = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        lock_group = Adw.PreferencesGroup()
        locked = Adw.SwitchRow(
            title="Travar no lugar",
            subtitle="Desligado, dá para arrastar os widgets na própria área de trabalho",
            active=bool(model.load_prefs().get("locked")),
        )
        locked.connect("notify::active", lambda row, _p: self._set_locked(row.get_active()))
        lock_group.add(locked)
        self._groups.append(lock_group)
        self._list_group = Adw.PreferencesGroup(title="Widgets")
        self._groups.append(self._list_group)
        return self._groups

    def _load_monitors(self) -> None:
        try:
            self._monitors = read_monitors()
        except Exception as exc:
            self._window.toast(f"Não consegui ler as telas: {exc}")
        self._tabs.add(Adw.Toggle(name=ALL_SCREENS, label="Todas as telas"))
        for monitor in self._monitors:
            label = ("★ " if monitor.primary else "") + monitor_name(monitor)
            self._tabs.add(Adw.Toggle(name=monitor.connector, label=label))
        self._tabs.set_active_name(ALL_SCREENS)
        self._tabs.set_visible(len(self._monitors) > 1)
        self._map.set_monitors(self._monitors, MuralConfig.load().wallpapers)

    def _current(self) -> model.Widget | None:
        return next((w for w in self._widgets if w.id == self._selected), None)

    def _refresh(self, fetch_sizes: bool = False) -> None:
        if fetch_sizes:
            self._sizes = model.live_sizes()
        self._map.set_widgets(self._widgets, self._sizes, self._selected)
        self._fill_list()
        self._fill_options()
        self._show_hint(None)
        self._quick.set_sensitive(self._current() is not None)

    def _monitor_of(self, widget: model.Widget) -> Monitor | None:
        return next((m for m in self._monitors if m.connector == widget.monitor), None) or next(
            (m for m in self._monitors if m.primary), self._monitors[0] if self._monitors else None
        )

    def _where(self, widget: model.Widget) -> str:
        monitor = self._monitor_of(widget)
        if monitor is None:
            return widget.monitor
        width, height = model.size_of(widget, self._sizes)
        x, y = model.clamp(widget.x, widget.y, width, height, monitor.width, monitor.height)
        return f"{monitor_name(monitor)}, {model.region(x, y, width, height, monitor.width, monitor.height)}"

    def _show_hint(self, text: str | None) -> None:
        if text is None:
            current = self._current()
            text = f"{current.title}: {self._where(current)}. {HINT}" if current else HINT
        self._hint.set_label(text)

    def _tab_changed(self, tabs, _pspec) -> None:
        name = tabs.get_active_name()
        self._map.set_focus(None if name in (None, ALL_SCREENS) else name)

    def _focus_from_map(self, connector: str | None) -> None:
        self._tabs.set_active_name(connector or ALL_SCREENS)

    def _to_anchor(self, row: int, col: int) -> None:
        widget = self._current()
        monitor = self._monitor_of(widget) if widget else None
        if widget is None or monitor is None:
            return
        width, height = model.size_of(widget, self._sizes)
        widget.monitor = monitor.connector
        widget.x, widget.y = model.anchor(row, col, width, height, monitor.width, monitor.height, MARGIN)
        self._save()
        self._refresh()

    def _fill_list(self) -> None:
        for row in self._rows:
            self._list_group.remove(row)
        self._rows = []
        self._empty_hint.set_visible(not self._widgets)

        if not self._widgets:
            empty = Adw.ActionRow(title="Nenhum widget ainda", subtitle="Use o + no alto para adicionar.")
            self._list_group.add(empty)
            self._rows.append(empty)
            return

        for widget in self._widgets:
            row = Adw.ActionRow(
                title=widget.title,
                subtitle=f"{self._where(widget)} · {model.STYLES.get(widget.style, widget.style)}",
                activatable=True,
            )
            row.add_prefix(Gtk.Image(icon_name=model.ICONS[widget.type]))
            if widget.id == self._selected:
                row.add_suffix(Gtk.Image(icon_name="object-select-symbolic"))
            row.connect("activated", lambda _r, wid=widget.id: self._select(wid))
            self._list_group.add(row)
            self._rows.append(row)

    def _set_locked(self, locked: bool) -> None:
        model.save_prefs({**model.load_prefs(), "locked": locked})

    def _save(self, delay_ms: int = 0) -> None:
        if self._save_pending is not None:
            GLib.source_remove(self._save_pending)
            self._save_pending = None

        def write() -> bool:
            self._save_pending = None
            model.save(self._widgets)
            GLib.timeout_add(SIZES_AFTER_SAVE_MS, self._update_sizes)
            return GLib.SOURCE_REMOVE

        if delay_ms:
            self._save_pending = GLib.timeout_add(delay_ms, write)
        else:
            write()

    def _apply_external_place(self, raw) -> bool:
        widget = next((w for w in self._widgets if isinstance(raw, dict) and w.id == raw.get("id")), None)
        if widget is None:
            return False
        place = (str(raw.get("monitor", widget.monitor)), int(raw.get("x", widget.x)), int(raw.get("y", widget.y)))
        if place == (widget.monitor, widget.x, widget.y):
            return False
        widget.monitor, widget.x, widget.y = place
        return True

    def _external_change(self, *_args) -> None:
        moved = [self._apply_external_place(raw) for raw in shell.read_json("widgets", [])]
        if any(moved):
            self._map.set_widgets(self._widgets, self._sizes, self._selected)
            self._fill_list()
            self._show_hint(None)

    def _todo_changed(self, _monitor, _file, _other, event) -> None:
        if event not in TODO_EVENTS:
            return
        items = todo.load()
        if items == self._todo_seen:
            return
        self._todo_seen = items
        current = self._current()
        if current is not None and current.type == "todo":
            self._fill_options()

    def _update_sizes(self) -> bool:
        self._sizes = model.live_sizes()
        self._map.set_widgets(self._widgets, self._sizes, self._selected)
        return GLib.SOURCE_REMOVE

    def _add(self, widget_type: str) -> None:
        primary = next((m for m in self._monitors if m.primary), self._monitors[0] if self._monitors else None)
        widget = model.new(widget_type, primary.connector if primary else "", len(self._widgets))
        self._widgets.append(widget)
        self._selected = widget.id
        self._save()
        self._banner.refresh()
        self._refresh()

    def _select(self, widget_id: str) -> None:
        self._selected = widget_id
        self._refresh()

    def _move(self, widget_id: str, connector: str, x: int, y: int) -> None:
        widget = next(w for w in self._widgets if w.id == widget_id)
        widget.monitor, widget.x, widget.y = connector, x, y
        self._selected = widget_id
        self._save()
        self._refresh()

    def _delete(self, widget: model.Widget) -> None:
        if widget.type == "photo":
            shapes.forget(widget.id)
        self._widgets = [w for w in self._widgets if w.id != widget.id]
        self._selected = self._widgets[0].id if self._widgets else None
        self._save()
        self._refresh()
        self._window.toast(f"{widget.title} removido")

    def _fill_options(self) -> None:
        if self._options_group is not None:
            self._groups.remove(self._options_group)
            self._options_group = None

        widget = self._current()
        if widget is None:
            return

        group = Adw.PreferencesGroup(title=f"Opções: {widget.title}")
        self._options_group = group
        self._common_options(group, widget)
        getattr(self, f"_options_{widget.type}")(group, widget)

        delete = Adw.ButtonRow(title="Remover widget")
        delete.add_css_class("destructive-action")
        delete.connect("activated", lambda *_: self._delete(widget))
        group.add(delete)

        self._groups.append(group)

    def _common_options(self, group: Adw.PreferencesGroup, widget: model.Widget) -> None:
        style_keys = list(model.STYLES)
        style = Adw.ComboRow(title="Estilo", model=Gtk.StringList.new(list(model.STYLES.values())))
        style.set_selected(style_keys.index(widget.style) if widget.style in style_keys else 0)
        style.connect("notify::selected", lambda row, _p: self._set(widget, "style", style_keys[row.get_selected()]))
        group.add(style)

        size = Adw.SpinRow.new_with_range(50, 250, 10)
        size.set_title("Tamanho (%)")
        size.set_value(round(widget.scale * 100))
        size.connect(
            "notify::value", lambda row, _p: self._set(widget, "scale", row.get_value() / 100, delay=SPIN_DELAY_MS)
        )
        group.add(size)

        connectors = [m.connector for m in self._monitors]
        if not connectors:
            return
        monitor_row = Adw.ComboRow(title="Tela", model=Gtk.StringList.new([m.label for m in self._monitors]))
        monitor_row.set_selected(connectors.index(widget.monitor) if widget.monitor in connectors else 0)
        monitor_row.connect(
            "notify::selected", lambda row, _p: self._change_monitor(widget, connectors[row.get_selected()])
        )
        group.add(monitor_row)

    def _set(self, widget: model.Widget, name: str, value, delay: int = 0, option: bool = False) -> None:
        if option:
            widget.options[name] = value
        else:
            setattr(widget, name, value)
        self._save(delay)
        if name == "style":
            self._fill_list()

    def _change_monitor(self, widget: model.Widget, connector: str) -> None:
        old = self._monitor_of(widget)
        new = next((m for m in self._monitors if m.connector == connector), None)
        if old is None or new is None or old.connector == new.connector:
            return
        width, height = model.size_of(widget, self._sizes)
        x, y = model.clamp(widget.x, widget.y, width, height, old.width, old.height)
        fx = x / max(1, old.width - width)
        fy = y / max(1, old.height - height)
        widget.monitor = new.connector
        widget.x, widget.y = model.clamp(
            round(fx * (new.width - width)), round(fy * (new.height - height)), width, height, new.width, new.height
        )
        self._save()
        self._map.set_widgets(self._widgets, self._sizes, self._selected)
        self._fill_list()
        self._show_hint(None)

    def _switch(self, group, widget, key: str, title: str, subtitle: str = "") -> None:
        row = Adw.SwitchRow(title=title, subtitle=subtitle, active=bool(widget.options.get(key)))
        row.connect("notify::active", lambda r, _p: self._set(widget, key, r.get_active(), option=True))
        group.add(row)

    def _combo(self, group, widget, key: str, title: str, choices: dict, rebuild: bool = False) -> None:
        keys = list(choices)
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new(list(choices.values())))
        current = widget.options.get(key, keys[0])
        row.set_selected(keys.index(current) if current in keys else 0)

        def changed(r, _p) -> None:
            self._set(widget, key, keys[r.get_selected()], option=True)
            if rebuild:
                GLib.idle_add(self._fill_options)

        row.connect("notify::selected", changed)
        group.add(row)

    def _spin(
        self, group, widget, key: str, title: str, low: float, high: float, step: float = 1, digits: int = 0
    ) -> None:
        row = Adw.SpinRow.new_with_range(low, high, step)
        row.set_title(title)
        row.set_digits(digits)
        row.set_value(float(widget.options.get(key, low)))

        def changed(r, _p) -> None:
            value = r.get_value() if digits else int(r.get_value())
            self._set(widget, key, value, delay=SPIN_DELAY_MS, option=True)

        row.connect("notify::value", changed)
        group.add(row)

    def _text_editor(self, group, widget, margin_bottom: int) -> None:
        buffer = Gtk.TextBuffer(text=widget.options.get("text", ""))

        def changed(b) -> None:
            text = b.get_text(b.get_start_iter(), b.get_end_iter(), False)
            self._set(widget, "text", text, delay=TYPING_DELAY_MS, option=True)

        buffer.connect("changed", changed)
        view = Gtk.TextView(buffer=buffer, wrap_mode=Gtk.WrapMode.WORD_CHAR)
        view.add_css_class("ml-note-text")
        group.add(Gtk.Frame(child=view, margin_top=6, margin_bottom=margin_bottom))

    def _title_entry(self, group, widget, default: str) -> None:
        title = Adw.EntryRow(title="Título", text=widget.options.get("title", default))
        title.connect("changed", lambda r: self._set(widget, "title", r.get_text(), delay=TYPING_DELAY_MS, option=True))
        group.add(title)

    def _options_clock(self, group, widget) -> None:
        self._combo(group, widget, "look", "Visual", model.CLOCK_LOOKS, rebuild=True)
        look = widget.options.get("look", model.DIGITAL)
        if look == model.COOKIE:
            self._spin(group, widget, "sides", "Ondas da borda", 4, 16)
            self._combo(group, widget, "marks", "Marcas das horas", model.CLOCK_MARKS)
            self._switch(group, widget, "seconds", "Ponteiro dos segundos")
        else:
            self._switch(group, widget, "seconds", "Mostrar os segundos")
        if look != model.DAILY:
            self._switch(group, widget, "date", "Mostrar a data")

    def _options_worldclock(self, group, widget) -> None:
        zones = widget.options.setdefault("zones", [])
        for index, zone in enumerate(zones):
            row = Adw.ActionRow(title=zone.get("label") or zone.get("tz", ""), subtitle=zone.get("tz", ""))
            remove = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Remover")
            remove.add_css_class("flat")
            remove.connect("clicked", lambda *_a, i=index: self._remove_zone(widget, i))
            row.add_suffix(remove)
            group.add(row)
        search = Adw.EntryRow(title="Adicionar cidade", show_apply_button=True)
        search.connect("apply", lambda r: self._add_zone(widget, r))
        group.add(search)

    def _remove_zone(self, widget, index: int) -> None:
        zones = widget.options.get("zones", [])
        if 0 <= index < len(zones):
            zones.pop(index)
            self._save()
            self._fill_options()

    def _add_zone(self, widget, entry: Adw.EntryRow) -> None:
        name = entry.get_text().strip()
        if not name:
            return
        entry.set_title("procurando…")

        def work() -> None:
            try:
                places, error = model.geocode(name), None
            except Exception as exc:
                places, error = [], exc
            GLib.idle_add(done, places, error)

        def done(places, error) -> bool:
            place = next((p for p in places if p.get("timezone")), None)
            if place is None:
                entry.set_title("não achei essa cidade" if error is None else "sem conexão")
                return GLib.SOURCE_REMOVE
            widget.options.setdefault("zones", []).append({"tz": place["timezone"], "label": place["city"]})
            self._save()
            self._fill_options()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _options_todo(self, group, widget) -> None:
        self._title_entry(group, widget, "Tarefas")
        self._switch(group, widget, "hideDone", "Esconder as feitas")
        self._spin(group, widget, "limit", "Quantas mostrar", 1, 20)

        items = todo.load()
        self._todo_seen = items
        for item in items:
            group.add(self._todo_row(item))
        new = Adw.EntryRow(title="Nova tarefa", show_apply_button=True)
        new.connect("apply", lambda r: self._todo_edit(todo.add, r.get_text(), refresh=True))
        group.add(new)
        if any(item["done"] for item in items):
            clear = Adw.ButtonRow(title="Apagar as feitas")
            clear.connect("activated", lambda *_: self._todo_edit(lambda _x: todo.clear_done(), None, refresh=True))
            group.add(clear)

    def _todo_row(self, item: dict) -> Adw.ActionRow:
        row = Adw.ActionRow(title=GLib.markup_escape_text(item["text"]))
        check = Gtk.CheckButton(active=item["done"], valign=Gtk.Align.CENTER)
        check.connect("toggled", lambda _c: self._todo_edit(todo.toggle, item["id"]))
        row.add_prefix(check)
        row.set_activatable_widget(check)
        remove = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Remover")
        remove.add_css_class("flat")
        remove.connect("clicked", lambda *_a: self._todo_edit(todo.remove, item["id"], refresh=True))
        row.add_suffix(remove)
        return row

    def _todo_edit(self, action, argument, refresh: bool = False) -> None:
        self._todo_seen = action(argument)
        if refresh:
            GLib.idle_add(self._fill_options)

    def _options_timer(self, group, widget) -> None:
        self._combo(group, widget, "mode", "Tipo", model.TIMER_MODES, rebuild=True)
        mode = widget.options.get("mode", model.FOCUS)
        if mode == model.FOCUS:
            self._spin(group, widget, "focus", "Foco (minutos)", 1, 180)
            self._spin(group, widget, "pause", "Pausa (minutos)", 1, 60)
            self._spin(group, widget, "longPause", "Pausa longa (minutos)", 1, 90)
            self._spin(group, widget, "cycles", "Focos até a pausa longa", 1, 12)
        elif mode == model.COUNTDOWN:
            self._spin(group, widget, "countdown", "Minutos", 1, 600)

    def _options_media(self, group, widget) -> None:
        self._switch(
            group, widget, "volume", "Controle de volume",
            "Do programa que está tocando (Chrome, Spotify…); sem ele, o geral",
        )
        self._switch(
            group, widget, "others", "Mostrar os outros que estão tocando",
            "Clique num deles para ele ficar em destaque",
        )
        self._switch(
            group, widget, "lyrics", "Letra sincronizada", "Da lrclib.net, quando a música tem; precisa de internet"
        )

    def _options_user(self, group, widget) -> None:
        group.add(
            Adw.ActionRow(
                title="Foto e nome",
                subtitle="Vêm da sua conta: Configurações → Sistema → Usuários",
            )
        )

    def _options_text(self, group, widget) -> None:
        self._text_editor(group, widget, margin_bottom=6)
        self._spin(group, widget, "size", "Tamanho da letra", 1, 10, 0.5, 1)
        self._combo(group, widget, "align", "Alinhamento", model.TEXT_ALIGN)
        self._combo(group, widget, "weight", "Peso", model.TEXT_WEIGHT)
        self._switch(group, widget, "accent", "Na cor de destaque")

    def _options_calendar(self, group, widget) -> None:
        pass

    def _options_system(self, group, widget) -> None:
        self._combo(group, widget, "look", "Visual", model.SYSTEM_LOOKS)
        self._switch(group, widget, "cpu", "Processador")
        self._switch(group, widget, "ram", "Memória")
        self._switch(group, widget, "disk", "Disco")
        self._switch(group, widget, "temp", "Temperatura do processador")
        self._switch(group, widget, "battery", "Bateria", "Só aparece se o computador tiver bateria")

    def _options_note(self, group, widget) -> None:
        self._combo(group, widget, "color", "Cor do papel", model.NOTE_COLORS)
        self._title_entry(group, widget, "")
        self._text_editor(group, widget, margin_bottom=0)

    def _options_weather(self, group, widget) -> None:
        chosen = widget.options.get("city") or "nenhuma"
        place = Adw.ActionRow(title="Cidade escolhida", subtitle=chosen)
        group.add(place)

        search = Adw.EntryRow(title="Procurar cidade", show_apply_button=True)
        search.connect("apply", lambda r: self._geocode(widget, r.get_text(), place))
        group.add(search)
        self._switch(group, widget, "forecast", "Previsão dos próximos dias")

    def _geocode(self, widget, name: str, place_row: Adw.ActionRow) -> None:
        name = name.strip()
        if not name:
            return
        place_row.set_subtitle("procurando…")

        def work() -> None:
            try:
                places, error = model.geocode(name), None
            except Exception as exc:
                places, error = [], exc
            GLib.idle_add(done, places, error)

        def done(places, error) -> bool:
            if error is not None or not places:
                place_row.set_subtitle("não achei essa cidade" if error is None else f"sem conexão: {error}")
                return GLib.SOURCE_REMOVE
            first = places[0]
            widget.options.update(city=first["city"], lat=first["lat"], lon=first["lon"])
            place_row.set_subtitle(first["label"])
            self._save()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _options_photo(self, group, widget) -> None:
        path = widget.options.get("path", "")
        row = Adw.ActionRow(title="Foto", subtitle=Path(path).name if path else "nenhuma")
        choose = Gtk.Button(label="Escolher", valign=Gtk.Align.CENTER)
        choose.connect("clicked", lambda *_: self._pick_photo(widget, row))
        row.add_suffix(choose)
        group.add(row)

        keys = list(shapes.SHAPES)
        shape = Adw.ComboRow(title="Forma", model=Gtk.StringList.new(list(shapes.SHAPES.values())))
        current = widget.options.get("shape", shapes.NO_SHAPE)
        shape.set_selected(keys.index(current) if current in keys else 0)

        def changed(r, _p) -> None:
            widget.options["shape"] = keys[r.get_selected()]
            self._render_photo(widget)

        shape.connect("notify::selected", changed)
        group.add(shape)

    def _render_photo(self, widget) -> None:
        path, shape = widget.options.get("path", ""), widget.options.get("shape", shapes.NO_SHAPE)
        if not path or shape == shapes.NO_SHAPE:
            shapes.forget(widget.id)
            widget.options.update(render="", width=300, height=200)
            self._save()
            return

        def work() -> None:
            try:
                result, error = shapes.render(path, shape, widget.id), None
            except Exception as exc:
                result, error = None, exc
            GLib.idle_add(done, result, error)

        def done(result, error) -> bool:
            if error is not None:
                self._window.toast(f"Não consegui recortar a foto: {error}")
                return GLib.SOURCE_REMOVE
            out, width, height = result
            widget.options.update(render=str(out), width=width, height=height)
            self._save()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _pick_photo(self, widget, row: Adw.ActionRow) -> None:
        images = Gtk.FileFilter(name="Imagens")
        images.add_mime_type("image/*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images)
        dialog = Gtk.FileDialog(title="Foto do widget", filters=filters)

        def chosen(dialog, result) -> None:
            try:
                file = dialog.open_finish(result)
            except GLib.Error:
                return
            if file is None or file.get_path() is None:
                return
            widget.options["path"] = file.get_path()
            row.set_subtitle(Path(file.get_path()).name)
            self._render_photo(widget)

        dialog.open(self._window, None, chosen)
