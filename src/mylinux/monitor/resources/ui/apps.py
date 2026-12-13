from __future__ import annotations

import os
import threading
from collections.abc import Callable
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from ..core import packages  # noqa: E402
from ..util import fmt_bytes, fmt_int  # noqa: E402
from . import widgets as w  # noqa: E402

LOADING = "loading"
LIST = "list"
EMPTY = "empty"

SORT_BY_SIZE = "size"
SORT_BY_NAME = "name"
SORTS = [(SORT_BY_SIZE, "Maior espaço"), (SORT_BY_NAME, "Nome")]

LISTING_LIMIT = 12


def _menu_apps(inventory: packages.Inventory) -> list[packages.App]:
    return [app for app in inventory.apps if not app.is_system]


def _system_parts(inventory: packages.Inventory) -> list[packages.App]:
    return [app for app in inventory.packages + inventory.snaps if app.protected or app.shared]


@dataclass(frozen=True)
class Mode:
    title: str
    description: str
    select: Callable[[packages.Inventory], list[packages.App]]


MODES = [
    Mode("Aplicativos", "Programas com atalho no menu", _menu_apps),
    Mode("Todos os pacotes", "Tudo que o sistema tem instalado", lambda inventory: inventory.packages),
    Mode("Snap", "Aplicativos instalados pela loja Snap", lambda inventory: inventory.snaps),
    Mode("Flatpak", "Aplicativos instalados pelo Flatpak", lambda inventory: inventory.flatpaks),
    Mode("Componentes do sistema", "Base do Linux e plataformas", _system_parts),
]

_KIND_TAGS = {packages.SNAP: "Snap", packages.FLATPAK: "Flatpak", packages.MANUAL: "Atalho"}


def kind_tag(app: packages.App) -> str:
    if app.is_system:
        return "Base do sistema"
    if app.shared:
        return "Plataforma"
    return _KIND_TAGS.get(app.kind, "")


def compare_apps(a: packages.App, b: packages.App, sort: str) -> int:
    if sort == SORT_BY_SIZE and a.size != b.size:
        return -1 if a.size > b.size else 1
    if a.sort_name == b.sort_name:
        return 0
    return -1 if a.sort_name < b.sort_name else 1


def _confirm_dialog(heading: str, body: str, action: str) -> Adw.AlertDialog:
    dialog = Adw.AlertDialog(heading=heading, body=body)
    dialog.add_response("cancel", "Cancelar")
    dialog.add_response("go", action)
    dialog.set_response_appearance("go", Adw.ResponseAppearance.DESTRUCTIVE)
    dialog.set_default_response("cancel")
    return dialog


class AppItem(GObject.Object):
    __gtype_name__ = "MonitorAppItem"

    def __init__(self, app: packages.App) -> None:
        super().__init__()
        self.app = app


class _AppRow(Gtk.Box):
    __gtype_name__ = "MonitorAppRow"

    def __init__(self, on_remove: Callable[[packages.App], None]) -> None:
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, margin_top=9, margin_bottom=9,
                         margin_start=10, margin_end=10)
        self.app: packages.App | None = None
        self._on_remove = on_remove
        self.icon_image = Gtk.Image(pixel_size=40)
        self.append(self.icon_image)

        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True, valign=Gtk.Align.CENTER)
        title_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.name_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.name_label.add_css_class("heading")
        title_line.append(self.name_label)
        self.kind_label = w.tag("")
        title_line.append(self.kind_label)
        texts.append(title_line)
        self.summary_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=60)
        self.summary_label.add_css_class("caption")
        self.summary_label.add_css_class("dim-label")
        texts.append(self.summary_label)
        self.append(texts)

        self.size_label = Gtk.Label(xalign=1)
        self.size_label.add_css_class("numeric")
        self.size_label.set_size_request(86, -1)
        self.append(self.size_label)

        self.remove_button = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER)
        self.remove_button.add_css_class("flat")
        self.remove_button.connect("clicked", self._remove_clicked)
        self.append(self.remove_button)

    def _remove_clicked(self, _button) -> None:
        if self.app:
            self._on_remove(self.app)

    def bind(self, app: packages.App) -> None:
        self.app = app
        w.set_icon(self.icon_image, app.icon or ("package-x-generic-symbolic" if app.kind == packages.APT else ""))
        self.name_label.set_label(app.name)
        tag = kind_tag(app)
        self.kind_label.set_label(tag)
        self.kind_label.set_visible(bool(tag))
        summary = app.summary or "Sem descrição"
        self.summary_label.set_label(f"{summary} · {app.extra}" if app.extra else summary)
        self.size_label.set_label(fmt_bytes(app.size) if app.size else "—")
        if app.protected:
            self.remove_button.set_icon_name("changes-prevent-symbolic")
            self.remove_button.set_tooltip_text("Faz parte do sistema: não pode ser removido")
        else:
            self.remove_button.set_icon_name("user-trash-symbolic")
            self.remove_button.set_tooltip_text(f"Desinstalar {app.name}")


