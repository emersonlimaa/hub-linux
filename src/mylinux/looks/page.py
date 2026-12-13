from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

from mylinux.looks import apply as looks
from mylinux.looks import catalog, preview, share
from mylinux.looks.catalog import Look
from mylinux.shell.banner import ExtensionBanner
from mylinux.ui import add_css, reload_user_css
from mylinux.widgets import model

CSS = """
.ml-look { padding: 0; border-radius: 14px; background: none;
    box-shadow: 0 0 0 1px alpha(currentColor, 0.08), 0 8px 24px -16px rgba(0, 0, 0, 0.6);
    transition: transform 180ms cubic-bezier(0.2, 0, 0, 1), box-shadow 180ms ease; }
.ml-look:hover { transform: translateY(-2px);
    box-shadow: 0 0 0 1px alpha(currentColor, 0.16), 0 14px 28px -16px rgba(0, 0, 0, 0.7); }
.ml-look:active { transform: none; }
.ml-look picture { border-radius: 14px; }
.ml-look-text { padding: 28px 14px 12px 14px; border-radius: 0 0 14px 14px;
    background-image: linear-gradient(to bottom, transparent, rgba(0, 0, 0, 0.72)); }
.ml-look-name { font-weight: 700; font-size: 1.1em; color: white; }
.ml-look-description { color: rgba(255, 255, 255, 0.78); }
.ml-look-mine { padding: 0; border-radius: 12px; }
.ml-look-mine picture { border-radius: 12px 12px 0 0; }
.ml-look-mine .ml-look-text { padding: 10px 14px 14px 14px; background: none; }
.ml-look-mine .ml-look-name { color: inherit; font-size: 1em; font-weight: bold; }
.ml-look-mine .ml-look-description { color: inherit; opacity: 0.6; }
.ml-look-big { border-radius: 12px; }
"""

CARD_WIDTH = 250
MINE_WIDTH = 230
PREVIEW_RATIO = 9 / 16
DIALOG_PICTURE_WIDTH = 560
DEFAULT_LOOK_NAME = "Meu tema"


def _picture(look: Look, width: int) -> Gtk.Picture:
    picture = Gtk.Picture.new_for_filename(str(preview.path_for(look)))
    picture.set_content_fit(Gtk.ContentFit.COVER)
    picture.set_can_shrink(True)
    picture.set_size_request(width, round(width * PREVIEW_RATIO))
    return picture


def _look_texts(look: Look, wrap: bool) -> Gtk.Box:
    name = Gtk.Label(label=look.name, xalign=0)
    name.add_css_class("ml-look-name")
    if wrap:
        description = Gtk.Label(label=look.description, xalign=0, wrap=True, lines=2, ellipsize=Pango.EllipsizeMode.END)
    else:
        description = Gtk.Label(
            label=look.description, xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=40
        )
    description.add_css_class("caption")
    description.add_css_class("ml-look-description")

    texts = Gtk.Box(
        orientation=Gtk.Orientation.VERTICAL,
        spacing=4 if wrap else 2,
        valign=Gtk.Align.FILL if wrap else Gtk.Align.END,
    )
    texts.add_css_class("ml-look-text")
    texts.append(name)
    texts.append(description)
    return texts


class _FixedWidth(Gtk.Widget):
    __gtype_name__ = "MyLinuxFixedWidth"

    def __init__(self, child: Gtk.Widget, width: int, height_ratio: float | None = None) -> None:
        super().__init__()
        self._child = child
        self._width = width
        self._height_ratio = height_ratio
        child.set_parent(self)

    def do_measure(self, orientation, for_size):
        minimum, natural, _min_baseline, _nat_baseline = self._child.measure(orientation, for_size)
        if orientation == Gtk.Orientation.HORIZONTAL:
            width = max(minimum, self._width)
            return width, width, -1, -1
        if self._height_ratio:
            height = round((for_size if for_size > 0 else self._width) * self._height_ratio)
            return height, height, -1, -1
        return minimum, natural, -1, -1

    def do_size_allocate(self, width, height, baseline):
        self._child.allocate(width, height, baseline, None)

    def do_dispose(self):
        if self._child is not None:
            self._child.unparent()
            self._child = None
        super().do_dispose()


