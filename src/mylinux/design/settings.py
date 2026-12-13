from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from mylinux import __version__  # noqa: E402
from mylinux.design import prefs  # noqa: E402
from mylinux.design.components import Block, ListRow, Segments, box, button, list_box, set_current  # noqa: E402

THEME_OPTIONS = [(prefs.SYSTEM, "Do sistema"), ("dark", "Escuro"), ("light", "Claro")]


class SettingsPage(Gtk.ScrolledWindow):
    def __init__(self, window) -> None:
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self._window = window
        self._grid = box(False, 16, homogeneous=True)
        self._grid.append(self._appearance())
        self._grid.append(self._home())
        body = box(True, 0, "ml-content")
        body.append(self._grid)
        clamp = Adw.Clamp(maximum_size=100_000, tightening_threshold=100_000, child=body)
        self.set_child(Gtk.Viewport(child=clamp, vscroll_policy=Gtk.ScrollablePolicy.NATURAL))
        self.connect("map", lambda *_: self.refresh_selection())

    def _appearance(self) -> Block:
        block = Block("Aparência", "settings")
        self.theme = Segments(THEME_OPTIONS, prefs.theme(), self._set_theme)
        self.colors = box(False, 8, valign=Gtk.Align.CENTER)
        self._color_buttons: dict[str, Gtk.Button] = {}
        system = Gtk.Button(label="Do sistema", css_classes=["ml-button", "small", "text"],
                            tooltip_text="A cor de destaque do GNOME (a que o MyLinux aplica em Cores)")
        system.connect("clicked", lambda *_: self._set_accent(prefs.SYSTEM))
        self._color_buttons[prefs.SYSTEM] = system
        self.colors.append(system)
        for ident, name, _dark, _light in prefs.ACCENTS:
            swatch = Gtk.Button(css_classes=["ml-color-button"], tooltip_text=name, valign=Gtk.Align.CENTER)
            swatch.set_size_request(28, 28)
            swatch.connect("clicked", lambda _b, i=ident: self._set_accent(i))
            self._color_buttons[ident] = swatch
            self.colors.append(swatch)
        block.append(list_box([ListRow("Tema", data=self.theme), ListRow("Cor de destaque", data=self.colors)]))
        return block

    def _home(self) -> Block:
        block = Block("Início", "home")
        self.reset = button("Voltar ao padrão", None, "ml-button", "small", on_click=self._reset_sizes)
        block.append(list_box([
            ListRow("Tamanho dos cartões", "Pequeno, médio, grande ou inteiro, um por um",
                    data=button("Editar a Início", None, "ml-button", "small", on_click=self._edit_home)),
            ListRow("Desfazer os tamanhos", "Cada cartão volta ao tamanho padrão", data=self.reset),
            ListRow("Versão", data=__version__),
        ]))
        return block

    def refresh_selection(self) -> None:
        self.theme.select(prefs.theme())
        current = prefs.accent()
        visual = self._window.visual
        for ident, widget in self._color_buttons.items():
            if ident != prefs.SYSTEM:
                visual.paint(widget, prefs.accent_color(ident, visual.is_dark))
            set_current(widget, ident == current)
        home = self._window.home_if_open()
        self.reset.set_sensitive(home is None or home.sizes.changed())

    def set_narrow(self, narrow: bool) -> None:
        self._grid.set_orientation(Gtk.Orientation.VERTICAL if narrow else Gtk.Orientation.HORIZONTAL)
        self._grid.set_homogeneous(not narrow)

    def _set_theme(self, value: str) -> None:
        prefs.update("theme", None if value == prefs.SYSTEM else value)
        self._window.visual.apply()
        self.refresh_selection()

    def _set_accent(self, value: str) -> None:
        prefs.update("accent", None if value == prefs.SYSTEM else value)
        self._window.visual.apply()
        self.refresh_selection()

    def _edit_home(self) -> None:
        self._window.show_page("home")
        self._window.edit_home(True)

    def _reset_sizes(self) -> None:
        self._window.show_page("home")
        home = self._window.home_if_open()
        if home is not None:
            home.reset_sizes()
