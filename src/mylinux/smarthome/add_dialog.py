from __future__ import annotations

import logging
import threading
from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from mylinux.smarthome.providers.alexa_account import AccountError, SignInStart, code_from_url, start_sign_in  # noqa: E402
from mylinux.smarthome.providers.alexa_sign_in import NoWindow, sign_in_window  # noqa: E402
from mylinux.smarthome.providers.base import Field, SmartHomeError  # noqa: E402
from mylinux.smarthome.registry import ALEXA, ProviderKind  # noqa: E402

log = logging.getLogger("mylinux")

ALEXA_HELP = ("Abre a página da Amazon numa janela: senha e código ficam com a Amazon. O MyLinux guarda só o acesso, "
              "aqui no PC.")
FORM_HELP = "Os dados, as senhas e as chaves que você incluir ficam só neste PC, num arquivo que só a sua conta lê."
BROWSER_HELP = "Entre no navegador. No fim aparece uma página em branco: copie o endereço dela e cole abaixo."
NOT_LANDING = "Esse não é o endereço do fim do login (tem /ap/maplanding)"
UNEXPECTED = "Não deu para conectar agora. Tente de novo."
DISCOVERY_FIELD = "host"


def _field_row(field: Field) -> tuple[Adw.PreferencesRow, Callable[[], str]]:
    title = GLib.markup_escape_text(field.label if field.required else f"{field.label} (opcional)")
    if field.choices:
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new([label for _id, label in field.choices]))
        return row, lambda: field.choices[row.get_selected()][0]
    row = Adw.PasswordEntryRow(title=title) if field.secret else Adw.EntryRow(title=title)
    if field.placeholder:
        row.set_tooltip_text(field.placeholder)
        delegate = row.get_delegate()
        if isinstance(delegate, Gtk.Text):
            delegate.set_placeholder_text(field.placeholder)
    return row, lambda: row.get_text().strip()


