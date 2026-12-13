from __future__ import annotations

import copy
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from mylinux import service
from mylinux.screen import panel
from mylinux.theme import apply as theme
from mylinux.theme import flatpak, gtk4, material, source, system, terminal
from mylinux.theme.color import Color, tint
from mylinux.theme.config import MANUAL, WALLPAPER, ThemeConfig
from mylinux.theme.palette import PRESETS, Preset, Scheme, scheme
from mylinux.ui import add_css, reload_user_css


CSS = """
.ml-preview .ml-preview-window { border-radius: 12px; }
.ml-preview .ml-preview-header { min-height: 30px; padding: 0 10px; }
.ml-preview .ml-preview-dot { border-radius: 99px; min-width: 10px; min-height: 10px; }
.ml-preview .ml-preview-sidebar { min-width: 96px; padding: 8px 6px; }
.ml-preview .ml-preview-row { border-radius: 6px; padding: 4px 8px; font-size: 0.85em; }
.ml-preview .ml-preview-content { padding: 14px; }
.ml-preview .ml-preview-title { font-weight: bold; }
.ml-preview .ml-preview-link { font-size: 0.85em; }
.ml-preview .ml-preview-button { border-radius: 6px; padding: 4px 12px; font-size: 0.85em; font-weight: bold; }
.ml-preview .ml-preview-switch { border-radius: 99px; min-width: 36px; min-height: 20px; }
.ml-preview .ml-preview-knob { background: white; border-radius: 99px; min-width: 16px; min-height: 16px; margin: 2px; }
.ml-preview .ml-preview-panel { min-height: 18px; padding: 0 8px; font-size: 0.75em; font-weight: bold; }
.ml-preview-caption { font-size: 0.85em; }
.ml-preset-swatch { border-radius: 99px; min-width: 44px; min-height: 44px; }
.ml-seed { border-radius: 99px; min-width: 30px; min-height: 30px; padding: 0; border: 2px solid transparent; }
.ml-seed.selected { border-color: @accent_color; }
.ml-preset { padding: 6px; }
"""

PANEL_COLORS = {True: ("#000000", "#ffffff"), False: ("#ffffff", "#000000")}
SWATCH_BACKGROUND = "#2c2c2c"

TARGET_ROWS = (
    ("gtk4", "Apps GTK 4 e libadwaita", "A maioria dos apps do GNOME. Os que estiverem abertos mudam ao reabrir."),
    ("gtk3", "Apps GTK 3", "Apps mais antigos. Mudam na hora."),
    ("shell", "GNOME Shell", None),
    ("icons", "Ícones e cor do sistema", "Ícones do Yaru e cor de destaque do GNOME na cor mais próxima."),
    ("flatpak", "Apps Flatpak", "Deixa os apps Flatpak lerem o tema (só leitura)."),
    ("terminal", "Terminal", "Paleta do Ptyxis nas cores do tema, no claro e no escuro."),
)

SHELL_NOTES = {
    system.USER_THEME_ACTIVE: "Barra superior, menus e visão geral. Muda na hora.",
    system.USER_THEME_DISABLED: "Barra superior e menus. Liga a extensão User Themes ao aplicar.",
    system.USER_THEME_MISSING: "Precisa da extensão User Themes, que não está instalada.",
}


