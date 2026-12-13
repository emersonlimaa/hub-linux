from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from mylinux import shell
from mylinux.dock import appearance, folders
from mylinux.shell.banner import ExtensionBanner
from mylinux.ui import combo_row, settings_for, spin_row, switch_row

POSITIONS = [("LEFT", "Esquerda"), ("BOTTOM", "Embaixo"), ("RIGHT", "Direita")]

BACKGROUNDS = [
    ("DEFAULT", "Do tema"),
    (appearance.FIXED_BACKGROUND, "Opacidade fixa"),
    ("DYNAMIC", "Some quando não há janela perto"),
]

CLICKS = [
    ("focus-or-appspread", "Foca o app ou mostra as janelas dele"),
    ("minimize", "Minimiza"),
    ("focus-minimize-or-previews", "Foca, minimiza ou mostra prévias"),
]


def _all_apps(chosen: list[str]) -> list[Gio.DesktopAppInfo]:
    dock = folders.favorites()
    apps = [
        info
        for info in Gio.AppInfo.get_all()
        if info.should_show() and not (info.get_id() or "").startswith(folders.PREFIX)
    ]

    def order(info: Gio.AppInfo):
        app_id = info.get_id() or ""
        if app_id in chosen:
            return (0, chosen.index(app_id), "")
        if app_id in dock:
            return (1, dock.index(app_id), "")
        return (2, 0, info.get_name().lower())

    return sorted(apps, key=order)


class FolderDialog(Adw.Dialog):
    def __init__(self, folder: folders.Folder | None, on_save) -> None:
        super().__init__(title="Editar pasta" if folder else "Nova pasta")
        self.set_content_width(520)
        self.set_content_height(680)

        self._folder = folder
        self._on_save = on_save
        self._order = list(folder.apps) if folder else []
        self._app_names: dict[Gtk.ListBoxRow, str] = {}

        page = Adw.PreferencesPage()
        page.add(self._basics_group(folder))
        page.add(self._apps_group(set(self._order)))

        view = Adw.ToolbarView()
        view.add_top_bar(self._header())
        view.set_content(page)
        self.set_child(view)
        self._validate()

    def _header(self) -> Adw.HeaderBar:
        cancel = Gtk.Button(label="Cancelar")
        cancel.connect("clicked", lambda *_: self.close())
        self._save_button = Gtk.Button(label="Salvar")
        self._save_button.add_css_class("suggested-action")
        self._save_button.connect("clicked", lambda *_: self._save())

        header = Adw.HeaderBar(show_end_title_buttons=False, show_start_title_buttons=False)
        header.pack_start(cancel)
        header.pack_end(self._save_button)
        return header

    def _basics_group(self, folder: folders.Folder | None) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup()
        self._name = Adw.EntryRow(title="Nome da pasta", text=folder.name if folder else "")
        self._name.connect("changed", lambda *_: self._validate())
        group.add(self._name)
        self._take = Adw.SwitchRow(
            title="Tirar estes apps da dock",
            subtitle="Ficam só dentro da pasta; voltam se a pasta for apagada",
            active=bool(folder.took) if folder else True,
        )
        group.add(self._take)
        return group

    def _apps_group(self, chosen: set[str]) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Apps",
            description=f"Os da pasta e os da dock aparecem primeiro. Os {folders.ICON_APPS} primeiros marcados vão no ícone.",
        )
        self._search = Gtk.SearchEntry(placeholder_text="Procurar app", margin_bottom=8)
        self._search.connect("search-changed", lambda *_: self._list.invalidate_filter())
        group.add(self._search)

        self._list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self._list.add_css_class("boxed-list")
        self._list.set_filter_func(self._filter)
        for info in _all_apps(self._order):
            self._list.append(self._app_row(info, info.get_id() in chosen))
        group.add(self._list)
        return group

    def _app_row(self, info: Gio.DesktopAppInfo, active: bool) -> Adw.ActionRow:
        check = Gtk.CheckButton(active=active, valign=Gtk.Align.CENTER)
        check.connect("toggled", self._on_toggled, info.get_id())
        row = Adw.ActionRow(title=GLib.markup_escape_text(info.get_name()))
        row.add_prefix(check)
        row.add_prefix(Gtk.Image(gicon=info.get_icon(), pixel_size=32))
        row.set_activatable_widget(check)
        self._app_names[row] = info.get_name().lower()
        return row

    def _filter(self, row: Gtk.ListBoxRow) -> bool:
        text = self._search.get_text().strip().lower()
        return not text or text in self._app_names.get(row, "")

    def _on_toggled(self, check: Gtk.CheckButton, app_id: str) -> None:
        if check.get_active() and app_id not in self._order:
            self._order.append(app_id)
        elif not check.get_active() and app_id in self._order:
            self._order.remove(app_id)
        self._validate()

    def _validate(self) -> None:
        self._save_button.set_sensitive(bool(self._name.get_text().strip()) and bool(self._order))

    def _save(self) -> None:
        name = self._name.get_text().strip()
        if self._folder is None:
            folder = folders.new(name, list(self._order))
        else:
            folder = self._folder
            folder.name = name
            folder.apps = list(self._order)
        self.close()
        self._on_save(folder, self._take.get_active())


class DockPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Dock", tag="dock")
        self._window = window
        self._rows: list[Gtk.Widget] = []
        self._keepalive_settings: Gio.Settings | None = None

        self._banner = ExtensionBanner()
        page = Adw.PreferencesPage()
        page.add(self._folders_section())
        appearance_group = self._appearance_group()
        if appearance_group is not None:
            page.add(appearance_group)

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.add_top_bar(self._banner.widget)
        content.set_content(page)
        self.set_child(content)

        self._refresh()

    def _folders_section(self) -> Adw.PreferencesGroup:
        new_button = Gtk.Button(icon_name="list-add-symbolic", tooltip_text="Nova pasta")
        new_button.add_css_class("flat")
        new_button.connect("clicked", lambda *_: self._edit(None))
        self._folders_group = Adw.PreferencesGroup(
            title="Pastas",
            description="Junte vários apps num ícone só da dock. Um clique no ícone abre a pasta.",
            header_suffix=new_button,
        )
        return self._folders_group

    def _appearance_group(self) -> Adw.PreferencesGroup | None:
        dock = settings_for(appearance.DOCK_SCHEMA)
        if dock is None:
            return None
        self._keepalive_settings = dock
        group = Adw.PreferencesGroup(title="Aparência")
        group.add(combo_row(dock, "dock-position", "Posição", POSITIONS))
        group.add(spin_row(dock, "dash-max-icon-size", "Tamanho dos ícones (px)", 16, 72, 2))
        group.add(self._visibility_row(dock))
        group.add(switch_row(dock, "extend-height", "Ocupar a borda toda", "Como um painel, de ponta a ponta"))
        group.add(combo_row(dock, "transparency-mode", "Fundo", BACKGROUNDS))
        group.add(self._opacity_row(dock))
        group.add(combo_row(dock, "click-action", "Clique num app aberto", CLICKS))
        group.add(switch_row(dock, "show-trash", "Lixeira na dock"))
        group.add(switch_row(dock, "show-mounts", "Discos e pendrives na dock"))
        group.add(switch_row(dock, "show-apps-at-top", "Botão de aplicativos no começo"))
        group.add(switch_row(dock, "multi-monitor", "Dock em todas as telas"))
        return group

    @staticmethod
    def _opacity_row(dock: Gio.Settings) -> Gtk.Widget:
        opacity = spin_row(dock, "background-opacity", "Opacidade do fundo (%)", 0, 100, 5, factor=100)

        def update(settings: Gio.Settings, *_args) -> None:
            opacity.set_sensitive(settings.get_string("transparency-mode") == appearance.FIXED_BACKGROUND)

        dock.connect("changed::transparency-mode", update)
        update(dock)
        return opacity

    @staticmethod
    def _visibility_row(dock: Gio.Settings) -> Adw.ComboRow:
        row = Adw.ComboRow(title="Quando aparece", model=Gtk.StringList.new(list(appearance.VISIBILITY_LABELS)))
        row.set_selected(appearance.read_visibility(dock))
        row.connect("notify::selected", lambda combo, _pspec: appearance.write_visibility(dock, combo.get_selected()))
        return row

    def _clear_rows(self) -> None:
        for row in self._rows:
            self._folders_group.remove(row)
        self._rows = []

    def _refresh(self) -> None:
        self._clear_rows()
        items = folders.load() if shell.installed_version() is not None else []
        if not items:
            empty = Adw.ActionRow(
                title="Nenhuma pasta ainda",
                subtitle="Use o + para criar a primeira.",
                activatable=True,
            )
            empty.connect("activated", lambda *_: self._edit(None))
            self._folders_group.add(empty)
            self._rows.append(empty)
            return
        for folder in items:
            self._folders_group.add(self._row(folder))

    def _row(self, folder: folders.Folder) -> Adw.ActionRow:
        names = [info.get_name() for info in map(folders.desktop_app, folder.apps) if info is not None]
        row = Adw.ActionRow(
            title=GLib.markup_escape_text(folder.name),
            subtitle=GLib.markup_escape_text(f"{len(names)} apps: {', '.join(names)}"),
            subtitle_lines=1,
            activatable=True,
        )
        row.connect("activated", lambda *_: self._edit(folder))

        if folder.icon_file.exists():
            icon = Gtk.Image.new_from_file(str(folder.icon_file))
            icon.set_pixel_size(40)
            row.add_prefix(icon)

        delete = Gtk.Button(icon_name="user-trash-symbolic", tooltip_text="Apagar pasta", valign=Gtk.Align.CENTER)
        delete.add_css_class("flat")
        delete.connect("clicked", lambda *_: self._confirm_delete(folder))
        row.add_suffix(delete)
        row.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))

        self._rows.append(row)
        return row

    def _edit(self, folder: folders.Folder | None) -> None:
        FolderDialog(folder, self._save).present(self._window)

    def _save(self, folder: folders.Folder, take: bool) -> None:
        try:
            folders.save(folder, take)
        except Exception as exc:
            self._window.toast(f"Não deu para salvar: {exc}")
            return
        finally:
            self._banner.refresh()
            self._refresh()

        if shell.state() == shell.ACTIVE:
            self._window.toast(f"Pasta “{folder.name}” na dock")
        else:
            self._window.toast("Pasta salva; ela aparece na dock quando a extensão do MyLinux estiver ativa")

    def _confirm_delete(self, folder: folders.Folder) -> None:
        dialog = Adw.AlertDialog(
            heading=f"Apagar a pasta “{folder.name}”?",
            body="Os apps que ela tirou da dock voltam para o lugar dela.",
        )
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("delete", "Apagar")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response", lambda _dialog, response: response == "delete" and self._delete(folder))
        dialog.present(self._window)

    def _delete(self, folder: folders.Folder) -> None:
        folders.delete(folder)
        self._refresh()
        self._window.toast(f"Pasta “{folder.name}” apagada")