class AddDeviceDialog(Adw.Dialog):
    def __init__(self, smarthome, on_added: Callable[[object], None], replacing=None) -> None:
        super().__init__(title="Entrar de novo" if replacing else "Adicionar dispositivo", content_width=480)
        self._smarthome = smarthome
        self._on_added = on_added
        self._replacing = replacing
        self._kinds = self._available_kinds()
        self._inputs: dict[str, tuple[Field, Callable[[], str]]] = {}
        self._entries: dict[str, Adw.EntryRow] = {}
        self._form_rows: list[Gtk.Widget] = []
        self._start: SignInStart | None = None
        self._busy = False

        groups = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, margin_top=12, margin_bottom=12,
                         margin_start=18, margin_end=18)
        kind_group = Adw.PreferencesGroup(visible=replacing is None)
        self._kind_row = Adw.ComboRow(title="Tipo", model=Gtk.StringList.new([k.title for k in self._kinds]))
        self._kind_row.connect("notify::selected", lambda *_: self._build_form())
        kind_group.add(self._kind_row)
        groups.append(kind_group)
        self._form = Adw.PreferencesGroup()
        groups.append(self._form)
        page = Gtk.ScrolledWindow(child=groups, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        self._paste = Adw.EntryRow(title="Cole aqui o endereço da página em branco do fim do login", visible=False)
        self._paste.connect("entry-activated", lambda *_: self._pasted())

        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(page)
        view.add_bottom_bar(self._footer())
        self.set_child(view)
        self._build_form()

    def _available_kinds(self) -> list[ProviderKind]:
        kinds = self._smarthome.provider_kinds()
        if self._replacing is not None:
            return [k for k in kinds if k.kind == self._replacing.kind]
        has_alexa = any(p.kind == ALEXA for p in self._smarthome.providers())
        return [k for k in kinds if not (k.kind == ALEXA and has_alexa)]

    def _footer(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_top=12, margin_bottom=18,
                      margin_start=18, margin_end=18)
        self._message = Gtk.Label(wrap=True, xalign=0, visible=False)
        box.append(self._message)
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.END)
        self._spinner = Adw.Spinner(visible=False, valign=Gtk.Align.CENTER)
        self._connect = Gtk.Button(label="Conectar")
        self._connect.add_css_class("suggested-action")
        self._connect.add_css_class("pill")
        self._connect.connect("clicked", lambda *_: self._connect_clicked())
        buttons.append(self._spinner)
        buttons.append(self._connect)
        box.append(buttons)
        return box

    def _kind(self) -> ProviderKind | None:
        index = self._kind_row.get_selected()
        return self._kinds[index] if 0 <= index < len(self._kinds) else None

    def _build_form(self) -> None:
        for row in self._form_rows:
            self._form.remove(row)
        self._form_rows, self._inputs, self._entries = [], {}, {}
        self._paste.set_visible(False)
        self._fill_form(self._kind())
        self._show(None)

    def _fill_form(self, kind: ProviderKind | None) -> None:
        self._connect.set_sensitive(kind is not None)
        if kind is None:
            self._form.set_description("Nenhum tipo de dispositivo disponível neste PC.")
            return
        self._connect.set_label("Entrar" if kind.kind == ALEXA else "Conectar")
        self._form.set_description(ALEXA_HELP if kind.kind == ALEXA else FORM_HELP)
        if kind.kind == ALEXA:
            self._add_row(self._paste)
            return
        for field in kind.fields:
            row, read = _field_row(field)
            self._inputs[field.name] = (field, read)
            if isinstance(row, Adw.EntryRow):
                self._entries[field.name] = row
            self._add_row(row)
        if DISCOVERY_FIELD in self._entries and hasattr(self._smarthome.kind_class(kind.kind), "discover"):
            self._entries[DISCOVERY_FIELD].add_suffix(self._discover_button(kind))

    def _add_row(self, row: Gtk.Widget) -> None:
        self._form.add(row)
        self._form_rows.append(row)

    def _discover_button(self, kind: ProviderKind) -> Gtk.Button:
        button = Gtk.Button(icon_name="system-search-symbolic", tooltip_text="Procurar na rede", valign=Gtk.Align.CENTER)
        button.add_css_class("flat")
        button.connect("clicked", lambda *_: self._discover(kind))
        return button

    def _discover(self, kind: ProviderKind) -> None:
        self._set_busy(True, "Procurando na rede…")

        def work() -> None:
            try:
                hosts = self._smarthome.kind_class(kind.kind).discover()
            except Exception:  # noqa: BLE001
                log.exception("smarthome: discovery failed")
                hosts = []
            GLib.idle_add(self._discovered, kind, hosts)

        threading.Thread(target=work, name="smarthome-discover", daemon=True).start()

    def _discovered(self, kind: ProviderKind, hosts: list[str]) -> bool:
        self._set_busy(False)
        if self._kind() is not kind:
            return GLib.SOURCE_REMOVE
        if not hosts:
            self._show("Nada encontrado na rede. Digite o IP.", error=True)
        else:
            self._entries[DISCOVERY_FIELD].set_text(hosts[0])
            self._show(None)
        return GLib.SOURCE_REMOVE

    def _show(self, text: str | None, error: bool = False) -> None:
        self._message.set_visible(bool(text))
        self._message.set_label(text or "")
        for style, wanted in (("error", error), ("dim-label", not error)):
            if wanted:
                self._message.add_css_class(style)
            else:
                self._message.remove_css_class(style)
        self.set_content_height(-1)

    def _set_busy(self, busy: bool, status: str | None = None) -> None:
        self._busy = busy
        self._spinner.set_visible(busy)
        self._connect.set_sensitive(not busy and self._kind() is not None)
        self._kind_row.set_sensitive(not busy)
        for row in self._form_rows:
            row.set_sensitive(not busy)
        if status is not None:
            self._show(status)

    def _connect_clicked(self) -> None:
        kind = self._kind()
        if self._busy or kind is None:
            return
        if kind.kind == ALEXA:
            self._sign_in()
            return
        missing = [field.label for field, read in self._inputs.values() if field.required and not read()]
        if missing:
            self._show(f"Preencha: {', '.join(missing)}", error=True)
            return
        values = {name: read() for name, (_field, read) in self._inputs.items()}
        self._set_busy(True, "Conectando…")
        self._in_background(lambda: self._smarthome.add_provider(kind.kind, values, self._replacing_id()))

    def _replacing_id(self) -> str | None:
        return self._replacing.id if self._replacing is not None else None

    def _in_background(self, work: Callable[[], object]) -> None:
        def run() -> None:
            try:
                provider = work()
            except SmartHomeError as exc:
                GLib.idle_add(self._failed, exc.message)
            except Exception:  # noqa: BLE001
                log.exception("smarthome: connecting failed")
                GLib.idle_add(self._failed, UNEXPECTED)
            else:
                if provider is not None:
                    GLib.idle_add(self._added, provider)

        threading.Thread(target=run, name="smarthome-connect", daemon=True).start()

    def _added(self, provider) -> bool:
        self._set_busy(False)
        self._on_added(provider)
        self.close()
        return GLib.SOURCE_REMOVE

    def _failed(self, message: str | None) -> bool:
        self._set_busy(False)
        self._show(message, error=True)
        return GLib.SOURCE_REMOVE

    def _sign_in(self) -> None:
        self._start = start = start_sign_in()
        self._paste.set_visible(False)
        self._set_busy(True, "Esperando você entrar na janela da Amazon…")

        def work():
            try:
                got = sign_in_window(start)
            except NoWindow:
                GLib.idle_add(self._browser_fallback, start)
                return None
            except AccountError as exc:
                raise SmartHomeError(str(exc)) from exc
            if got is None:
                GLib.idle_add(self._failed, None)
                return None
            return self._add_alexa(start, *got)

        self._in_background(work)

    def _add_alexa(self, start: SignInStart, code: str, cookies: dict):
        values = {"device_id": start.device_id, "verifier": start.verifier, "code": code, "cookies": cookies}
        return self._smarthome.add_provider(ALEXA, values, self._replacing_id())

    def _browser_fallback(self, start: SignInStart) -> bool:
        Gio.AppInfo.launch_default_for_uri(start.url, None)
        self._set_busy(False)
        self._paste.set_visible(True)
        self._show(BROWSER_HELP)
        return GLib.SOURCE_REMOVE

    def _pasted(self) -> None:
        start, code = self._start, code_from_url(self._paste.get_text())
        if start is None or code is None:
            self._show(NOT_LANDING, error=True)
            return
        self._paste.set_text("")
        self._paste.set_visible(False)
        self._set_busy(True, "Registrando o MyLinux na conta…")
        self._in_background(lambda: self._add_alexa(start, code, {}))
