from __future__ import annotations

import os
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk, Pango  # noqa: E402

from ..core import scanner  # noqa: E402
from ..util import fmt_bytes, fmt_elapsed, fmt_int, fmt_pct, shorten_path  # noqa: E402
from . import widgets as w  # noqa: E402

TARGETS = "targets"
SCANNING = "scanning"
RESULTS = "results"


def _banner(title: str) -> Adw.Banner:
    banner = Adw.Banner(title=title)
    banner.set_revealed(True)
    return banner


def _category_row(total: scanner.CategoryTotal, frac: float) -> Adw.ActionRow:
    category = scanner.CATEGORIES[total.key]
    row = Adw.ActionRow(title=category.label, subtitle_lines=2,
                        subtitle=f"{fmt_bytes(total.size)} · {fmt_int(total.files)} arquivos · "
                                 f"{category.description}")
    row.add_prefix(w.Swatch(category.color, 16))
    right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, valign=Gtk.Align.CENTER)
    share = Gtk.Label(label=fmt_pct(frac, 1), xalign=1)
    share.add_css_class("title-4")
    share.add_css_class("numeric")
    right.append(share)
    meter = w.BarMeter(height=6, color=category.color)
    meter.set_size_request(130, -1)
    meter.update(frac)
    right.append(meter)
    row.add_suffix(right)
    return row