def _rgba(value: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    rgba.parse(value)
    return rgba


def _hex(rgba: Gdk.RGBA) -> str:
    return Color(rgba.red, rgba.green, rgba.blue).hex()


def _preview_css(colors: Scheme, tone: Color, amount: int) -> str:
    mode = "dark" if colors.dark else "light"
    fg = colors.foreground.hex()
    panel_bg, panel_fg = PANEL_COLORS[colors.dark]
    panel_color = tint(Color.parse(panel_bg), tone, amount / 100).hex()
    selected = Color(colors.accent.r, colors.accent.g, colors.accent.b, 0.22).css()
    root = f".ml-preview.{mode}"
    return f"""
{root} .ml-preview-window {{ background: {colors['window-bg-color'].hex()}; color: {fg}; }}
{root} .ml-preview-header {{ background: {colors['headerbar-bg-color'].hex()}; }}
{root} .ml-preview-dot {{ background: alpha({fg}, 0.35); }}
{root} .ml-preview-sidebar {{ background: {colors['sidebar-bg-color'].hex()}; }}
{root} .ml-preview-row.selected {{ background: {selected}; color: {colors.accent_text.hex()}; }}
{root} .ml-preview-content {{ background: {colors['view-bg-color'].hex()}; }}
{root} .ml-preview-link {{ color: {colors.accent_text.hex()}; }}
{root} .ml-preview-button {{ background: {colors.accent.hex()}; color: {colors.accent_fg.css()}; }}
{root} .ml-preview-switch {{ background: {colors.accent.hex()}; }}
{root} .ml-preview-panel {{ background: {panel_color}; color: {panel_fg}; }}
"""


def _swatch_css(preset: Preset) -> str:
    background = tint(Color.parse(SWATCH_BACKGROUND), Color.parse(preset.tone), preset.amount / 100).hex()
    return (
        f".ml-preset-swatch.ml-theme-{preset.id} {{ background-image: linear-gradient(135deg, "
        f"{preset.accent} 50%, {background} 50%); }}\n"
    )


def _styled(widget: Gtk.Widget, *classes: str) -> Gtk.Widget:
    for css_class in classes:
        widget.add_css_class(css_class)
    return widget


class Preview(Gtk.Box):
    def __init__(self, dark: bool) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, hexpand=True)
        self.add_css_class("ml-preview")
        self.add_css_class("dark" if dark else "light")

        window = _styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "ml-preview-window", "card")
        window.set_overflow(Gtk.Overflow.HIDDEN)
        window.append(self._top_panel())
        window.append(self._header())
        window.append(self._body())

        caption = _styled(Gtk.Label(label="Escuro" if dark else "Claro"), "ml-preview-caption", "dim-label")
        self.append(window)
        self.append(caption)

    @staticmethod
    def _top_panel() -> Gtk.Box:
        top_panel = _styled(Gtk.Box(), "ml-preview-panel")
        top_panel.append(Gtk.Label(label="Atividades", hexpand=True, xalign=0))
        top_panel.append(Gtk.Label(label="qui 21:30", hexpand=True, xalign=0.5))
        top_panel.append(Gtk.Label(label="⏻", hexpand=True, xalign=1))
        return top_panel

    @staticmethod
    def _header() -> Gtk.Box:
        head = _styled(Gtk.Box(spacing=6), "ml-preview-header")
        head.append(Gtk.Label(label="Arquivos", hexpand=True, xalign=0))
        for _ in range(3):
            head.append(_styled(Gtk.Box(valign=Gtk.Align.CENTER), "ml-preview-dot"))
        return head

    @staticmethod
    def _sidebar() -> Gtk.Box:
        side = _styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), "ml-preview-sidebar")
        for index, label in enumerate(("Início", "Imagens", "Músicas")):
            row = _styled(Gtk.Label(label=label, xalign=0), "ml-preview-row")
            if index == 0:
                row.add_css_class("selected")
            side.append(row)
        return side

    @staticmethod
    def _content() -> Gtk.Box:
        view = _styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=True), "ml-preview-content")
        view.append(_styled(Gtk.Label(label="Olá!", xalign=0), "ml-preview-title"))
        view.append(_styled(Gtk.Label(label="Um link no texto", xalign=0), "ml-preview-link"))

        actions = Gtk.Box(spacing=10)
        actions.append(_styled(Gtk.Label(label="Salvar"), "ml-preview-button"))
        switch = _styled(Gtk.Box(valign=Gtk.Align.CENTER, halign=Gtk.Align.START), "ml-preview-switch")
        switch.append(_styled(Gtk.Box(hexpand=True, halign=Gtk.Align.END), "ml-preview-knob"))
        actions.append(switch)
        view.append(actions)
        return view

    def _body(self) -> Gtk.Box:
        body = Gtk.Box(vexpand=True)
        body.append(self._sidebar())
        body.append(self._content())
        return body


