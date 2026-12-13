from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.smarthome.add_dialog import AddDeviceDialog  # noqa: E402
from mylinux.smarthome.connections import ConnectionsGroup  # noqa: E402
from mylinux.smarthome.device_row import DeviceRow  # noqa: E402
from mylinux.smarthome.providers.base import SmartHomeError  # noqa: E402
from mylinux.smarthome.registry import shared  # noqa: E402

REFRESH_MS = 5000
DEVICES_HELP = ("As luzes, tomadas e o ar da casa, de todas as conexões abaixo. No celular, o MyLinux mostra os "
                "mesmos no Início.")
NO_CONNECTIONS = "Nenhum dispositivo conectado ainda. Toque em Adicionar dispositivo, em Conexões."
SIGN_IN_AGAIN = "Entre de novo na conta Alexa, em Conexões, para ver os aparelhos dela."
NO_DEVICES = "Nenhum aparelho que liga e desliga nas conexões."


class SmartHomePage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Casa", tag="smarthome")
        self._window = window
        self._smarthome = shared()
        self._busy = False
        self._ids: list[str] | None = None
        self._rows: dict[str, DeviceRow] = {}
        self._group_rows: list[Gtk.Widget] = []

        page = Adw.PreferencesPage()
        self._devices = Adw.PreferencesGroup(title="Dispositivos", description=DEVICES_HELP)
        self._refresh_button = Gtk.Button(icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER,
                                          tooltip_text="Procurar dispositivos de novo")
        self._refresh_button.add_css_class("flat")
        self._refresh_button.connect("clicked", lambda *_: self._load(fresh=True))
        self._devices.set_header_suffix(self._refresh_button)
        page.add(self._devices)
        self._connections = ConnectionsGroup(self._smarthome, on_add=self._open_add, on_reconnect=self._open_reconnect,
                                             on_remove=self._remove)
        page.add(self._connections)

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(page)
        self.set_child(content)

        self._load()
        self._timer = GLib.timeout_add(REFRESH_MS, self._tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self._timer))

    def _open_add(self) -> None:
        AddDeviceDialog(self._smarthome, on_added=self._added).present(self)

    def _open_reconnect(self, provider) -> None:
        AddDeviceDialog(self._smarthome, on_added=self._added, replacing=provider).present(self)

    def _added(self, provider) -> None:
        self._window.toast(f"{provider.name} conectado. Procurando os dispositivos…")
        self._load(fresh=True)

    def _remove(self, provider_id: str) -> None:
        self._smarthome.remove_provider(provider_id)
        self._load()

    def _tick(self) -> bool:
        if self.get_mapped():
            self._load()
        return GLib.SOURCE_CONTINUE

    def _load(self, fresh: bool = False) -> None:
        linked = self._smarthome.is_linked()
        self._refresh_button.set_sensitive(linked)
        if not linked:
            self._apply({"devices": [], "error": None})
            return
        if self._busy:
            return
        self._busy = True

        def run() -> None:
            data = self._smarthome.list(fresh=fresh)
            GLib.idle_add(self._loaded, data, fresh)

        threading.Thread(target=run, name="mylinux-smarthome-list", daemon=True).start()

    def _loaded(self, data: dict, fresh: bool) -> bool:
        self._busy = False
        self._apply(data)
        if fresh and data["error"] is None:
            count = len(data["devices"])
            self._window.toast(f"{count} dispositivo{'s' if count != 1 else ''} na casa")
        return GLib.SOURCE_REMOVE

    def _apply(self, data: dict) -> None:
        self._connections.refresh()
        items = data["devices"]
        ids = [item["id"] for item in items] + ([f"error:{data['error']}"] if data["error"] else [])
        if ids != self._ids:
            self._ids = ids
            self._build(items, data["error"])
        for item in items:
            self._rows[item["id"]].update(item)

    def _build(self, items: list[dict], error: str | None) -> None:
        for row in self._group_rows:
            self._devices.remove(row)
        self._group_rows, self._rows = [], {}
        if error:
            row = Adw.ActionRow(title="Uma conexão não respondeu", subtitle=GLib.markup_escape_text(error),
                                subtitle_lines=4)
            row.add_prefix(Gtk.Image(icon_name="dialog-warning-symbolic"))
            self._add(row)
        if not items and not error:
            self._add(Adw.ActionRow(title=self._empty_text(), title_lines=2))
        for item in items:
            device_row = DeviceRow(item, self._send)
            self._rows[item["id"]] = device_row
            self._add(device_row.widget)

    def _empty_text(self) -> str:
        if not self._smarthome.providers():
            return NO_CONNECTIONS
        return NO_DEVICES if self._smarthome.is_linked() else SIGN_IN_AGAIN

    def _add(self, row: Gtk.Widget) -> None:
        self._devices.add(row)
        self._group_rows.append(row)

    def _send(self, ident: str, action: str, value=None) -> None:
        def run() -> None:
            try:
                item = self._smarthome.control(ident, action, value)
            except SmartHomeError as exc:
                GLib.idle_add(self._failed, ident, str(exc))
                return
            GLib.idle_add(self._done, item)

        threading.Thread(target=run, name="mylinux-smarthome-action", daemon=True).start()

    def _done(self, item: dict) -> bool:
        row = self._rows.get(item["id"])
        if row is not None:
            row.release()
            row.update(item)
        return GLib.SOURCE_REMOVE

    def _failed(self, ident: str, message: str) -> bool:
        row = self._rows.get(ident)
        if row is not None:
            row.release()
        self._window.toast(message)
        self._load()
        return GLib.SOURCE_REMOVE
