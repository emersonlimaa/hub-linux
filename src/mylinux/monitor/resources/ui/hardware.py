from __future__ import annotations

import json
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

from ..core import hardware  # noqa: E402
from . import widgets as w  # noqa: E402


def _summary(sections: list[hardware.Section]) -> tuple[str, str]:
    by_key = {section.key: section for section in sections}

    def first_title(key: str, last: bool = False) -> str:
        section = by_key.get(key)
        if not section or not section.rows:
            return ""
        return section.rows[-1 if last else 0].title

    title = first_title("machine") or "Este computador"
    parts = [first_title("cpu"), first_title("memory"), first_title("gpu", last=True)]
    return title, " · ".join(part for part in parts if part)


def full_text(sections: list[hardware.Section]) -> str:
    lines = []
    for section in sections:
        lines.append(f"== {section.title} ==")
        for row in section.rows:
            lines.append(f"- {row.title}" + (f" ({row.subtitle})" if row.subtitle else ""))
            lines.extend(f"    {name}: {value}" for name, value in row.details)
        lines.append("")
    return "\n".join(lines).strip()


def _detail_row(name: str, value: str) -> Adw.ActionRow:
    row = Adw.ActionRow(title=name, use_markup=False)
    label = Gtk.Label(label=value, xalign=1, selectable=True, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                      max_width_chars=42, valign=Gtk.Align.CENTER)
    label.add_css_class("dim-label")
    row.add_suffix(label)
    return row


def _component_row(row: hardware.Row) -> Gtk.Widget:
    item = Adw.ExpanderRow(title=row.title) if row.details else Adw.ActionRow(title=row.title)
    item.set_use_markup(False)
    if row.subtitle:
        item.set_subtitle(row.subtitle)
    if row.icon:
        item.add_prefix(w.icon_image(row.icon, 24))
    for name, value in row.details:
        item.add_row(_detail_row(name, value))
    return item


class HardwarePage(Gtk.ScrolledWindow):
    def __init__(self, host) -> None:
        super().__init__(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.host = host
        self.sections: list[hardware.Section] = []
        self.modules: list[dict] | None = None
        self._loading = False
        self.box = w.page_box()
        self.set_child(Adw.Clamp(maximum_size=940, tightening_threshold=820, child=self.box))

    def reload(self) -> None:
        if self._loading:
            return
        self._loading = True
        modules = self.modules

        def work() -> None:
            try:
                sections = hardware.collect(modules)
            except Exception:
                sections = []
            GLib.idle_add(self._loaded, sections)

        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, sections: list[hardware.Section]) -> bool:
        self._loading = False
        self.sections = sections
        self._render()
        return GLib.SOURCE_REMOVE

    def _render(self) -> None:
        w.clear(self.box)
        if not self.sections:
            self.box.append(Adw.StatusPage(title="Não foi possível ler as peças", icon_name="computer-symbolic"))
            return
        self.box.append(self._header())
        for section in self.sections:
            self.box.append(self._group(section))

    def _header(self) -> Gtk.Widget:
        title, subtitle = _summary(self.sections)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        heading = w.heading(title, 2)
        heading.set_ellipsize(Pango.EllipsizeMode.END)
        texts.append(heading)
        texts.append(w.dim(subtitle))
        box.append(texts)

        copy = Gtk.Button(icon_name="edit-copy-symbolic", valign=Gtk.Align.CENTER,
                          tooltip_text="Copiar a lista inteira de componentes")
        copy.add_css_class("flat")
        copy.connect("clicked", lambda _b: self._copy())
        box.append(copy)
        return w.card(box)

    def _group(self, section: hardware.Section) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title=section.title)
        for row in section.rows:
            group.add(_component_row(row))
        if section.note == hardware.MODULES_NEED_ROOT:
            group.add(self._memory_modules_button())
        elif section.note == hardware.MODULES_UNREADABLE:
            group.add(Adw.ActionRow(title="Os slots de memória não puderam ser lidos",
                                    subtitle="A placa-mãe não informa esses dados ao sistema"))
        return group

    def _memory_modules_button(self) -> Gtk.Widget:
        row = Adw.ActionRow(
            title="Ver os pentes de memória",
            subtitle="Quantidade, slots, velocidade e fabricante. Só o administrador do sistema enxerga esses dados.",
            subtitle_lines=2)
        row.add_prefix(w.icon_image("application-x-firmware-symbolic", 24))
        button = Gtk.Button(label="Ver", valign=Gtk.Align.CENTER)
        button.add_css_class("pill")
        button.connect("clicked", lambda _b: self._load_memory_modules())
        row.add_suffix(button)
        return row

    def _load_memory_modules(self) -> None:
        def on_payload(payload: str) -> None:
            try:
                self.modules = json.loads(payload)
            except ValueError:
                self.modules = []
            self._reload_with_modules()

        def on_finish(ok: bool) -> None:
            if not ok:
                self._reload_with_modules()

        self.host.run_privileged(["memory-modules"], title="Lendo os pentes de memória",
                                 on_payload=on_payload, on_finish=on_finish)

    def _reload_with_modules(self) -> None:
        if self.modules is None:
            self.modules = []
        self.reload()

    def _copy(self) -> None:
        display = Gdk.Display.get_default()
        if display is not None:
            display.get_clipboard().set(full_text(self.sections))
            self.host.toast("Lista de componentes copiada.")