class ThemePage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Cores", tag="theme")
        add_css(CSS + "".join(_swatch_css(p) for p in PRESETS))

        self._window = window
        self._config = ThemeConfig.load()
        self._loading = False
        self._iface = system.interface()
        self._scheme_handler = None
        self._variant_keys = list(material.VARIANTS)

        self._preview_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(),
            self._preview_provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1,
        )

        page = Adw.PreferencesPage()
        page.add(self._previews_group())
        page.add(self._presets_group())
        page.add(self._wallpaper_group())
        page.add(self._colors_group())
        page.add(self._targets_group())

        content = Adw.ToolbarView()
        content.add_top_bar(self._header())
        content.set_content(page)
        self.set_child(content)

        if self._config.follows_wallpaper:
            self._fill_seeds()
        self._load_into_widgets()
        self._update_status()

    def do_root(self) -> None:
        Adw.NavigationPage.do_root(self)
        if self._scheme_handler is None:
            self._scheme_handler = self._iface.connect("changed::color-scheme", self._on_scheme_changed)

    def do_unroot(self) -> None:
        if self._scheme_handler is not None:
            self._iface.disconnect(self._scheme_handler)
            self._scheme_handler = None
        Adw.NavigationPage.do_unroot(self)

    def _header(self) -> Adw.HeaderBar:
        self._title = Adw.WindowTitle(title="Cores")
        header = Adw.HeaderBar(title_widget=self._title)

        self._reset_button = Gtk.Button(label="Restaurar", tooltip_text="Voltar ao padrão do Ubuntu")
        self._reset_button.connect("clicked", lambda *_: self._reset())
        header.pack_start(self._reset_button)

        self._apply_button = Gtk.Button(label="Aplicar")
        self._apply_button.add_css_class("suggested-action")
        self._apply_button.connect("clicked", lambda *_: self._apply())
        header.pack_end(self._apply_button)
        return header

    @staticmethod
    def _previews_group() -> Adw.PreferencesGroup:
        previews = Gtk.Box(spacing=16, homogeneous=True)
        previews.append(Preview(dark=True))
        previews.append(Preview(dark=False))
        group = Adw.PreferencesGroup()
        group.add(previews)
        return group

    def _presets_group(self) -> Adw.PreferencesGroup:
        self._presets = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.SINGLE,
            max_children_per_line=10,
            min_children_per_line=3,
            column_spacing=6,
            row_spacing=6,
            homogeneous=True,
        )
        for preset in PRESETS:
            self._presets.append(self._preset_child(preset))
        self._presets.connect("child-activated", self._on_preset)
        group = Adw.PreferencesGroup(title="Paletas prontas")
        group.add(self._presets)
        return group

    def _wallpaper_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Cores do papel de parede",
            description="Como o Material You: as cores saem da imagem da tela principal e mudam junto com ela.",
        )
        self._follow = Adw.SwitchRow(title="Seguir o papel de parede", subtitle="Cada troca de fundo refaz as cores")
        self._follow.connect("notify::active", self._on_follow)
        group.add(self._follow)

        self._variant = Adw.ComboRow(
            title="Estilo das cores", model=Gtk.StringList.new(list(material.VARIANTS.values()))
        )
        self._variant.connect("notify::selected", self._on_variant)
        group.add(self._variant)

        self._seed_row = Adw.ActionRow(title="Cor de partida", subtitle="As cores que mais aparecem na imagem")
        self._seed_box = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
        self._seed_row.add_suffix(self._seed_box)
        group.add(self._seed_row)
        return group

    def _colors_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Cores",
            description="O tom tinge os cinzas dos fundos sem mudar o contraste do texto.",
        )
        self._accent = self._color_button()
        group.add(self._color_row("Cor de destaque", "Botões, seleção, links e chaves", self._accent))
        self._tone = self._color_button()
        group.add(self._color_row("Tom do fundo", "O matiz das janelas, menus e barras", self._tone))
        group.add(self._amount_row())

        self._dark = Adw.SwitchRow(title="Modo escuro", subtitle="Muda o sistema agora; o tema acompanha")
        self._dark.connect("notify::active", self._on_dark)
        group.add(self._dark)
        return group

    def _amount_row(self) -> Adw.ActionRow:
        self._amount = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
        self._amount.set_size_request(220, -1)
        self._amount.set_valign(Gtk.Align.CENTER)
        self._amount.set_draw_value(True)
        self._amount.set_value_pos(Gtk.PositionType.RIGHT)
        self._amount.set_format_value_func(lambda _scale, value: f"{value:.0f}%")
        self._amount.connect("value-changed", self._on_amount)
        row = Adw.ActionRow(title="Intensidade do tom", subtitle="0% é o cinza do Ubuntu")
        row.add_suffix(self._amount)
        return row

    def _targets_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Onde aplicar")
        user_theme = system.user_theme_state()
        available = {
            "shell": user_theme != system.USER_THEME_MISSING,
            "flatpak": flatpak.available(),
            "terminal": terminal.available(),
        }
        self._targets: dict[str, Adw.SwitchRow] = {}
        for key, title, subtitle in TARGET_ROWS:
            row = Adw.SwitchRow(
                title=title,
                subtitle=subtitle or SHELL_NOTES[user_theme],
                sensitive=available.get(key, True),
            )
            row.connect("notify::active", self._on_target, key)
            group.add(row)
            self._targets[key] = row
        return group

    def _color_button(self) -> Gtk.ColorDialogButton:
        button = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False), valign=Gtk.Align.CENTER)
        button.connect("notify::rgba", self._on_color)
        return button

    @staticmethod
    def _color_row(title: str, subtitle: str, button: Gtk.Widget) -> Adw.ActionRow:
        row = Adw.ActionRow(title=title, subtitle=subtitle)
        row.add_suffix(button)
        row.set_activatable_widget(button)
        return row

    @staticmethod
    def _preset_child(preset: Preset) -> Gtk.FlowBoxChild:
        swatch = _styled(Gtk.Box(halign=Gtk.Align.CENTER), "ml-preset-swatch", f"ml-theme-{preset.id}")
        label = _styled(Gtk.Label(label=preset.name), "caption")

        box = _styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6), "ml-preset")
        box.append(swatch)
        box.append(label)
        return Gtk.FlowBoxChild(child=box, tooltip_text=f"{preset.name}: destaque {preset.accent}")

    def _load_into_widgets(self) -> None:
        self._loading = True
        following = self._config.follows_wallpaper
        self._follow.set_active(following)
        variant = self._config.variant
        self._variant.set_selected(self._variant_keys.index(variant) if variant in self._variant_keys else 0)
        self._seed_row.set_visible(following)
        for widget in (self._accent, self._tone, self._amount, self._presets):
            widget.set_sensitive(not following)
        self._accent.set_rgba(_rgba(self._config.accent))
        self._tone.set_rgba(_rgba(self._config.tone))
        self._amount.set_value(self._config.amount)
        self._dark.set_active(system.is_dark())
        for key, row in self._targets.items():
            row.set_active(getattr(self._config.targets, key) and row.get_sensitive())
        self._select_preset()
        self._loading = False
        self._refresh_preview()

    def _select_preset(self) -> None:
        self._presets.unselect_all()
        for index, preset in enumerate(PRESETS):
            if preset.id == self._config.preset:
                self._presets.select_child(self._presets.get_child_at_index(index))

    def _refresh_preview(self) -> None:
        config = self._config
        tone = Color.parse(config.tone)
        css = "".join(
            _preview_css(scheme(config.accent, config.tone, config.amount, dark), tone, config.amount)
            for dark in (True, False)
        )
        self._preview_provider.load_from_string(css)

    def _update_status(self) -> None:
        applied = theme.State.load().applied
        self._title.set_subtitle("Aplicado" if applied else "Padrão do sistema")
        self._reset_button.set_sensitive(applied or gtk4.is_installed())

    def _on_preset(self, _box, child: Gtk.FlowBoxChild) -> None:
        self._config.use_preset(PRESETS[child.get_index()])
        self._config.source = MANUAL
        self._load_into_widgets()

    def _on_follow(self, row: Adw.SwitchRow, _pspec) -> None:
        if self._loading:
            return
        self._config.source = WALLPAPER if row.get_active() else MANUAL
        if self._config.follows_wallpaper:
            self._fill_seeds()
        self._recompute()

    def _on_variant(self, row: Adw.ComboRow, _pspec) -> None:
        if self._loading:
            return
        self._config.variant = self._variant_keys[row.get_selected()]
        self._recompute()

    def _recompute(self) -> None:
        if self._config.follows_wallpaper and source.current_wallpaper() is None:
            self._window.toast("Não achei a imagem do papel de parede; ficam as cores escolhidas")
            self._config.source = MANUAL
        if self._config.follows_wallpaper:
            theme.resolve(self._config)
            self._config.preset = ""
        self._load_into_widgets()

    def _clear_seeds(self) -> None:
        child = self._seed_box.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            self._seed_box.remove(child)
            child = following

    def _fill_seeds(self) -> None:
        self._clear_seeds()
        path = source.current_wallpaper()
        if path is None:
            return
        try:
            found = material.seeds(path)
        except material.ImageError:
            return
        for index, color in enumerate(found):
            self._seed_box.append(self._seed_button(index, color))

    def _seed_button(self, index: int, color: Color) -> Gtk.Button:
        swatch = _styled(Gtk.Button(tooltip_text=color.hex()), "ml-seed", f"ml-seed-{index}")
        if index == self._config.seed:
            swatch.add_css_class("selected")
        swatch.connect("clicked", self._on_seed, index)
        add_css(f".ml-seed-{index} {{ background: {color.hex()}; }}")
        return swatch

    def _on_seed(self, _button, index: int) -> None:
        self._config.seed = index
        self._fill_seeds()
        self._recompute()

    def _forget_preset(self) -> None:
        self._config.preset = ""
        self._presets.unselect_all()
        self._refresh_preview()

    def _on_color(self, *_args) -> None:
        if self._loading:
            return
        self._config.accent = _hex(self._accent.get_rgba())
        self._config.tone = _hex(self._tone.get_rgba())
        self._forget_preset()

    def _on_amount(self, scale: Gtk.Scale) -> None:
        if self._loading:
            return
        self._config.amount = round(scale.get_value())
        self._forget_preset()

    def _on_target(self, row: Adw.SwitchRow, _pspec, key: str) -> None:
        if not self._loading:
            setattr(self._config.targets, key, row.get_active())

    def _on_dark(self, row: Adw.SwitchRow, _pspec) -> None:
        if self._loading:
            return
        self._iface.set_string("color-scheme", "prefer-dark" if row.get_active() else "default")

    def _on_scheme_changed(self, *_args) -> None:
        self._loading = True
        self._dark.set_active(system.is_dark())
        self._loading = False
        if theme.State.load().applied and not service.is_running():
            self._run(theme.follow_scheme, lambda _result: None)

    def _run(self, work, finished) -> None:
        self._apply_button.set_sensitive(False)
        self._reset_button.set_sensitive(False)

        def done(result, error) -> bool:
            self._apply_button.set_sensitive(True)
            if error is not None:
                self._window.toast(f"Não deu certo: {error}")
            else:
                finished(result)
            self._update_status()
            return GLib.SOURCE_REMOVE

        def thread() -> None:
            try:
                result, error = work(), None
            except Exception as exc:
                result, error = None, exc
            GLib.idle_add(done, result, error)

        threading.Thread(target=thread, daemon=True).start()

    def _after_change(self, gtk4_enabled: bool, message: str) -> None:
        reload_user_css(gtk4.installed_css() if gtk4_enabled else None)
        service.sync()
        panel.refresh()
        self._window.toast(message)

    def _apply(self) -> None:
        config = copy.deepcopy(self._config)
        config.save()
        self._run(lambda: theme.apply(config), lambda _lines: self._after_change(config.targets.gtk4, "Tema aplicado"))

    def _reset(self) -> None:
        self._run(theme.reset, lambda _lines: self._after_change(False, "De volta ao padrão do Ubuntu"))
