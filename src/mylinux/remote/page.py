from __future__ import annotations

from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from mylinux import service
from mylinux.remote import network, pending
from mylinux.remote.config import Device, RemoteConfig
from mylinux.remote.phone_scripts import PhoneScriptsGroup

PENDING_REFRESH_S = 2


class RemotePage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Controle remoto", tag="remote")
        self._window = window
        self._device_rows: list[Gtk.Widget] = []
        config = RemoteConfig.load()

        page = Adw.PreferencesPage()
        page.add(self._main_group(config))
        page.add(self._pending_group_widget())
        page.add(self._firewall_group(config.port))
        self._devices = Adw.PreferencesGroup(title="Aparelhos pareados")
        page.add(self._devices)
        page.add(PhoneScriptsGroup(window))

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(page)
        self.set_child(content)

        self._refresh()
        self._timer = GLib.timeout_add_seconds(PENDING_REFRESH_S, self._tick)
        self.connect("destroy", lambda *_: GLib.source_remove(self._timer))

    def _main_group(self, config: RemoteConfig) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            description="Com o app MyLinux no celular, no mesmo Wi-Fi, você troca cores, temas, papel de parede, "
            "controla a música e as tarefas, e desliga, reinicia ou suspende o PC."
        )
        self._enabled = Adw.SwitchRow(title="Deixar o celular controlar este PC", active=config.enabled)
        self._enabled.connect("notify::active", self._toggle)
        group.add(self._enabled)
        self._address = Adw.ActionRow(title="Endereço na rede")
        self._address.add_css_class("property")
        group.add(self._address)
        self._fingerprint = Adw.ActionRow(
            title="Impressão digital", subtitle="O app mostra a mesma ao parear; se for outra, não pareie"
        )
        group.add(self._fingerprint)
        return group

    def _pending_group_widget(self) -> Adw.PreferencesGroup:
        self._pending_group = Adw.PreferencesGroup(title="Pedido de pareamento")
        self._pending = Adw.ActionRow()
        self._pending.add_css_class("property")
        self._pending_group.add(self._pending)
        return self._pending_group

    def _firewall_group(self, port: int) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Firewall",
            description="O firewall do Ubuntu (ufw) está ligado e bloqueia o celular. Libere a porta só para a "
            "rede de casa, uma vez, no Terminal:",
        )
        self._command = network.firewall_command(port)
        command_row = Adw.ActionRow(title=self._command, title_selectable=True, use_markup=False)
        command_row.add_css_class("monospace")
        copy = Gtk.Button(icon_name="edit-copy-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Copiar")
        copy.add_css_class("flat")
        copy.connect("clicked", lambda *_: self._copy())
        command_row.add_suffix(copy)
        group.add(command_row)
        group.set_visible(network.firewall_enabled())
        return group

    def _toggle(self, row, _param) -> None:
        config = RemoteConfig.load()
        config.enabled = row.get_active()
        config.save()
        service.sync()
        self._window.toast("Controle remoto ligado" if config.enabled else "Controle remoto desligado")
        self._refresh()

    def _copy(self) -> None:
        Gdk.Display.get_default().get_clipboard().set(self._command)
        self._window.toast("Comando copiado; cole no Terminal")

    def _tick(self) -> bool:
        self._refresh_pending()
        return GLib.SOURCE_CONTINUE

    def _refresh(self) -> None:
        config = RemoteConfig.load()
        self._refresh_address(config)
        self._refresh_pending()
        self._refresh_devices(config.devices)

    def _refresh_address(self, config: RemoteConfig) -> None:
        if config.enabled:
            from mylinux.remote import tls

            addresses = ", ".join(f"{a}:{config.port}" for a in network.lan_addresses())
            self._address.set_subtitle(addresses or "sem rede local")
            self._fingerprint.set_subtitle(network.short_fingerprint(tls.fingerprint()))
        else:
            self._address.set_subtitle("desligado")
        self._fingerprint.set_visible(config.enabled)

    def _refresh_devices(self, devices: list[Device]) -> None:
        for row in self._device_rows:
            self._devices.remove(row)
        self._device_rows = []
        if not devices:
            self._add_device_row(
                Adw.ActionRow(title="Nenhum ainda", subtitle="No app do celular, toque no PC e digite o código.")
            )
        for device in devices:
            self._add_device_row(self._device_row(device))

    def _add_device_row(self, row: Gtk.Widget) -> None:
        self._devices.add(row)
        self._device_rows.append(row)

    def _device_row(self, device: Device) -> Adw.ActionRow:
        seen = datetime.fromtimestamp(device.last_seen).strftime("%d/%m %H:%M") if device.last_seen else "nunca"
        row = Adw.ActionRow(title=GLib.markup_escape_text(device.name), subtitle=f"Última vez: {seen}")
        row.add_prefix(Gtk.Image(icon_name="phone-symbolic"))
        forget = Gtk.Button(label="Esquecer", valign=Gtk.Align.CENTER)
        forget.add_css_class("destructive-action")
        forget.connect("clicked", lambda *_a, d=device.id: self._forget(d))
        row.add_suffix(forget)
        return row

    def _refresh_pending(self) -> None:
        request = pending.load_fresh()
        self._pending_group.set_visible(request is not None)
        if request is not None:
            self._pending.set_title(f"Código para {request['device']}")
            self._pending.set_subtitle(request["code"])

    def _forget(self, device_id: str) -> None:
        config = RemoteConfig.load()
        config.devices = [d for d in config.devices if d.id != device_id]
        config.save()
        self._window.toast("Aparelho esquecido: ele precisa parear de novo")
        self._refresh()
