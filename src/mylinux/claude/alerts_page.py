from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from mylinux.claude import alerts, indicator, settings
from mylinux.claude.sessions import INSTALL_HOOK

LIGHT_HELP = ("As lâmpadas escolhidas ficam âmbar enquanto uma sessão do Claude espera você (pedido de permissão ou "
              "pergunta no fim da resposta) e voltam como estavam quando você responde. Só as janelas abertas contam.")
PHONE_HELP = ("O app MyLinux no celular mostra uma notificação quando o Claude espera você, com o PC na mesma rede ou "
              "por VPN, e tira quando você responde. Liga no celular: aba Claude, Avisos no celular.")
HOOK_HELP = (f"Os avisos precisam do gancho do MyLinux no Claude Code. No terminal do PC: {INSTALL_HOOK} "
             "(e reabra as janelas do Claude que já estavam abertas).")


def _escaped(text: str) -> str:
    return GLib.markup_escape_text(text)


class AlertsDialog(Adw.Dialog):
    def __init__(self, window) -> None:
        super().__init__(title="Avisos", content_width=560, content_height=640)
        self._window = window
        self._settings = indicator.settings()
        self._chosen = set(self._settings["devices"])
        self._checks: dict[str, Gtk.CheckButton] = {}
        self._names: dict[str, str] = {}
        self._waiting_rows: list[Gtk.Widget] = []

        page = Adw.PreferencesPage()
        if not settings.installed_anywhere():
            page.add(self._hook_group())
        page.add(self._light_group())
        page.add(Adw.PreferencesGroup(title="Celular", description=PHONE_HELP))
        self._waiting = Adw.PreferencesGroup(title="Esperando você")
        page.add(self._waiting)

        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(page)
        self.set_child(view)
        self._show_status()
        self._load_lamps()

    @staticmethod
    def _hook_group() -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup()
        row = Adw.ActionRow(title="Ligue o gancho do MyLinux", subtitle=HOOK_HELP, subtitle_lines=4)
        row.add_prefix(Gtk.Image(icon_name="dialog-warning-symbolic"))
        group.add(row)
        return group

    def _light_group(self) -> Adw.PreferencesGroup:
        light = Adw.PreferencesGroup(title="Luz âmbar", description=LIGHT_HELP)
        self._switch = Adw.SwitchRow(title="Acender quando o Claude espera você", active=self._settings["requested"])
        self._switch.connect("notify::active", lambda *_: self._save())
        light.add(self._switch)
        self._lamps = Adw.ExpanderRow(title="Lâmpadas", subtitle="Procurando em Casa…")
        light.add(self._lamps)
        light.add(self._test_row())
        self._status = Adw.ActionRow(title="Agora", subtitle="")
        light.add(self._status)
        return light

    def _test_row(self) -> Gtk.Widget:
        if hasattr(Adw, "ButtonRow"):
            row = Adw.ButtonRow(title="Testar a luz")
            row.connect("activated", lambda *_: self._try())
            return row
        button = Gtk.Button(label="Testar", valign=Gtk.Align.CENTER)
        button.connect("clicked", lambda *_: self._try())
        row = Adw.ActionRow(title="Testar a luz", subtitle="Fica âmbar por 4 segundos e volta")
        row.add_suffix(button)
        return row

    def _load_lamps(self) -> None:
        def work() -> None:
            try:
                lamps, error = [d for d in indicator.default_smarthome().devices() if d.color], None
            except Exception as exc:
                lamps, error = [], str(exc)
            GLib.idle_add(self._show_lamps, lamps, error)

        threading.Thread(target=work, daemon=True, name="claude-alerts-lamps").start()

    def _show_lamps(self, lamps: list, error: str | None) -> bool:
        if error and not lamps:
            self._lamps.set_subtitle(_escaped(error))
            return GLib.SOURCE_REMOVE
        if not lamps:
            self._lamps.set_subtitle("Nenhuma lâmpada colorida. Adicione os dispositivos na página Casa.")
            return GLib.SOURCE_REMOVE
        for lamp in lamps:
            check = Gtk.CheckButton(active=lamp.id in self._chosen, valign=Gtk.Align.CENTER)
            check.connect("toggled", lambda button, ident=lamp.id: self._pick(ident, button.get_active()))
            row = Adw.ActionRow(title=_escaped(lamp.name), activatable_widget=check)
            row.add_prefix(check)
            self._lamps.add_row(row)
            self._checks[lamp.id] = check
            self._names[lamp.id] = lamp.name
        self._sync_lamps_subtitle()
        if not self._chosen:
            self._lamps.set_expanded(True)
        return GLib.SOURCE_REMOVE

    def _pick(self, ident: str, on: bool) -> None:
        (self._chosen.add if on else self._chosen.discard)(ident)
        self._save()
        self._sync_lamps_subtitle()

    def _sync_lamps_subtitle(self) -> None:
        names = sorted(self._names[i] for i in self._chosen if i in self._names)
        self._lamps.set_subtitle(_escaped(", ".join(names)) if names else "Escolha pelo menos uma")

    def _save(self) -> None:
        kept = [i for i in self._settings["devices"] if i in self._chosen and i not in self._checks]
        ordered = kept + [i for i in self._checks if i in self._chosen]
        self._settings = indicator.save_settings(self._switch.get_active(), ordered)
        self._show_status()

    def _try(self) -> None:
        if not self._chosen:
            self._window.toast("Escolha a lâmpada antes")
            return
        self._window.toast("Testando: âmbar por 4 segundos")

        def work() -> None:
            try:
                indicator.Light().test()
                message = "A luz voltou como estava"
            except Exception as exc:
                message = f"Não deu para testar: {exc}"
            GLib.idle_add(self._window.toast, message)

        threading.Thread(target=work, daemon=True, name="claude-alerts-test").start()

    def _light_status(self) -> str:
        error = indicator.last_error()
        if error:
            return f"A última tentativa falhou: {error}"
        if indicator.Light().is_lit():
            return "Âmbar agora: uma sessão espera você"
        if self._switch.get_active() and not self._chosen:
            return "Escolha a lâmpada para a luz acender"
        return "Ligada: acende no próximo aviso" if self._switch.get_active() else "Desligada"

    def _show_status(self) -> None:
        self._status.set_subtitle(_escaped(self._light_status()))
        for row in self._waiting_rows:
            self._waiting.remove(row)
        self._waiting_rows = []
        found = alerts.Alerts().read()
        if not found:
            row = Adw.ActionRow(title="Nenhuma sessão esperando")
            row.add_css_class("dim-label")
            self._waiting_rows.append(row)
        for item in found:
            where = " · ".join(x for x in (item["folder"], item["text"]) if x)
            self._waiting_rows.append(Adw.ActionRow(title=_escaped(item["title"]), subtitle=_escaped(where),
                                                    subtitle_lines=2))
        for row in self._waiting_rows:
            self._waiting.add(row)