class AppsPage(Gtk.Box):
    def __init__(self, host) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.host = host
        self.inventory: packages.Inventory | None = None
        self._loading = False

        self.store = Gio.ListStore(item_type=AppItem)
        self.filter = Gtk.CustomFilter.new(self._matches)
        filtered = Gtk.FilterListModel(model=self.store, filter=self.filter)
        self.sorter = Gtk.CustomSorter.new(self._compare)
        sorted_model = Gtk.SortListModel(model=filtered, sorter=self.sorter)
        self.selection = Gtk.NoSelection(model=sorted_model)
        sorted_model.connect("items-changed", lambda *_: self._update_summary())

        self.append(self._build_toolbar())
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.stack.add_named(w.spinner_status_page("Lendo a lista de aplicativos…",
                                                   "Consultando os programas instalados no sistema"), LOADING)
        self.stack.add_named(self._build_list(), LIST)
        self.stack.add_named(Adw.StatusPage(title="Nada encontrado",
                                            description="Tente outro termo ou troque o filtro.",
                                            icon_name="system-search-symbolic"), EMPTY)
        self.append(self.stack)
        self.stack.set_visible_child_name(LOADING)

    def _build_toolbar(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=10, margin_bottom=6,
                      margin_start=14, margin_end=14)
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search = Gtk.SearchEntry(placeholder_text="Procurar aplicativo…", hexpand=True)
        self.search.connect("search-changed", self._on_search)
        line.append(self.search)

        self.mode_drop = Gtk.DropDown.new_from_strings([mode.title for mode in MODES])
        self.mode_drop.set_tooltip_text("O que mostrar na lista")
        self.mode_drop.connect("notify::selected", lambda *_: self._fill())
        line.append(self.mode_drop)

        self.sort_drop = Gtk.DropDown.new_from_strings([title for _, title in SORTS])
        self.sort_drop.set_tooltip_text("Ordenação")
        self.sort_drop.connect("notify::selected", lambda *_: self.sorter.changed(Gtk.SorterChange.DIFFERENT))
        line.append(self.sort_drop)

        reload_button = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Atualizar a lista")
        reload_button.add_css_class("flat")
        reload_button.connect("clicked", lambda _b: self.reload())
        line.append(reload_button)
        box.append(line)

        self.summary = w.dim("—")
        box.append(self.summary)
        return box

    def _build_list(self) -> Gtk.Widget:
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", lambda _f, item: item.set_child(_AppRow(self.ask_remove)))
        factory.connect("bind", lambda _f, item: item.get_child().bind(item.get_item().app))
        list_view = Gtk.ListView(model=self.selection, factory=factory, show_separators=True)
        list_view.add_css_class("ml-monitor-app-list")
        clamp = Adw.Clamp(maximum_size=1000, tightening_threshold=860, child=list_view)
        return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=clamp)

    def reload(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.stack.set_visible_child_name(LOADING)

        def work() -> None:
            try:
                inventory = packages.build_inventory()
            except Exception:
                GLib.idle_add(self._load_failed)
                return
            GLib.idle_add(self._load_done, inventory)

        threading.Thread(target=work, daemon=True).start()

    def _load_failed(self) -> bool:
        self._loading = False
        self.host.toast("Não foi possível ler a lista de aplicativos.")
        self.stack.set_visible_child_name(EMPTY)
        return GLib.SOURCE_REMOVE

    def _load_done(self, inventory: packages.Inventory) -> bool:
        self._loading = False
        self.inventory = inventory
        self._fill()
        return GLib.SOURCE_REMOVE

    def _mode(self) -> Mode:
        return MODES[self.mode_drop.get_selected()]

    def _fill(self) -> None:
        if self.inventory is None:
            return
        items = self._mode().select(self.inventory)
        self.store.splice(0, self.store.get_n_items(), [AppItem(app) for app in items])
        self.stack.set_visible_child_name(LIST if items else EMPTY)
        self._update_summary()

    def _update_summary(self) -> None:
        shown = self.selection.get_n_items()
        size = sum(self.selection.get_item(i).app.size for i in range(shown))
        self.summary.set_label(f"{self._mode().description} · {fmt_int(shown)} itens ocupando {fmt_bytes(size)}")
        if shown:
            self.stack.set_visible_child_name(LIST)
        elif self.store.get_n_items():
            self.stack.set_visible_child_name(EMPTY)

    def _matches(self, item: AppItem, *_args) -> bool:
        text = self.search.get_text().strip().casefold()
        app = item.app
        return not text or any(text in field.casefold() for field in (app.name, app.ident, app.summary))

    def _compare(self, a: AppItem, b: AppItem, *_args) -> int:
        return compare_apps(a.app, b.app, SORTS[self.sort_drop.get_selected()][0])

    def _on_search(self, _entry) -> None:
        self.filter.changed(Gtk.FilterChange.DIFFERENT)
        self._update_summary()

    def ask_remove(self, app: packages.App) -> None:
        if app.protected:
            dialog = Adw.AlertDialog(
                heading=f"“{app.name}” faz parte do sistema",
                body="Remover este item deixaria o Linux ou a área de trabalho sem funcionar, então ele está "
                     "bloqueado.")
            dialog.add_response("ok", "Entendi")
            dialog.present(self.host)
        elif app.kind == packages.MANUAL:
            self._ask_remove_shortcut(app)
        elif app.kind == packages.APT:
            self._ask_remove_apt(app)
        else:
            self._ask_remove_bundle(app)

    def _ask_remove_shortcut(self, app: packages.App) -> None:
        dialog = _confirm_dialog(f"Remover o atalho de “{app.name}”?",
                                 "O atalho sai do menu. Os arquivos do programa continuam onde estão.",
                                 "Remover atalho")

        def done(_dialog, result) -> None:
            if dialog.choose_finish(result) != "go":
                return
            try:
                os.unlink(app.desktop_file)
            except OSError:
                self.host.toast("Não foi possível remover o atalho.")
                return
            self.host.toast(f"Atalho de “{app.name}” removido.")
            self.reload()

        dialog.choose(self.host, None, done)

    def _ask_remove_apt(self, app: packages.App) -> None:
        dialog = _confirm_dialog(f"Desinstalar “{app.name}”?", "Conferindo o que será removido…", "Desinstalar")
        spinner = Gtk.Spinner(spinning=True)
        spinner.set_size_request(28, 28)
        dialog.set_extra_child(spinner)
        dialog.set_response_enabled("go", False)
        dialog.set_close_response("cancel")

        def done(_dialog, result) -> None:
            if dialog.choose_finish(result) == "go":
                self._run_removal(app, ["remove-apt", app.ident])

        dialog.choose(self.host, None, done)

        def work() -> None:
            plan = packages.simulate_apt_removal([app])
            GLib.idle_add(self._show_plan, dialog, plan)

        threading.Thread(target=work, daemon=True).start()

    def _show_plan(self, dialog: Adw.AlertDialog, plan: packages.RemovalPlan) -> bool:
        dialog.set_extra_child(None)
        if plan.blocked:
            dialog.set_body("Esta remoção levaria embora itens que o sistema precisa "
                            f"({', '.join(plan.blocked[:3])}), então ela foi impedida.")
            return GLib.SOURCE_REMOVE
        if plan.error:
            dialog.set_body(f"Não foi possível conferir a remoção: {plan.error}")
            return GLib.SOURCE_REMOVE
        body = f"Libera cerca de {fmt_bytes(plan.freed)}."
        if plan.extra_count:
            body += f" Saem também {plan.extra_count} dependências que ficariam sem uso."
        dialog.set_body(body)
        names = [name for name, _ in sorted(plan.removed, key=lambda removal: -removal[1])]
        if len(names) > 1:
            more = "…" if len(names) > LISTING_LIMIT else ""
            listing = Gtk.Label(label="Serão removidos: " + ", ".join(names[:LISTING_LIMIT]) + more, xalign=0,
                                wrap=True, max_width_chars=46)
            listing.add_css_class("caption")
            listing.add_css_class("dim-label")
            dialog.set_extra_child(listing)
        dialog.set_response_enabled("go", True)
        return GLib.SOURCE_REMOVE

    def _ask_remove_bundle(self, app: packages.App) -> None:
        body = f"Libera cerca de {fmt_bytes(app.size)}." if app.size else ""
        if app.shared:
            body += "\n\nEste item é uma plataforma compartilhada: outros aplicativos podem parar de abrir sem ele."
        dialog = _confirm_dialog(f"Desinstalar “{app.name}”?", body, "Desinstalar")
        action = "remove-snap" if app.kind == packages.SNAP else "remove-flatpak"

        def done(_dialog, result) -> None:
            if dialog.choose_finish(result) == "go":
                self._run_removal(app, [action, app.ident])

        dialog.choose(self.host, None, done)

    def _run_removal(self, app: packages.App, args: list[str]) -> None:
        self.host.run_privileged(args, title=f"Desinstalando {app.name}", success=f"“{app.name}” foi desinstalado.",
                                 on_finish=lambda ok: self.reload() if ok else None)
