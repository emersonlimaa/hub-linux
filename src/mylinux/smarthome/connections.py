from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.smarthome.registry import ALEXA  # noqa: E402

ALEXA_LINKED = ("Conectada como um aparelho da conta (\"MyLinux\"). Sair apaga o acesso deste PC; para tirar de vez, "
                "remova o \"MyLinux\" em Seus aparelhos na Amazon.")
ALEXA_REFUSED = "A Amazon recusou o acesso guardado (senha trocada ou aparelho removido)."
EMPTY = ("Adicione uma conta Alexa, o Home Assistant, uma ponte Philips Hue, um aparelho Tuya / Smart Life ou um "
         "webhook.")


def _button(label: str, on_click: Callable[[], None], style: str | None = None) -> Gtk.Button:
    button = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
    if style:
        button.add_css_class(style)
    button.connect("clicked", lambda *_: on_click())
    return button


class ConnectionsGroup(Adw.PreferencesGroup):
    def __init__(self, smarthome, on_add: Callable[[], None], on_reconnect: Callable[[object], None],
                 on_remove: Callable[[str], None]) -> None:
        super().__init__(title="Conexões", description="As contas e os aparelhos ligados ao MyLinux. Tudo fica só "
                         "neste PC.")
        self._smarthome = smarthome
        self._on_add = on_add
        self._on_reconnect = on_reconnect
        self._on_remove = on_remove
        self._rows: list[Gtk.Widget] = []
        self._signature: tuple | None = None
        add = Gtk.Button(valign=Gtk.Align.CENTER, child=Adw.ButtonContent(icon_name="list-add-symbolic",
                                                                          label="Adicionar dispositivo"))
        add.add_css_class("flat")
        add.connect("clicked", lambda *_: on_add())
        self.set_header_suffix(add)

    def refresh(self) -> None:
        providers = self._smarthome.providers()
        signature = tuple((p.id, p.kind, p.name, bool(getattr(p, "needs_sign_in", False))) for p in providers)
        if signature == self._signature:
            return
        self._signature = signature
        for row in self._rows:
            self.remove(row)
        self._rows = [self._alexa_row(p) if p.kind == ALEXA else self._provider_row(p) for p in providers]
        if not self._rows:
            empty = Adw.ActionRow(title="Nenhuma conexão ainda", subtitle=EMPTY, subtitle_lines=3)
            empty.add_suffix(_button("Adicionar", self._on_add, "suggested-action"))
            self._rows = [empty]
        for row in self._rows:
            self.add(row)

    def _alexa_row(self, provider) -> Adw.ActionRow:
        account = provider.account
        row = Adw.ActionRow(title_lines=2, subtitle_lines=4)
        row.add_prefix(Gtk.Image(icon_name="audio-speakers-symbolic"))
        if provider.needs_sign_in:
            row.set_title("Conta Alexa: entre de novo")
            row.set_subtitle(ALEXA_REFUSED)
            row.add_suffix(_button("Entrar de novo", lambda: self._on_reconnect(provider), "suggested-action"))
        else:
            row.set_title(GLib.markup_escape_text(f"{account.name or 'Conta Alexa'} · {account.domain}"))
            row.set_subtitle(GLib.markup_escape_text(ALEXA_LINKED))
        row.add_suffix(_button("Sair", lambda: self._confirm(provider, "Sair da conta Alexa?",
                                                             "O MyLinux esquece o acesso guardado neste PC.", "Sair")))
        return row

    def _provider_row(self, provider) -> Adw.ActionRow:
        row = Adw.ActionRow(title=GLib.markup_escape_text(provider.name),
                            subtitle=GLib.markup_escape_text(provider.title))
        row.add_prefix(Gtk.Image(icon_name="network-wireless-symbolic"))
        remove = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Remover", valign=Gtk.Align.CENTER)
        remove.add_css_class("flat")
        remove.connect("clicked", lambda *_: self._confirm(provider, f"Remover {provider.name}?",
                                                           "Os dispositivos dela saem da lista do MyLinux.",
                                                           "Remover"))
        row.add_suffix(remove)
        return row

    def _confirm(self, provider, heading: str, body: str, action: str) -> None:
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("confirm", action)
        dialog.set_response_appearance("confirm", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.connect("response", lambda _d, response: response == "confirm" and self._on_remove(provider.id))
        dialog.present(self)
