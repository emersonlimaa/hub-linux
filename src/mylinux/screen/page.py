from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.screen import panel
from mylinux.shell.banner import ExtensionBanner
from mylinux.ui import combo_row, settings_for, spin_row, switch_row

BUTTON_LAYOUTS = [
    (":minimize,maximize,close", "À direita: minimizar, maximizar e fechar"),
    ("close,minimize,maximize:", "À esquerda, como no Mac"),
    (":close", "À direita: só fechar"),
    ("close:", "À esquerda: só fechar"),
]

ICON_SIZES = [("tiny", "Mínimo"), ("small", "Pequeno"), ("standard", "Normal"), ("large", "Grande")]

OPACITY_TYPING_DELAY_MS = 300


class ScreenPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Tela", tag="screen")
        self._window = window
        self._panel_pending: int | None = None
        self._styles = list(panel.STYLES)

        self._banner = ExtensionBanner()
        page = Adw.PreferencesPage()
        for group in (self._top_bar(), self._corners(), self._windows(), self._desktop(), self._text()):
            if group is not None:
                page.add(group)

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.add_top_bar(self._banner.widget)
        content.set_content(page)
        self.set_child(content)

    def _top_bar(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Barra superior",
            description="O estilo da barra usa a extensão do MyLinux; a cor vem do Tema.",
        )
        config = panel.load()
        self._panel_style = Adw.ComboRow(title="Estilo", model=Gtk.StringList.new(list(panel.STYLES.values())))
        style = config["style"]
        self._panel_style.set_selected(self._styles.index(style) if style in self._styles else 0)
        self._panel_style.connect("notify::selected", lambda *_: self._save_panel())
        group.add(self._panel_style)

        self._panel_opacity = Adw.SpinRow.new_with_range(20, 100, 5)
        self._panel_opacity.set_title("Opacidade do fundo (%)")
        self._panel_opacity.set_value(round(config["opacity"] * 100))
        self._panel_opacity.connect("notify::value", lambda *_: self._save_panel(delay=OPACITY_TYPING_DELAY_MS))
        group.add(self._panel_opacity)
        self._update_opacity_row()

        interface = settings_for("org.gnome.desktop.interface")
        group.add(switch_row(interface, "clock-show-seconds", "Segundos no relógio"))
        group.add(switch_row(interface, "clock-show-weekday", "Dia da semana no relógio"))
        group.add(switch_row(interface, "clock-show-date", "Data no relógio"))
        group.add(switch_row(interface, "show-battery-percentage", "Porcentagem da bateria"))
        group.add(
            switch_row(
                interface,
                "enable-hot-corners",
                "Canto ativo",
                "Encostar o mouse no canto de cima à esquerda abre a visão geral",
            )
        )
        return group

    def _corners(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Cantos da tela",
            description="Cantos arredondados desenhados por cima de tudo, como num celular. Usa a extensão.",
        )
        config = panel.load_corners()
        enabled = Adw.SwitchRow(title="Cantos arredondados", active=config["enabled"])
        radius = Adw.SpinRow.new_with_range(4, 64, 2)
        radius.set_title("Tamanho do arredondado (px)")
        radius.set_value(config["radius"])
        fullscreen = Adw.SwitchRow(
            title="Esconder em tela cheia", subtitle="Vídeos e jogos ficam sem os cantos", active=config["hideFullscreen"]
        )

        def update_sensitivity() -> None:
            radius.set_sensitive(enabled.get_active())
            fullscreen.set_sensitive(enabled.get_active())

        def save(*_args) -> None:
            update_sensitivity()
            panel.save_corners(
                {"enabled": enabled.get_active(), "radius": int(radius.get_value()), "hideFullscreen": fullscreen.get_active()}
            )
            self._banner.refresh()

        update_sensitivity()
        enabled.connect("notify::active", save)
        radius.connect("notify::value", save)
        fullscreen.connect("notify::active", save)
        for row in (enabled, radius, fullscreen):
            group.add(row)
        return group

    @staticmethod
    def _windows() -> Adw.PreferencesGroup | None:
        wm = settings_for("org.gnome.desktop.wm.preferences")
        if wm is None:
            return None
        group = Adw.PreferencesGroup(title="Janelas")
        group.add(combo_row(wm, "button-layout", "Botões da janela", BUTTON_LAYOUTS))

        mutter = settings_for("org.gnome.mutter")
        if mutter is not None:
            group.add(switch_row(mutter, "center-new-windows", "Abrir janelas no centro da tela"))

        interface = settings_for("org.gnome.desktop.interface")
        group.add(switch_row(interface, "enable-animations", "Animações"))
        return group

    @staticmethod
    def _desktop() -> Adw.PreferencesGroup | None:
        ding = settings_for("org.gnome.shell.extensions.ding")
        if ding is None:
            return None
        group = Adw.PreferencesGroup(
            title="Área de trabalho",
            description="Os ícones da área de trabalho do Ubuntu. Os widgets ficam no módulo Widgets.",
        )
        group.add(combo_row(ding, "icon-size", "Tamanho dos ícones", ICON_SIZES))
        group.add(switch_row(ding, "show-home", "Pasta pessoal"))
        group.add(switch_row(ding, "show-trash", "Lixeira"))
        group.add(switch_row(ding, "show-volumes", "Discos e pendrives"))
        return group

    @staticmethod
    def _text() -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Texto")
        interface = settings_for("org.gnome.desktop.interface")
        group.add(spin_row(interface, "text-scaling-factor", "Tamanho do texto (%)", 80, 150, 5, factor=100))
        return group

    def _selected_style(self) -> str:
        return self._styles[self._panel_style.get_selected()]

    def _update_opacity_row(self) -> None:
        self._panel_opacity.set_sensitive(self._selected_style() in panel.THEMED_STYLES)

    def _write_panel(self) -> bool:
        self._panel_pending = None
        panel.save(self._selected_style(), self._panel_opacity.get_value() / 100)
        self._banner.refresh()
        return GLib.SOURCE_REMOVE

    def _save_panel(self, delay: int = 0) -> None:
        self._update_opacity_row()
        if self._panel_pending is not None:
            GLib.source_remove(self._panel_pending)
            self._panel_pending = None
        if delay:
            self._panel_pending = GLib.timeout_add(delay, self._write_panel)
        else:
            self._write_panel()
