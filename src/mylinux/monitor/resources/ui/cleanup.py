from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from ..core import cleanup  # noqa: E402
from ..util import fmt_bytes  # noqa: E402
from . import widgets as w  # noqa: E402

LOADING = "loading"
LIST = "list"


def selected_text(count: int, size: int) -> str:
    if not count:
        return "nada marcado"
    marked = "1 item marcado" if count == 1 else f"{count} itens marcados"
    return f"{marked} · cerca de {fmt_bytes(size)}"


def _measuring_group() -> Gtk.Widget:
    group = Adw.PreferencesGroup()
    row = Adw.ActionRow(title="Ainda medindo…", subtitle_lines=2,
                        subtitle="Pastas grandes como o cache do navegador levam alguns segundos na primeira vez")
    spinner = Gtk.Spinner(spinning=True, valign=Gtk.Align.CENTER)
    spinner.set_size_request(20, 20)
    row.add_prefix(spinner)
    group.add(row)
    return group


class CleanupPage(Gtk.Box):
    def __init__(self, host) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.host = host
        self.items: list[cleanup.CleanupItem] = []
        self._checks: dict[str, Gtk.CheckButton] = {}
        self._loading = False

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.stack.add_named(w.spinner_status_page("Procurando espaço para liberar…",
                                                   "Medindo caches, lixeira e pacotes antigos"), LOADING)
        self.box = w.page_box()
        self.stack.add_named(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                                child=Adw.Clamp(maximum_size=860, child=self.box)), LIST)
        self.append(self.stack)
        self.stack.set_visible_child_name(LOADING)

    def reload(self) -> None:
        if self._loading:
            return
        self._loading = True
        self.items = []
        self.stack.set_visible_child_name(LOADING)
        cleanup.discover_async(lambda item: GLib.idle_add(self._add_item, item),
                               lambda: GLib.idle_add(self._discovery_done))

    def _add_item(self, item: cleanup.CleanupItem) -> bool:
        self.items = sorted([i for i in self.items if i.key != item.key] + [item], key=lambda i: i.size, reverse=True)
        self._show_list()
        return GLib.SOURCE_REMOVE

    def _discovery_done(self) -> bool:
        self._loading = False
        self._show_list()
        return GLib.SOURCE_REMOVE

    def _show_list(self) -> None:
        self._render()
        self.stack.set_visible_child_name(LIST)

    def _render(self) -> None:
        w.clear(self.box)
        self._checks = {}
        self.box.append(self._summary_card())
        self.box.append(self._items_group())
        if self._loading:
            self.box.append(_measuring_group())
        self.box.append(self._ssd_group())
        self._update_selected()

    def _summary_card(self) -> Gtk.Widget:
        head = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        value = Gtk.Label(label=fmt_bytes(sum(i.size for i in self.items)))
        value.add_css_class("title-1")
        value.add_css_class("numeric")
        head.append(value)
        label = Gtk.Label(label="podem ser liberados agora")
        label.add_css_class("dim-label")
        head.append(label)
        self.selected_label = Gtk.Label(label="")
        self.selected_label.add_css_class("caption")
        self.selected_label.add_css_class("dim-label")
        head.append(self.selected_label)
        self.run_button = Gtk.Button(label="Liberar espaço", halign=Gtk.Align.CENTER, margin_top=6)
        self.run_button.add_css_class("pill")
        self.run_button.add_css_class("suggested-action")
        self.run_button.connect("clicked", lambda _b: self._confirm())
        head.append(self.run_button)
        return w.card(head, padding=18)

    def _items_group(self) -> Gtk.Widget:
        if not self.items:
            group = Adw.PreferencesGroup()
            group.add(Adw.ActionRow(title="Nada para limpar", subtitle="Seu sistema já está sem sobras conhecidas"))
            return group
        group = Adw.PreferencesGroup(title="O que pode sair",
                                     description="Nenhum documento, foto ou projeto seu entra nesta lista")
        for item in self.items:
            group.add(self._item_row(item))
        return group

    def _item_row(self, item: cleanup.CleanupItem) -> Adw.ActionRow:
        row = Adw.ActionRow(title=item.title, subtitle_lines=2,
                            subtitle=f"{item.subtitle} · {item.note}" if item.note else item.subtitle)
        check = Gtk.CheckButton(active=item.recommended, valign=Gtk.Align.CENTER)
        check.connect("toggled", lambda _c: self._update_selected())
        row.add_prefix(check)
        row.add_prefix(w.icon_image(item.icon, 24))
        self._checks[item.key] = check
        size = Gtk.Label(label=fmt_bytes(item.size) if item.size else "—", xalign=1, valign=Gtk.Align.CENTER)
        size.add_css_class("numeric")
        row.add_suffix(size)
        if item.needs_root:
            row.add_suffix(w.tag("senha"))
        row.set_activatable_widget(check)
        return row

    def _ssd_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Manutenção do SSD")
        row = Adw.ActionRow(
            title="Otimizar o SSD agora", subtitle_lines=2,
            subtitle="Avisa ao disco quais blocos estão livres (TRIM). Mantém a velocidade de escrita ao longo do "
                     "tempo.")
        row.add_prefix(w.icon_image("drive-harddisk-solidstate-symbolic", 24))
        button = Gtk.Button(label="Otimizar", valign=Gtk.Align.CENTER)
        button.add_css_class("pill")
        button.connect("clicked", lambda _b: self.host.run_privileged(["trim-ssd"], title="Otimizando o SSD",
                                                                      success="SSD otimizado."))
        row.add_suffix(button)
        group.add(row)
        return group

    def _selected(self) -> list[cleanup.CleanupItem]:
        return [i for i in self.items if i.key in self._checks and self._checks[i.key].get_active()]

    def _update_selected(self) -> None:
        chosen = self._selected()
        total = sum(i.size for i in chosen)
        self.selected_label.set_label(selected_text(len(chosen), total))
        self.run_button.set_sensitive(bool(chosen))

    def _confirm(self) -> None:
        chosen = self._selected()
        if not chosen:
            return
        body = (f"Serão liberados cerca de {fmt_bytes(sum(i.size for i in chosen))}.\n\n"
                + "\n".join(f"• {i.title}" for i in chosen))
        if any(i.needs_root for i in chosen):
            body += "\n\nSeu computador vai pedir a senha de administrador."
        dialog = Adw.AlertDialog(heading="Liberar espaço?", body=body)
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("go", "Liberar agora")
        dialog.set_response_appearance("go", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("cancel")

        def done(_dialog, result) -> None:
            if dialog.choose_finish(result) == "go":
                self._run(chosen)

        dialog.choose(self.host, None, done)

    def _run(self, chosen: list[cleanup.CleanupItem]) -> None:
        user_paths = [path for item in chosen if not item.needs_root for path in item.paths]
        root_items = [item for item in chosen if item.needs_root]
        self.run_button.set_sensitive(False)

        def run_root_items(index: int, freed_by_user: int) -> None:
            if index < len(root_items):
                self.host.run_privileged(root_items[index].helper_args, title=root_items[index].title,
                                         on_finish=lambda _ok: run_root_items(index + 1, freed_by_user))
                return
            if freed_by_user:
                self.host.toast(f"{fmt_bytes(freed_by_user)} liberados.")
            self.reload()

        if not user_paths:
            run_root_items(0, 0)
            return

        def after_user_items(freed: int, errors: list[str]) -> bool:
            if errors:
                self.host.toast(errors[0])
            run_root_items(0, freed)
            return GLib.SOURCE_REMOVE

        def work() -> None:
            GLib.idle_add(after_user_items, *cleanup.clear_paths(user_paths))

        threading.Thread(target=work, daemon=True).start()