class LookDialog(Adw.Dialog):
    def __init__(self, look: Look, on_apply, on_delete=None, on_export=None) -> None:
        super().__init__(title=look.name)
        self.set_content_width(620)
        self._look = look
        self._on_apply = on_apply
        self._city: Adw.EntryRow | None = None
        self._parts: dict[str, Adw.SwitchRow] = {}

        page = Adw.PreferencesPage()
        page.add(self._picture_group())
        page.add(self._parts_group())
        if look.has_weather:
            page.add(self._weather_group())
        if on_export is not None:
            page.add(self._action_group("Exportar para um arquivo .zip", "document-save-symbolic", on_export))
        if on_delete is not None:
            page.add(self._action_group("Apagar este tema", None, on_delete, destructive=True))

        view = Adw.ToolbarView()
        view.add_top_bar(self._header())
        view.set_content(page)
        self.set_child(view)

    def _header(self) -> Adw.HeaderBar:
        cancel = Gtk.Button(label="Cancelar")
        cancel.connect("clicked", lambda *_: self.close())
        apply_button = Gtk.Button(label="Aplicar")
        apply_button.add_css_class("suggested-action")
        apply_button.connect("clicked", lambda *_: self._apply())
        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        header.pack_start(cancel)
        header.pack_end(apply_button)
        return header

    def _picture_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(description=self._look.description)
        picture = _picture(self._look, DIALOG_PICTURE_WIDTH)
        picture.add_css_class("ml-look-big")
        group.add(picture)
        return group

    def _parts_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="O que aplicar",
            description="Depois ajuste o que quiser em Cores, Tela, Dock e Widgets. "
            "“Voltar ao anterior” desfaz tudo de uma vez.",
        )
        for key, (title, subtitle) in looks.PARTS.items():
            row = Adw.SwitchRow(title=title, subtitle=subtitle, active=True)
            group.add(row)
            self._parts[key] = row
        return group

    def _weather_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Clima")
        self._city = Adw.EntryRow(title="Cidade", text=_current_city() or looks.default_city())
        group.add(self._city)
        return group

    def _action_group(self, title: str, icon: str | None, action, destructive: bool = False) -> Adw.PreferencesGroup:
        button = Adw.ButtonRow(title=title)
        if icon:
            button.set_start_icon_name(icon)
        if destructive:
            button.add_css_class("destructive-action")
        button.connect("activated", lambda *_: (self.close(), action(self._look)))
        group = Adw.PreferencesGroup()
        group.add(button)
        return group

    def _apply(self) -> None:
        parts = {key for key, row in self._parts.items() if row.get_active()}
        city = self._city.get_text().strip() if self._city is not None else ""
        self.close()
        self._on_apply(self._look, parts, city)


def _current_city() -> str:
    try:
        for widget in model.load():
            if widget.type == "weather" and widget.options.get("city"):
                return widget.options["city"]
    except Exception:
        pass
    return ""


def _flat_button(label: str, tooltip: str | None, on_click) -> Gtk.Button:
    button = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
    if tooltip:
        button.set_tooltip_text(tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: on_click())
    return button


class LooksPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Temas", tag="looks")
        add_css(CSS)
        self._window = window
        self._busy = False
        self._mine_child: Gtk.Widget | None = None

        self._undo = Gtk.Button(label="Voltar ao anterior")
        self._undo.connect("clicked", lambda *_: self._restore())
        header = Adw.HeaderBar()
        header.pack_start(self._undo)

        self._banner = ExtensionBanner()
        page = Adw.PreferencesPage()
        page.add(self._ready_group())
        page.add(self._mine_group())

        content = Adw.ToolbarView()
        content.add_top_bar(header)
        content.add_top_bar(self._banner.widget)
        content.set_content(page)
        self.set_child(content)

        self._fill_mine()
        self._update_undo()

    def _ready_group(self) -> Adw.PreferencesGroup:
        default_look = catalog.find(catalog.DEFAULT_LOOK_ID)
        default_button = _flat_button(
            "Padrão do Ubuntu",
            "O visual de fábrica do Ubuntu: laranja, dock à esquerda",
            lambda: default_look and self._open(default_look),
        )
        group = Adw.PreferencesGroup(
            title="Temas prontos",
            description="Cada tema muda cores, barra, dock, widgets e papel de parede. "
            "Ele vira a base: ajuste o resto nos outros módulos.",
            header_suffix=default_button,
        )
        group.add(self._grid(catalog.gallery(), featured=True))
        return group

    def _mine_group(self) -> Adw.PreferencesGroup:
        buttons = Gtk.Box(spacing=6)
        buttons.append(_flat_button("Importar", "Abrir um tema exportado (.zip)", self._import))
        buttons.append(_flat_button("Salvar o visual atual", None, self._ask_name))
        self._mine = Adw.PreferencesGroup(
            title="Seus temas",
            description="O visual de agora, guardado para voltar a ele quando quiser. "
            "Exporte um tema para levar a outro computador ou mandar para alguém.",
            header_suffix=buttons,
        )
        return self._mine

    def _grid(self, items, featured: bool = False) -> Gtk.FlowBox:
        grid = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True,
            max_children_per_line=3 if featured else 4,
            min_children_per_line=2,
            column_spacing=18 if featured else 12,
            row_spacing=18 if featured else 12,
        )
        for look in items:
            if featured:
                grid.append(_FixedWidth(self._featured_card(look), CARD_WIDTH, PREVIEW_RATIO))
            else:
                grid.append(_FixedWidth(self._small_card(look), MINE_WIDTH))
        return grid

    def _featured_card(self, look: Look) -> Gtk.Widget:
        overlay = Gtk.Overlay(child=_picture(look, CARD_WIDTH))
        overlay.add_overlay(_look_texts(look, wrap=False))

        button = Gtk.Button(child=overlay, tooltip_text=f"Ver e aplicar o tema {look.name}")
        button.set_overflow(Gtk.Overflow.HIDDEN)
        button.add_css_class("ml-look")
        button.connect("clicked", lambda *_: self._open(look))
        return button

    def _small_card(self, look: Look) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(_picture(look, MINE_WIDTH))
        box.append(_look_texts(look, wrap=True))

        button = Gtk.Button(child=box, tooltip_text=f"Ver e aplicar o tema {look.name}")
        button.add_css_class("card")
        button.add_css_class("ml-look-mine")
        button.connect("clicked", lambda *_: self._open(look))
        return button

    def _fill_mine(self) -> None:
        if self._mine_child is not None:
            self._mine.remove(self._mine_child)
        mine = catalog.user_looks()
        if mine:
            self._mine_child = self._grid(mine)
        else:
            self._mine_child = Adw.ActionRow(
                title="Nenhum tema seu ainda",
                subtitle="Monte o visual nos módulos e use “Salvar o visual atual”.",
            )
        self._mine.add(self._mine_child)

    def _update_undo(self) -> None:
        self._undo.set_sensitive(looks.has_backup() and not self._busy)
        when = looks.backup_time()
        self._undo.set_tooltip_text(f"Volta ao visual de {when}" if when else "Nada para desfazer")

    def _open(self, look: Look) -> None:
        if look.builtin:
            LookDialog(look, self._apply).present(self._window)
        else:
            LookDialog(look, self._apply, self._delete, self._export).present(self._window)

    def _after_change(self, done_message: str) -> None:
        from mylinux.theme import gtk4
        from mylinux.theme.config import ThemeConfig

        gtk4_active = ThemeConfig.load().targets.gtk4 and gtk4.is_installed()
        reload_user_css(gtk4.installed_css() if gtk4_active else None)
        self._window.forget_pages(keep="looks")
        self._window.toast(done_message)

    def _run(self, work, done_message: str) -> None:
        self._busy = True
        self._update_undo()

        def finished(error) -> bool:
            self._busy = False
            self._update_undo()
            self._banner.refresh()
            if error is not None:
                self._window.toast(f"Não deu certo: {error}")
            else:
                self._after_change(done_message)
            return GLib.SOURCE_REMOVE

        def thread() -> None:
            try:
                work()
                error = None
            except Exception as exc:
                error = exc
            GLib.idle_add(finished, error)

        threading.Thread(target=thread, daemon=True).start()

    def _apply(self, look: Look, parts: set[str], city: str) -> None:
        def work():
            place = None
            if "widgets" in parts and look.has_weather and city:
                place = _geocode(city)
            return looks.apply(look, parts, place)

        self._run(work, f"Tema “{look.name}” aplicado. Ajuste o resto nos outros módulos.")

    def _restore(self) -> None:
        self._run(looks.restore, "De volta ao visual de antes")

    def _ask_name(self) -> None:
        dialog = Adw.AlertDialog(heading="Salvar o visual atual", body="Dê um nome para o seu tema.")
        entry = Gtk.Entry(placeholder_text=DEFAULT_LOOK_NAME, activates_default=True)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("save", "Salvar")
        dialog.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("save")

        def response(_dialog, answer: str) -> None:
            if answer != "save":
                return
            look = looks.save_current(entry.get_text().strip() or DEFAULT_LOOK_NAME)
            self._fill_mine()
            self._window.toast(f"Tema “{look.name}” salvo")

        dialog.connect("response", response)
        dialog.present(self._window)

    def _delete(self, look: Look) -> None:
        catalog.delete_user_look(look)
        preview.cached_path(look).unlink(missing_ok=True)
        self._fill_mine()
        self._window.toast(f"Tema “{look.name}” apagado")

    @staticmethod
    def _zip_filters() -> Gio.ListStore:
        zips = Gtk.FileFilter(name="Temas do MyLinux (.zip)")
        zips.add_suffix("zip")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(zips)
        return filters

    def _export(self, look: Look) -> None:
        name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in look.name).strip() or "tema"
        dialog = Gtk.FileDialog(title="Exportar tema", initial_name=f"{name}.zip", filters=self._zip_filters())

        def chosen(dialog, result) -> None:
            path = _chosen_path(dialog.save_finish, result)
            if path is None:
                return
            try:
                target = share.export(look, path)
            except OSError as exc:
                self._window.toast(f"Não consegui exportar: {exc}")
                return
            self._window.toast(f"Tema exportado: {target.name}")

        dialog.save(self._window, None, chosen)

    def _import(self) -> None:
        dialog = Gtk.FileDialog(title="Importar tema", filters=self._zip_filters())

        def chosen(dialog, result) -> None:
            path = _chosen_path(dialog.open_finish, result)
            if path is None:
                return
            try:
                look = share.import_zip(path)
            except (share.ShareError, ValueError, TypeError, OSError) as exc:
                self._window.toast(f"Não consegui importar: {exc}")
                return
            self._fill_mine()
            self._window.toast(f"Tema “{look.name}” importado; abra para aplicar")

        dialog.open(self._window, None, chosen)


def _geocode(city: str) -> dict | None:
    try:
        found = model.geocode(city)
    except Exception:
        return None
    return found[0] if found else None


def _chosen_path(finish, result) -> Path | None:
    try:
        file = finish(result)
    except GLib.Error:
        return None
    if file is None or file.get_path() is None:
        return None
    return Path(file.get_path())
