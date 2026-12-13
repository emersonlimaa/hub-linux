from __future__ import annotations

import socket
import threading
from typing import Callable

import gi

from mylinux.servers import peer
from mylinux.servers.registry import (
    KIND_LABELS,
    MYLINUX_PORT,
    SSH_PORT,
    InvalidServer,
    ServerEntry,
    http_server,
    ssh_server,
)

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

KINDS = list(KIND_LABELS)
HINTS = {
    "mylinux": "No outro PC, ligue o controle remoto do MyLinux. Ao parear, ele mostra um código de 6 números.",
    "ssh": "O MyLinux entra com a sua chave SSH, sem senha, e só lê a carga, a memória, o disco e os contêineres. "
           "Conecte uma vez pelo terminal para aceitar a chave do servidor.",
    "http": "O MyLinux abre o endereço e mostra se ele respondeu com o status esperado e em quanto tempo.",
}
ADDRESS_TITLES = {"mylinux": f"Endereço do outro PC (porta {MYLINUX_PORT} se não disser)", "ssh": "Endereço"}
CODE_HINT = "Digite o código que apareceu no outro PC. Ele vale 3 minutos."


def _spin(title: str, low: int, high: int, value: int) -> Adw.SpinRow:
    row = Adw.SpinRow.new_with_range(low, high, 1)
    row.set_title(title)
    row.set_value(value)
    return row


class AddServerDialog(Adw.Dialog):
    def __init__(self, on_added: Callable[[ServerEntry], None]) -> None:
        super().__init__(title="Adicionar servidor", content_width=480)
        self._on_added = on_added
        self._pending: peer.PendingPairing | None = None

        self.kind = Adw.ComboRow(title="Tipo", model=Gtk.StringList.new(list(KIND_LABELS.values())))
        self.name = Adw.EntryRow(title="Nome (opcional)")
        self.address = Adw.EntryRow(title="Endereço")
        self.port = _spin("Porta", 1, 65535, SSH_PORT)
        self.user = Adw.EntryRow(title="Usuário")
        self.key_path = Adw.EntryRow(title="Chave SSH (opcional, ex.: ~/.ssh/id_ed25519)")
        self.url = Adw.EntryRow(title="Endereço (http:// ou https://)")
        self.expected = _spin("Status esperado", 100, 599, 200)
        self.code = Adw.EntryRow(title="Código de 6 números")
        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        for row in (self.kind, self.name, self.address, self.port, self.user, self.key_path, self.url, self.expected,
                    self.code):
            rows.append(row)

        self.hint = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        self.error = Gtk.Label(xalign=0, wrap=True, css_classes=["error"], visible=False)
        self.submit = Gtk.Button(css_classes=["ml-button", "primary"])
        self.submit.connect("clicked", lambda *_: self._submit())

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=12, margin_bottom=20,
                       margin_start=20, margin_end=20)
        for widget in (rows, self.hint, self.error, self.submit):
            body.append(widget)
        view = Adw.ToolbarView(content=body)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)

        self.kind.connect("notify::selected", lambda *_: self._show_kind())
        self.address.connect("changed", lambda *_: self._forget_pairing())
        self._show_kind()

    @property
    def selected_kind(self) -> str:
        return KINDS[self.kind.get_selected()]

    def _show_kind(self) -> None:
        kind = self.selected_kind
        self._forget_pairing()
        self.address.set_visible(kind in ADDRESS_TITLES)
        self.address.set_title(ADDRESS_TITLES.get(kind, ""))
        for row in (self.port, self.user, self.key_path):
            row.set_visible(kind == "ssh")
        for row in (self.url, self.expected):
            row.set_visible(kind == "http")
        self.hint.set_label(HINTS[kind])

    def _forget_pairing(self) -> None:
        self._pending = None
        self.code.set_visible(False)
        self.code.set_text("")
        self.kind.set_sensitive(True)
        self.submit.set_label("Parear" if self.selected_kind == "mylinux" else "Adicionar")

    def _show_error(self, message: str | None) -> None:
        self.error.set_label(message or "")
        self.error.set_visible(bool(message))

    def _server_from_form(self) -> ServerEntry:
        if self.selected_kind == "ssh":
            return ssh_server(self.name.get_text(), self.address.get_text(), int(self.port.get_value()),
                              self.user.get_text(), self.key_path.get_text())
        return http_server(self.name.get_text(), self.url.get_text(), int(self.expected.get_value()))

    def _submit(self) -> None:
        self._show_error(None)
        if self.selected_kind == "mylinux":
            self._pair()
            return
        try:
            server = self._server_from_form()
        except InvalidServer as exc:
            self._show_error(str(exc))
            return
        self._finish(server)

    def _finish(self, server: ServerEntry) -> None:
        self._on_added(server)
        self.close()

    def _pair(self) -> None:
        pending = self._pending
        if pending is None:
            address, device = self.address.get_text(), socket.gethostname()
            self._run_pairing_step(lambda: peer.start_pairing(address, device), self._wait_for_code)
        else:
            code, name = self.code.get_text(), self.name.get_text()
            self._run_pairing_step(lambda: peer.finish_pairing(pending, code, name), self._finish)

    def _wait_for_code(self, pending: peer.PendingPairing) -> None:
        self._pending = pending
        self.kind.set_sensitive(False)
        self.code.set_visible(True)
        self.code.grab_focus()
        self.hint.set_label(CODE_HINT)
        self.submit.set_label("Confirmar")

    def _pairing_failed(self, error: Exception) -> None:
        self._show_error(str(error))
        can_retry_code = isinstance(error, peer.PeerError) and bool(error.remaining)
        if not can_retry_code:
            self._forget_pairing()

    def _run_pairing_step(self, work: Callable[[], object], done: Callable) -> None:
        label = self.submit.get_label()
        self.submit.set_sensitive(False)
        self.submit.set_label("Conectando…")

        def finished(result: object, error: Exception | None) -> bool:
            self.submit.set_sensitive(True)
            self.submit.set_label(label)
            if error is None:
                done(result)
            else:
                self._pairing_failed(error)
            return GLib.SOURCE_REMOVE

        def run() -> None:
            try:
                result, error = work(), None
            except (peer.PeerError, InvalidServer) as exc:
                result, error = None, exc
            GLib.idle_add(finished, result, error)

        threading.Thread(target=run, daemon=True, name="servers-pairing").start()