class StoragePage(Gtk.Box):
    def __init__(self, host) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.host = host
        self.result: scanner.ScanResult | None = None
        self.cancel = threading.Event()
        self._scanning = False

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        self.stack.add_named(self._build_targets(), TARGETS)
        self.stack.add_named(self._build_progress(), SCANNING)
        self.stack.add_named(self._build_results(), RESULTS)
        self.append(self.stack)
        self.stack.set_visible_child_name(TARGETS)
        self._add_suggested_targets()

    def _build_targets(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        w.set_margins(box, 24)
        box.set_margin_start(14)
        box.set_margin_end(14)

        title = w.heading("O que tem dentro do seu disco", 2)
        title.set_halign(Gtk.Align.CENTER)
        box.append(title)
        intro = w.dim("Escolha onde olhar. A análise só mede o tamanho dos arquivos: nunca abre o conteúdo deles.",
                      caption=False)
        intro.set_halign(Gtk.Align.CENTER)
        intro.set_justify(Gtk.Justification.CENTER)
        box.append(intro)

        self.targets_group = Adw.PreferencesGroup()
        box.append(self.targets_group)

        other = Adw.PreferencesGroup()
        row = Adw.ActionRow(title="Escolher outra pasta…", subtitle="Analisa qualquer lugar do computador",
                            activatable=True)
        row.add_prefix(w.icon_image("folder-open-symbolic", 24))
        row.connect("activated", lambda _r: self._choose_folder())
        other.add(row)
        box.append(other)
        return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=Adw.Clamp(maximum_size=760, child=box))

    def _add_suggested_targets(self) -> None:
        for target in scanner.suggested_targets():
            row = Adw.ActionRow(title=target.title, subtitle=target.subtitle, activatable=True)
            row.add_prefix(w.icon_image(target.icon, 28))
            if target.needs_root:
                switch = Gtk.Switch(active=False, valign=Gtk.Align.CENTER,
                                    tooltip_text="Inclui as pastas do sistema; pede senha")
                hint = Gtk.Label(label="com senha", valign=Gtk.Align.CENTER)
                hint.add_css_class("caption")
                hint.add_css_class("dim-label")
                row.add_suffix(hint)
                row.add_suffix(switch)
                row.connect("activated", lambda _r, path=target.path, switch=switch:
                            self.start_scan(path, as_root=switch.get_active()))
            else:
                row.connect("activated", lambda _r, path=target.path: self.start_scan(path))
                row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
            self.targets_group.add(row)

    def _choose_folder(self) -> None:
        dialog = Gtk.FileDialog(title="Escolher pasta para analisar",
                                initial_folder=Gio.File.new_for_path(os.path.expanduser("~")))

        def done(chooser, result) -> None:
            try:
                folder = chooser.select_folder_finish(result)
            except GLib.Error:
                return
            if folder and folder.get_path():
                self.start_scan(folder.get_path())

        dialog.select_folder(self.get_root(), None, done)

    def _build_progress(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, valign=Gtk.Align.CENTER,
                      halign=Gtk.Align.CENTER, margin_start=24, margin_end=24)
        spinner = Gtk.Spinner(spinning=True)
        spinner.set_size_request(52, 52)
        box.append(spinner)

        self.progress_title = w.heading("Analisando…", 3)
        self.progress_title.set_halign(Gtk.Align.CENTER)
        box.append(self.progress_title)

        self.progress_counts = Gtk.Label(label="—")
        self.progress_counts.add_css_class("title-1")
        self.progress_counts.add_css_class("numeric")
        box.append(self.progress_counts)

        self.progress_path = Gtk.Label(label="", max_width_chars=56, ellipsize=Pango.EllipsizeMode.MIDDLE)
        self.progress_path.add_css_class("caption")
        self.progress_path.add_css_class("dim-label")
        box.append(self.progress_path)

        hint = w.dim("A primeira análise é a mais demorada: o sistema precisa ler a lista de arquivos do disco.")
        hint.set_halign(Gtk.Align.CENTER)
        hint.set_justify(Gtk.Justification.CENTER)
        hint.set_max_width_chars(50)
        box.append(hint)

        button = Gtk.Button(label="Cancelar", halign=Gtk.Align.CENTER)
        button.add_css_class("pill")
        button.connect("clicked", lambda _b: self.cancel.set())
        box.append(button)
        return box

    def start_scan(self, path: str, *, as_root: bool = False) -> None:
        if self._scanning:
            return
        self._scanning = True
        self.cancel.clear()
        self.progress_title.set_label(f"Analisando {shorten_path(path)}")
        self.progress_counts.set_label("0 arquivos")
        self.progress_path.set_label("")
        self.stack.set_visible_child_name(SCANNING)
        if as_root:
            self._scan_as_root(path)
        else:
            self._scan_in_background(path)

    def rescan(self) -> None:
        if self.result:
            self.start_scan(self.result.root)

    def _scan_in_background(self, path: str) -> None:
        def progress(files: int, size: int, current: str) -> None:
            GLib.idle_add(self._show_progress, files, size, current)

        def work() -> None:
            try:
                result = scanner.scan(path, cancel=self.cancel, progress=progress)
            except Exception:
                GLib.idle_add(self._scan_failed)
                return
            GLib.idle_add(self._scan_done, result)

        threading.Thread(target=work, daemon=True).start()

    def _scan_as_root(self, path: str) -> None:
        received: list[scanner.ScanResult] = []

        def on_payload(payload: str) -> None:
            try:
                result = scanner.ScanResult.from_json(payload)
            except (ValueError, KeyError, TypeError):
                return
            result.as_root = True
            received.append(result)

        def on_status(text: str) -> None:
            counts, _, current = text.partition(" · ")
            self.progress_counts.set_label(counts)
            self.progress_path.set_label(current)

        def on_finish(ok: bool) -> None:
            if received:
                self._scan_done(received[0])
            elif ok:
                self._scan_failed()
            else:
                self._scan_cancelled()

        self.host.run_privileged(["scan", path], title=f"Analisando {shorten_path(path)}", silent=True,
                                 on_status=on_status, on_payload=on_payload, on_finish=on_finish)

    def _show_progress(self, files: int, size: int, current: str) -> bool:
        if self._scanning:
            self.progress_counts.set_label(f"{fmt_int(files)} arquivos · {fmt_bytes(size)}")
            self.progress_path.set_label(shorten_path(current, keep=4))
        return GLib.SOURCE_REMOVE

    def _scan_failed(self) -> bool:
        self._scan_cancelled()
        self.host.toast("Não foi possível analisar esta pasta.")
        return GLib.SOURCE_REMOVE

    def _scan_cancelled(self) -> bool:
        self._scanning = False
        self.stack.set_visible_child_name(TARGETS)
        return GLib.SOURCE_REMOVE

    def _scan_done(self, result: scanner.ScanResult) -> bool:
        self._scanning = False
        self.result = result
        self._render(result)
        self.stack.set_visible_child_name(RESULTS)
        return GLib.SOURCE_REMOVE

    def _build_results(self) -> Gtk.Widget:
        self.results_box = w.page_box()
        clamp = Adw.Clamp(maximum_size=940, tightening_threshold=820, child=self.results_box)
        return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=clamp)

    def _render(self, result: scanner.ScanResult) -> None:
        w.clear(self.results_box)
        self.results_box.append(self._header(result))
        self.results_box.append(self._share_bar(result))
        self.results_box.append(self._categories(result))

    def _header(self, result: scanner.ScanResult) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = w.heading(shorten_path(result.root, keep=2), 2)
        title.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        texts.append(title)
        detail = (f"{fmt_int(result.files)} arquivos em {fmt_int(result.dirs)} pastas · "
                  f"analisado em {fmt_elapsed(result.elapsed)}")
        if result.errors:
            detail += f" · {fmt_int(result.errors)} pastas sem permissão"
        texts.append(w.dim(detail))
        top.append(texts)
        total = Gtk.Label(label=fmt_bytes(result.size), xalign=1, valign=Gtk.Align.CENTER)
        total.add_css_class("title-1")
        total.add_css_class("numeric")
        top.append(total)
        box.append(top)

        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        other = Gtk.Button(label="Analisar outra pasta")
        other.connect("clicked", lambda _b: self.stack.set_visible_child_name(TARGETS))
        again = Gtk.Button(label="Analisar de novo")
        again.connect("clicked", lambda _b: self.start_scan(result.root))
        for button in (other, again):
            button.add_css_class("pill")
            buttons.append(button)
        box.append(buttons)

        if result.partial:
            box.append(_banner("Análise interrompida: os números estão incompletos."))
        elif result.errors and not result.as_root:
            box.append(_banner("Algumas pastas exigem administrador e ficaram de fora."))
        return w.card(box)

    def _share_bar(self, result: scanner.ScanResult) -> Gtk.Widget:
        total = result.size or 1
        bar = w.StackedBar(height=30)
        bar.set_parts([(c.size / total, scanner.CATEGORIES[c.key].color) for c in result.ordered_categories()])
        return w.card(bar)

    def _categories(self, result: scanner.ScanResult) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Por tipo de arquivo",
                                     description="Quanto cada tipo de conteúdo ocupa do total analisado")
        totals = result.ordered_categories()
        if not totals:
            group.add(Adw.ActionRow(title="Nenhum arquivo encontrado"))
        for total in totals:
            group.add(_category_row(total, total.size / (result.size or 1)))
        return group
