from __future__ import annotations

import threading
from typing import Callable

import gi

from mylinux.design.components import Block, ListRow, box, clear, dot, label, list_box, tag
from mylinux.servers import online, peer
from mylinux.servers.add_dialog import AddServerDialog
from mylinux.servers.details import CONFIRM_BODIES, REMOVE_BODY, detail_rows, state_tag, summary_text
from mylinux.servers.health import FAILED, ON, ServerStatus
from mylinux.servers.registry import KIND_TITLES, HttpServer, MyLinuxServer, Registry, RegistryError, ServerEntry

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

REFRESH_S = 30
CARD_WIDTH = 230
TAG_TONES = ("good", "danger", "warning")
DOT_TONES = ("danger", "off")
CARD_STATES = (ON, FAILED)
EMPTY_TEXT = ("Nenhum servidor ainda. Adicione um PC com MyLinux, um servidor por SSH ou um site para ver aqui se "
              "eles estão no ar.")


def _set_tone(widget: Gtk.Widget, tone: str, tones: tuple[str, ...]) -> None:
    for name in tones:
        widget.remove_css_class(name)
    if tone:
        widget.add_css_class(tone)


def _dot_tone(status: ServerStatus | None) -> str:
    if status is None:
        return "off"
    return "danger" if status.state == FAILED else ""


def _button(text: str, on_click: Callable[[], None], *classes: str) -> Gtk.Button:
    button = Gtk.Button(label=text, css_classes=["ml-button", *classes])
    button.connect("clicked", lambda *_: on_click())
    return button


class ServerCard:
    def __init__(self, server: ServerEntry, on_open: Callable[[str], None]) -> None:
        self.server = server
        self.button = Gtk.Button(css_classes=["ml-server"])
        self.button.set_size_request(CARD_WIDTH, -1)
        inner = box(True, 4)
        top = box(False, 8)
        self.dot = dot()
        top.append(self.dot)
        top.append(label(server.name, "ml-server-name", hexpand=True, max_width_chars=16))
        self.tag = tag("")
        top.append(self.tag)
        inner.append(top)
        self.text = label("", "ml-server-subtitle", margin_start=16, max_width_chars=28)
        inner.append(self.text)
        inner.append(label(server.address, "ml-server-subtitle", margin_start=16, max_width_chars=28))
        self.button.set_child(inner)
        self.button.connect("clicked", lambda *_: on_open(server.id))
        self.show(None)

    def show(self, status: ServerStatus | None) -> None:
        text, tone = state_tag(status)
        self.tag.set_label(text)
        _set_tone(self.tag, tone, TAG_TONES)
        _set_tone(self.dot, _dot_tone(status), DOT_TONES)
        _set_tone(self.button, status.state if status else "", CARD_STATES)
        self.text.set_label(status.text if status else "")
        self.button.set_tooltip_text(f"{self.server.name}\n{status.text}" if status else self.server.name)


