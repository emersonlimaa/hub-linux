from __future__ import annotations

import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

from mylinux import shell  # noqa: E402
from mylinux.monitor.resources.util import fmt_bytes, fmt_duration, fmt_pct  # noqa: E402
from mylinux.routines.launch import desktop_info  # noqa: E402
from mylinux.shell.banner import ExtensionBanner  # noqa: E402
from mylinux.status import machine, services  # noqa: E402
from mylinux.status.services import STATE_LABELS, Service, Watched  # noqa: E402
from mylinux.ui import add_css  # noqa: E402

REFRESH_SECONDS = 3
UPDATER = "update-manager.desktop"

CSS = f"""
.ml-status-dot {{ min-width: 10px; min-height: 10px; border-radius: 999px; background: alpha(currentColor, 0.3); }}
.ml-status-dot.{services.ON} {{ background: @success_color; }}
.ml-status-dot.{services.FAILED}, .ml-status-dot.{services.MISSING} {{ background: @error_color; }}
.ml-status-dot.{services.STARTING}, .ml-status-dot.{services.STOPPING} {{ background: @warning_color; }}
.ml-status-log {{ font-family: monospace; font-size: 0.85em; }}
"""

DOT_STATES = (services.ON, services.FAILED, services.MISSING, services.STARTING, services.STOPPING)
INTERNET_DOT = {machine.CONNECTED: services.ON, machine.LIMITED: services.STARTING}

POWER_ACTIONS = (("suspend", "Suspender", "suspender"), ("restart", "Reiniciar…", "reiniciar"),
                 ("turn_off", "Desligar…", "desligar"))
POWER_VERBS = {action: verb for action, _label, verb in POWER_ACTIONS}
SERVICE_DONE = {"start": "ligado", "stop": "desligado", "restart": "reiniciado"}


def _escape(text: str) -> str:
    return GLib.markup_escape_text(text)


def _dot() -> Gtk.Widget:
    dot = Gtk.Box(valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER, margin_start=4, margin_end=4)
    dot.add_css_class("ml-status-dot")
    return dot


def _set_dot(dot: Gtk.Widget, state: str) -> None:
    for name in DOT_STATES:
        dot.remove_css_class(name)
    if state in DOT_STATES:
        dot.add_css_class(state)


def _button(icon: str, tooltip: str, callback) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: callback())
    return button


def _key(service: Service | Watched) -> str:
    return f"{service.unit}|{int(service.system)}"


def _in_background(work, done) -> None:
    def run() -> None:
        result = work()
        GLib.idle_add(lambda: (done(result), GLib.SOURCE_REMOVE)[1])

    threading.Thread(target=run, daemon=True).start()


class ServiceRow:
    def __init__(self, page: StatusPage, watched: Watched) -> None:
        self.watched = watched
        self.service: Service | None = None
        self.row = Adw.ActionRow(title=_escape(watched.unit))
        self.dot = _dot()
        self.row.add_prefix(self.dot)
        self.open = _button("web-browser-symbolic", "Abrir no navegador", lambda: page.open_url(self.service))
        self.toggle = _button("media-playback-stop-symbolic", "Desligar", lambda: page.act(self.service, self._toggle_action()))
        self.restart = _button("view-refresh-symbolic", "Reiniciar", lambda: page.act(self.service, "restart"))
        menu = Gio.Menu()
        menu.append("Ver registro", f"status.journal('{_key(watched)}')")
        menu.append("Tirar da lista", f"status.forget('{_key(watched)}')")
        more = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu, valign=Gtk.Align.CENTER, tooltip_text="Mais")
        more.add_css_class("flat")
        for widget in (self.open, self.toggle, self.restart, more):
            self.row.add_suffix(widget)

    def _toggle_action(self) -> str:
        return "stop" if self.service and self.service.is_up else "start"

    def _subtitle(self, service: Service) -> str:
        state = STATE_LABELS[service.state]
        if service.state == services.ON:
            state += f" {services.since_text(service.since)}"
        parts = [state, service.detail] if service.detail else [state]
        parts.append("do sistema" if service.system else "do usuário")
        return " · ".join(parts)

    def update(self, service: Service) -> None:
        self.service = service
        self.row.set_title(_escape(service.name if service.exists else service.unit))
        self.row.set_subtitle(_escape(self._subtitle(service)))
        _set_dot(self.dot, service.state)
        self.open.set_visible(bool(service.url) and service.state == services.ON)
        self.open.set_tooltip_text(f"Abrir {service.url}" if service.url else "")
        self.toggle.set_icon_name("media-playback-stop-symbolic" if service.is_up else "media-playback-start-symbolic")
        self.toggle.set_tooltip_text("Desligar" if service.is_up else "Ligar")
        self.toggle.set_sensitive(service.exists)
        self.restart.set_sensitive(service.exists)


class StatusPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Status", tag="status")
        add_css(CSS)
        self._window = window
        self._watched = services.load()
        self._service_rows: dict[str, ServiceRow] = {}
        self._reader: machine.Reader | None = None
        self._reading = False
        self._timer = 0
        self._home: list[str] = []
        self._tailscale: list[str] = []
        self._empty: Gtk.Widget | None = None
        self._routine_active = False
        self._banner = ExtensionBanner()

        page = Adw.PreferencesPage()
        for group in (self._now_group(), self._services_group(), self._computer_group(), self._network_group()):
            page.add(group)
        self.insert_action_group("status", self._actions())

        header = Adw.HeaderBar()
        header.pack_end(_button("view-refresh-symbolic", "Atualizar", self.refresh))
        content = Adw.ToolbarView()
        content.add_top_bar(header)
        content.add_top_bar(self._banner.widget)
        content.set_content(page)
        self.set_child(content)

        self._rebuild_services()
        self.connect("map", lambda *_: self._watch(True))
        self.connect("unmap", lambda *_: self._watch(False))

    def _now_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Agora")
        self._routine = Adw.ActionRow(title="Nenhuma rotina ativa")
        self._routine_button = Gtk.Button(valign=Gtk.Align.CENTER)
        self._routine_button.connect("clicked", lambda *_: self._routine_clicked())
        self._routine.add_suffix(self._routine_button)
        self._extension = Adw.ActionRow(title="Extensão do MyLinux")
        self._remote = Adw.ActionRow(title="Controle remoto")
        go_remote = _button("go-next-symbolic", "Abrir Controle remoto", lambda: self._window.show_page("remote"))
        self._remote.add_suffix(go_remote)
        self._remote.set_activatable_widget(go_remote)
        for row in (self._routine, self._extension, self._remote):
            group.add(row)
        return group

    def _services_group(self) -> Adw.PreferencesGroup:
        add = _button("list-add-symbolic", "Acompanhar outro serviço", lambda: AddServiceDialog(self._add).present(self._window))
        self._services = Adw.PreferencesGroup(
            title="Serviços",
            description="O que roda em segundo plano. Os do sistema pedem senha para ligar, desligar ou reiniciar.",
            header_suffix=add,
        )
        return self._services

    def _power_button(self) -> Gtk.MenuButton:
        menu = Gio.Menu()
        for action, label, _verb in POWER_ACTIONS:
            menu.append(label, f"status.power('{action}')")
        button = Gtk.MenuButton(icon_name="system-shutdown-symbolic", menu_model=menu,
                                valign=Gtk.Align.CENTER, tooltip_text="Suspender, reiniciar ou desligar")
        button.add_css_class("flat")
        return button

    def _computer_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Computador")
        self._cpu = Adw.ActionRow(title="Processador")
        self._memory = Adw.ActionRow(title="Memória")
        self._disk = Adw.ActionRow(title="Disco do sistema")
        self._uptime = Adw.ActionRow(title="Ligado")
        self._updates = Adw.ActionRow(title="Atualizações", subtitle="Conferindo…")
        self._update_button = Gtk.Button(label="Abrir", valign=Gtk.Align.CENTER, visible=False)
        self._update_button.connect("clicked", lambda *_: self._open_updater())
        self._updates.add_suffix(self._update_button)
        self._cpu.add_suffix(_button("go-next-symbolic", "Abrir Monitor", lambda: self._window.show_page("monitor")))
        self._uptime.add_suffix(self._power_button())
        for row in (self._cpu, self._memory, self._disk, self._uptime, self._updates):
            row.set_subtitle_selectable(True)
            group.add(row)
        return group

    def _network_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Rede")
        self._internet = Adw.ActionRow(title="Internet")
        self._internet_dot = _dot()
        self._internet.add_prefix(self._internet_dot)
        self._home_row = Adw.ActionRow(title="Rede de casa")
        self._home_row.add_suffix(_button("edit-copy-symbolic", "Copiar o endereço", lambda: self._copy(self._home)))
        self._tailscale_row = Adw.ActionRow(title="Tailscale")
        self._tailscale_row.add_suffix(_button("edit-copy-symbolic", "Copiar o endereço", lambda: self._copy(self._tailscale)))
        for row in (self._internet, self._home_row, self._tailscale_row):
            row.set_subtitle_selectable(True)
            group.add(row)
        return group

    def _actions(self) -> Gio.SimpleActionGroup:
        actions = Gio.SimpleActionGroup()
        for name, callback in (("journal", self._journal), ("forget", self._forget), ("power", self._power)):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            action.connect("activate", lambda _a, value, cb=callback: cb(value.get_string()))
            actions.add_action(action)
        return actions

    def _watch(self, on: bool) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if on:
            self.refresh()
            self._timer = GLib.timeout_add_seconds(REFRESH_SECONDS, lambda: (self.refresh(), GLib.SOURCE_CONTINUE)[1])

    def _read_everything(self, watched: list[Watched]) -> dict:
        from mylinux.remote.config import RemoteConfig
        from mylinux.routines import launch

        if self._reader is None:
            self._reader = machine.Reader()
        return {
            "services": services.read(watched),
            "machine": self._reader.read(),
            "routine": launch.read_active(),
            "extension": (shell.state(), shell.installed_version()),
            "remote": RemoteConfig.load(),
        }

    def refresh(self) -> None:
        if self._reading:
            return
        self._reading = True
        watched = list(self._watched)
        _in_background(lambda: self._read_everything(watched), self._apply)

    def _apply(self, data: dict) -> None:
        self._reading = False
        for service in data["services"]:
            row = self._service_rows.get(_key(service))
            if row is not None:
                row.update(service)
        self._apply_machine(data["machine"])
        self._apply_routine(data["routine"])
        self._apply_extension(*data["extension"])
        self._apply_remote(data["remote"])
        self._banner.refresh()

    def _apply_updates(self, updates: tuple[int, int] | None) -> None:
        if updates is None:
            self._updates.set_subtitle("Não deu para conferir")
            self._update_button.set_visible(False)
            return
        total, security = updates
        if total == 0:
            self._updates.set_subtitle("Tudo em dia")
        else:
            extra = f", {security} de segurança" if security else ""
            self._updates.set_subtitle(f"{total} para instalar{extra}")
        self._update_button.set_visible(total > 0 and desktop_info(UPDATER) is not None)

    def _apply_machine(self, m: machine.Machine) -> None:
        temperature = f" · {m.temperature:.0f} °C".replace(".", ",") if m.temperature is not None else ""
        self._cpu.set_subtitle(_escape(f"{fmt_pct(m.cpu)} em uso{temperature} · {m.cpu_name}"))
        if m.memory_total:
            self._memory.set_subtitle(f"{fmt_bytes(m.memory_used)} de {fmt_bytes(m.memory_total)} ({fmt_pct(m.memory_used / m.memory_total)})")
        if m.disk_total:
            self._disk.set_subtitle(f"{fmt_bytes(m.disk_free)} livres de {fmt_bytes(m.disk_total)}")
        self._uptime.set_subtitle(f"Há {fmt_duration(m.uptime)}")
        self._apply_updates(m.updates)
        _set_dot(self._internet_dot, INTERNET_DOT.get(m.internet, services.FAILED))
        self._internet.set_subtitle(machine.INTERNET_LABELS.get(m.internet, m.internet))
        self._home, self._tailscale = m.home, m.tailscale
        self._home_row.set_subtitle(", ".join(m.home) or "Sem endereço")
        self._tailscale_row.set_subtitle(", ".join(m.tailscale) or "Desligado")

    def _apply_routine(self, routine: dict | None) -> None:
        self._routine_active = bool(routine)
        if routine:
            since = time.strftime("%H:%M", time.localtime(routine.get("started", time.time())))
            self._routine.set_title(_escape(f"{routine.get('name', routine.get('routine'))} está ativa"))
            self._routine.set_subtitle(f"Desde {since}")
            self._routine_button.set_label("Parar")
            self._routine_button.add_css_class("destructive-action")
        else:
            self._routine.set_title("Nenhuma rotina ativa")
            self._routine.set_subtitle("Modo gamer, trabalho… em Rotinas")
            self._routine_button.set_label("Rotinas")
            self._routine_button.remove_css_class("destructive-action")

    def _apply_extension(self, extension: str, version: int | None) -> None:
        text = shell.state_text(extension)
        self._extension.set_subtitle(f"{text} (versão {version})" if version and extension == shell.ACTIVE else text)

    def _apply_remote(self, remote) -> None:
        if not remote.enabled:
            self._remote.set_subtitle("Desligado")
            return
        count = len(remote.devices)
        seen = max((d.last_seen for d in remote.devices), default=0)
        phones = "nenhum celular pareado" if not count else f"{count} {'celular pareado' if count == 1 else 'celulares pareados'}"
        last = f" · usado {services.since_text(seen)}" if seen else ""
        self._remote.set_subtitle(f"Ligado · {phones}{last}")

    def _rebuild_services(self) -> None:
        for row in self._service_rows.values():
            self._services.remove(row.row)
        self._service_rows = {}
        if self._empty is not None:
            self._services.remove(self._empty)
            self._empty = None
        if not self._watched:
            self._empty = Adw.ActionRow(title="Nenhum serviço na lista", subtitle="Acrescente no + acima.")
            self._services.add(self._empty)
        for watched in self._watched:
            row = ServiceRow(self, watched)
            self._service_rows[_key(watched)] = row
            self._services.add(row.row)

    def act(self, service: Service | None, action: str) -> None:
        if service is None:
            return

        def done(result: tuple[bool, str]) -> None:
            ok, error = result
            self._window.toast(f"{service.name} {SERVICE_DONE[action]}" if ok else f"{service.name}: {error or 'não deu certo'}")
            self.refresh()

        _in_background(lambda: services.act(service, action), done)

    def open_url(self, service: Service | None) -> None:
        if service and service.url:
            Gtk.UriLauncher.new(service.url).launch(self._window, None, None, None)

    def _journal(self, key: str) -> None:
        row = self._service_rows.get(key)
        if row is not None and row.service is not None:
            JournalDialog(row.service).present(self._window)

    def _save_watched(self, watched: list[Watched]) -> None:
        self._watched = watched
        services.save(watched)
        self._rebuild_services()
        self.refresh()

    def _forget(self, key: str) -> None:
        self._save_watched([w for w in self._watched if _key(w) != key])

    def _add(self, unit: str, system: bool) -> None:
        if not any(w.unit == unit and w.system == system for w in self._watched):
            self._save_watched([*self._watched, Watched(unit, system)])

    def _routine_clicked(self) -> None:
        if not self._routine_active:
            self._window.show_page("routines")
            return
        from mylinux.routines import launch

        def done(name: str | None) -> None:
            if name:
                self._window.toast(f"{name} parou")
            self.refresh()

        _in_background(launch.stop, done)

    def _power(self, action: str) -> None:
        from mylinux import power

        def work() -> None:
            try:
                power.Session().run(action)
            except power.PowerError as exc:
                GLib.idle_add(self._window.toast, f"Não deu para {POWER_VERBS.get(action, action)}: {exc}")

        threading.Thread(target=work, daemon=True).start()

    def _open_updater(self) -> None:
        info = desktop_info(UPDATER)
        if info is not None:
            info.launch([], None)

    def _copy(self, addresses: list[str]) -> None:
        if addresses:
            Gdk.Display.get_default().get_clipboard().set(addresses[0])
            self._window.toast(f"{addresses[0]} copiado")


class JournalDialog(Adw.Dialog):
    def __init__(self, service: Service) -> None:
        super().__init__(title=f"Registro: {service.name}")
        self.set_content_width(860)
        self.set_content_height(560)
        self._text = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                  top_margin=12, bottom_margin=12, left_margin=12, right_margin=12)
        self._text.add_css_class("ml-status-log")
        self._text.get_buffer().set_text("Lendo…")
        self._scroller = Gtk.ScrolledWindow(child=self._text, vexpand=True)
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(self._scroller)
        self.set_child(view)
        _in_background(lambda: services.journal(service), self._show)

    def _scroll_to_end(self) -> bool:
        adjustment = self._scroller.get_vadjustment()
        adjustment.set_value(adjustment.get_upper())
        return GLib.SOURCE_REMOVE

    def _show(self, text: str) -> None:
        self._text.get_buffer().set_text(text)
        GLib.idle_add(self._scroll_to_end)


class UnitRow(Adw.ActionRow):
    def __init__(self, unit: str, description: str) -> None:
        super().__init__(title=_escape(description or unit), subtitle=_escape(unit), activatable=True)
        self.set_title_lines(1)
        self.unit = unit
        self.search_text = f"{unit} {description}".lower()


class AddServiceDialog(Adw.Dialog):
    def __init__(self, on_pick) -> None:
        super().__init__(title="Acompanhar serviço")
        self.set_content_width(560)
        self.set_content_height(640)
        self._on_pick = on_pick
        self._system = False

        user_button = Gtk.ToggleButton(label="Do usuário", active=True)
        system_button = Gtk.ToggleButton(label="Do sistema", group=user_button)
        system_button.connect("toggled", lambda b: self._load(b.get_active()))
        kinds = Gtk.Box(halign=Gtk.Align.CENTER, margin_top=6)
        kinds.add_css_class("linked")
        kinds.append(user_button)
        kinds.append(system_button)

        self._search = Gtk.SearchEntry(placeholder_text="Procurar serviço", margin_top=12, margin_bottom=8,
                                       margin_start=12, margin_end=12)
        self._search.connect("search-changed", lambda *_: self._list.invalidate_filter())
        self._list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, margin_start=12, margin_end=12, margin_bottom=12)
        self._list.add_css_class("boxed-list")
        self._list.set_filter_func(self._filter)
        self._list.connect("row-activated", lambda _l, row: self._pick(row))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(kinds)
        box.append(self._search)
        box.append(Gtk.ScrolledWindow(child=self._list, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(box)
        self.set_child(view)
        self._load(False)

    def _load(self, system: bool) -> None:
        self._system = system
        self._list.remove_all()

        def fill(found: list[tuple[str, str]]) -> None:
            if system != self._system:
                return
            for unit, description in found:
                self._list.append(UnitRow(unit, description))

        _in_background(lambda: services.available(system), fill)

    def _filter(self, row: UnitRow) -> bool:
        text = self._search.get_text().strip().lower()
        return not text or text in row.search_text

    def _pick(self, row: UnitRow) -> None:
        self.close()
        self._on_pick(row.unit, self._system)