class ServersPage(Adw.NavigationPage):
    def __init__(self, window, registry: Registry | None = None) -> None:
        super().__init__(title="Servidores", tag="servers")
        self._window = window
        self._registry = registry or Registry()
        self._servers: list[ServerEntry] = []
        self._statuses: dict[str, ServerStatus] = {}
        self._cards: dict[str, ServerCard] = {}
        self._layout: tuple | None = None
        self._timer = 0
        self._checking = False
        self._check_again = False

        self.summary_block = Block("Servidores", "server", ("Adicionar servidor", self.open_add_dialog))
        row = box(False, 10)
        self.summary = label("", "ml-footer", hexpand=True)
        row.append(self.summary)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", css_classes=["ml-icon-button"], tooltip_text="Atualizar agora")
        refresh.connect("clicked", lambda *_: self.refresh())
        row.append(refresh)
        self.summary_block.append(row)
        self.message = label("", "ml-row-subtitle", wrap=True, lines=4)
        self.summary_block.append(self.message)

        self.groups = box(True, 16)
        content = box(True, 16, "ml-content")
        content.append(self.summary_block)
        content.append(self.groups)
        clamp = Adw.Clamp(maximum_size=100_000, tightening_threshold=100_000, child=content)
        viewport = Gtk.Viewport(child=clamp, vscroll_policy=Gtk.ScrollablePolicy.NATURAL)
        self.set_child(Gtk.ScrolledWindow(child=viewport, vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        self.connect("map", lambda *_: self._start())
        self.connect("unmap", lambda *_: self._stop())

    def _start(self) -> None:
        self.refresh()
        if not self._timer:
            self._timer = GLib.timeout_add_seconds(REFRESH_S, self._tick)

    def _stop(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _tick(self) -> bool:
        self.refresh()
        return GLib.SOURCE_CONTINUE

    def refresh(self) -> None:
        try:
            servers, error = self._registry.load(), None
        except RegistryError as exc:
            servers, error = [], str(exc)
        self._show_servers(servers, error)
        if self._checking:
            self._check_again = True
            return
        self._check(servers)

    def _check(self, servers: list[ServerEntry]) -> None:
        self._checking = True

        def work() -> None:
            statuses = online.check_all(servers)
            GLib.idle_add(self._checked, statuses)

        threading.Thread(target=work, daemon=True, name="servers-page").start()

    def _checked(self, statuses: dict[str, ServerStatus]) -> bool:
        self._checking = False
        self._statuses.update(statuses)
        self._show_statuses()
        if self._check_again:
            self._check_again = False
            self.refresh()
        return GLib.SOURCE_REMOVE

    def _show_servers(self, servers: list[ServerEntry], error: str | None) -> None:
        self._servers = servers
        self.message.set_label(error or ("" if servers else EMPTY_TEXT))
        self.message.set_visible(bool(error) or not servers)
        layout = tuple((s.kind, s.id, s.name, s.address) for s in servers)
        if layout != self._layout:
            self._layout = layout
            self._build_groups()
        self._show_statuses()

    def _build_groups(self) -> None:
        clear(self.groups)
        self._cards = {}
        for kind, title in KIND_TITLES.items():
            servers = [s for s in self._servers if s.kind == kind]
            if not servers:
                continue
            block = Block(f"{title} · {len(servers)}", "server")
            grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=10,
                               row_spacing=10, min_children_per_line=1, max_children_per_line=4)
            for server in servers:
                card = ServerCard(server, self.open_server)
                self._cards[server.id] = card
                grid.append(card.button)
            block.append(grid)
            self.groups.append(block)

    def _show_statuses(self) -> None:
        for server_id, card in self._cards.items():
            card.show(self._statuses.get(server_id))
        self.summary.set_label(summary_text(self._servers, self._statuses))

    def _find(self, server_id: str) -> ServerEntry | None:
        return next((s for s in self._servers if s.id == server_id), None)

    def open_add_dialog(self) -> None:
        AddServerDialog(self._added).present(self._window)

    def _added(self, server: ServerEntry) -> None:
        try:
            self._registry.add(server)
        except (OSError, RegistryError) as exc:
            self._window.toast(f"Não deu para salvar: {exc}")
            return
        self._window.toast(f"{server.name} adicionado")
        self.refresh()
        self._window.refresh_home()

    def open_server(self, server_id: str) -> None:
        server = self._find(server_id)
        if server is None:
            return
        status = self._statuses.get(server_id)
        self._window.panel.open(f"server:{server_id}", server.name, self._detail_body(server, status),
                                self._detail_footer(server, status))

    def _detail_body(self, server: ServerEntry, status: ServerStatus | None) -> Gtk.Widget:
        text, tone = state_tag(status)
        rows = [ListRow("Estado", "", tag(text, tone))]
        rows += [ListRow(name, "", value) for name, value in detail_rows(server, status)]
        body = box(True, 16)
        body.append(list_box(rows))
        if status is not None and status.containers:
            body.append(label(f"Contêineres · {len(status.containers)}", "ml-panel-heading"))
            body.append(list_box([ListRow(c.name, c.image, c.status) for c in status.containers]))
        return body

    def _detail_footer(self, server: ServerEntry, status: ServerStatus | None) -> Gtk.Widget:
        footer = box(True, 10)
        if isinstance(server, MyLinuxServer) and status is not None and status.actions:
            actions = Gtk.Grid(column_homogeneous=True, column_spacing=10, row_spacing=10)
            for index, action in enumerate(status.actions):
                button = _button(peer.ACTION_LABELS[action], lambda a=action: self._ask_action(server, a))
                actions.attach(button, index % 2, index // 2, 1, 1)
            footer.append(actions)
        if isinstance(server, HttpServer):
            footer.append(_button("Abrir no navegador", lambda: self._open_url(server.url), "primary"))
        footer.append(_button("Remover servidor", lambda: self._ask_remove(server), "danger"))
        return footer

    def _confirm(self, heading: str, body: str, verb: str, then: Callable[[], None]) -> None:
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("confirm", verb)
        dialog.set_response_appearance("confirm", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _d, response: response == "confirm" and then())
        dialog.present(self._window)

    def _ask_action(self, server: MyLinuxServer, action: str) -> None:
        verb = peer.ACTION_LABELS[action]
        if action in CONFIRM_BODIES:
            self._confirm(f"{verb} {server.name}?", CONFIRM_BODIES[action], verb, lambda: self._run_action(server, action))
        else:
            self._run_action(server, action)

    def _run_action(self, server: MyLinuxServer, action: str) -> None:
        def work() -> None:
            try:
                message = peer.run_action(server, action)
            except peer.PeerError as exc:
                message = str(exc)
            GLib.idle_add(done, message)

        def done(message: str) -> bool:
            self._window.toast(message)
            self._window.panel.close()
            self.refresh()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True, name="servers-action").start()

    def _ask_remove(self, server: ServerEntry) -> None:
        self._confirm(f"Remover {server.name}?", REMOVE_BODY, "Remover", lambda: self._remove(server))

    def _remove(self, server: ServerEntry) -> None:
        try:
            self._registry.remove(server.id)
        except (OSError, RegistryError) as exc:
            self._window.toast(f"Não deu para remover: {exc}")
            return
        self._statuses.pop(server.id, None)
        self._window.panel.close()
        self._window.toast(f"{server.name} removido")
        self.refresh()
        self._window.refresh_home()

    def _open_url(self, url: str) -> None:
        def opened(launcher: Gtk.UriLauncher, result) -> None:
            try:
                launcher.launch_finish(result)
            except GLib.Error as exc:
                self._window.toast(f"Não deu para abrir: {exc.message}")

        Gtk.UriLauncher.new(url).launch(self._window, None, opened)
