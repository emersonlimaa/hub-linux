from __future__ import annotations

import os
import threading
from collections.abc import Callable
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango

from mylinux.downloads import config, control, text
from mylinux.downloads.base import FAILED, PAUSE, REMOVE, RESUME, RUNNING, Download, DownloadsError
from mylinux.downloads.source import Reader, Snapshot, SourceStatus
from mylinux.ui import add_css

REFRESH_MS = 2000
SHOW_QUEUED = 50
SHOW_FINISHED = 50
INTRO = ("Conecte o qBittorrent, o Transmission ou o aria2, neste PC ou em outro da rede, para ver e controlar os "
         "downloads aqui.")

CSS = """
.ml-downloads-title { font-weight: 600; }
.ml-downloads-bar trough, .ml-downloads-bar progress { min-height: 6px; border-radius: 999px; }
"""

Action = Callable[[str, Download], None]


def _launch_folder(folder: str | None) -> None:
    if folder and os.path.isdir(folder):
        Gio.AppInfo.launch_default_for_uri(Gio.File.new_for_path(folder).get_uri(), None)


def _open_folder(folder: str | None, path: str | None = None) -> None:
    if not path or not os.path.exists(path):
        _launch_folder(folder)
        return
    uri = Gio.File.new_for_path(path).get_uri()

    def done(connection, result) -> None:
        try:
            connection.call_finish(result)
        except GLib.Error:
            _launch_folder(folder)

    Gio.DBus.session.call(
        "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1", "ShowItems",
        GLib.Variant("(ass)", ([uri], "")), None, Gio.DBusCallFlags.NONE, 3000, None, done,
    )


def _flat_button(icon: str, tooltip: str, clicked: Callable[[], None]) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: clicked())
    return button


def _set_class(widget: Gtk.Widget, name: str, on: bool) -> None:
    if on != widget.has_css_class(name):
        (widget.add_css_class if on else widget.remove_css_class)(name)


class DownloadRow(Gtk.ListBoxRow):
    def __init__(self, on_action: Action) -> None:
        super().__init__(activatable=False, selectable=False)
        self.download: Download | None = None
        self._on_action = on_action
        self._folder_checked: str | None = None

        self.title = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.title.add_css_class("ml-downloads-title")
        self.bar = Gtk.ProgressBar(valign=Gtk.Align.CENTER)
        self.bar.add_css_class("ml-downloads-bar")
        self.line = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.line.add_css_class("caption")
        self.line.add_css_class("numeric")
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5, hexpand=True, valign=Gtk.Align.CENTER)
        for widget in (self.title, self.bar, self.line):
            texts.append(widget)

        self.toggle = _flat_button("media-playback-pause-symbolic", "Pausar", self._toggle_clicked)
        self.remove = _flat_button("edit-delete-symbolic", "Tirar da lista (os arquivos ficam)",
                                   lambda: self._act(REMOVE))
        self.open = _flat_button("folder-open-symbolic", "Abrir a pasta", self._open_clicked)
        row = Gtk.Box(spacing=6, margin_top=10, margin_bottom=10, margin_start=12, margin_end=6)
        for widget in (texts, self.toggle, self.remove, self.open):
            row.append(widget)
        self.set_child(row)

    def update(self, download: Download) -> None:
        self.download = download
        if self.title.get_label() != download.title:
            self.title.set_label(download.title)
            self.title.set_tooltip_text(download.title)
        running = download.state == RUNNING
        self.bar.set_visible(running)
        if running:
            if download.fraction is None:
                self.bar.pulse()
            else:
                self.bar.set_fraction(download.fraction)
        line = " · ".join(part for part in (download.source_name, text.progress_line(download)) if part)
        if self.line.get_label() != line:
            self.line.set_label(line)
            self.line.set_tooltip_text(line)
        failed = download.state == FAILED
        _set_class(self.line, "error", failed)
        _set_class(self.line, "dim-label", not failed)
        self._show_actions(download.actions)
        self._show_folder(download.folder)

    def _show_actions(self, actions: tuple[str, ...]) -> None:
        self.toggle.set_visible(PAUSE in actions or RESUME in actions)
        if PAUSE in actions:
            self.toggle.set_icon_name("media-playback-pause-symbolic")
            self.toggle.set_tooltip_text("Pausar")
        elif RESUME in actions:
            self.toggle.set_icon_name("media-playback-start-symbolic")
            self.toggle.set_tooltip_text("Continuar")
        self.remove.set_visible(REMOVE in actions)

    def _show_folder(self, folder: str | None) -> None:
        if folder == self._folder_checked:
            return
        self._folder_checked = folder
        self.open.set_sensitive(bool(folder) and os.path.isdir(folder))
        self.open.set_tooltip_text(f"Abrir {folder}" if folder else "Pasta desconhecida")

    def _act(self, action: str) -> None:
        if self.download is not None:
            self._on_action(action, self.download)

    def _toggle_clicked(self) -> None:
        if self.download is not None:
            self._act(PAUSE if PAUSE in self.download.actions else RESUME)

    def _open_clicked(self) -> None:
        if self.download is not None:
            _open_folder(self.download.folder, self.download.path)


class Section:
    def __init__(self, title: str, empty: str | None, on_action: Action) -> None:
        self.title = title
        self._on_action = on_action
        self.group = Adw.PreferencesGroup(title=title)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list.add_css_class("boxed-list")
        if empty:
            placeholder = Gtk.Label(label=empty, margin_top=14, margin_bottom=14)
            placeholder.add_css_class("dim-label")
            self.list.set_placeholder(placeholder)
        self.group.add(self.list)
        self.more = Gtk.Label(xalign=0, margin_top=6, margin_start=6, visible=False)
        self.more.add_css_class("caption")
        self.more.add_css_class("dim-label")
        self.group.add(self.more)
        self._ids: list[str] = []
        self.rows: dict[str, DownloadRow] = {}

    def show(self, downloads: list[Download], limit: int) -> None:
        shown = downloads[:limit]
        ids = [download.id for download in shown]
        if ids != self._ids:
            for row in self.rows.values():
                if row.get_parent() is self.list:
                    self.list.remove(row)
            self.rows = {item_id: self.rows.get(item_id) or DownloadRow(self._on_action) for item_id in ids}
            for item_id in ids:
                self.list.append(self.rows[item_id])
            self._ids = ids
        for download in shown:
            self.rows[download.id].update(download)
        self.group.set_title(f"{self.title} ({len(downloads)})" if downloads else self.title)
        hidden = len(downloads) - len(shown)
        self.more.set_visible(hidden > 0)
        if hidden > 0:
            self.more.set_label(f"E mais {hidden}")


def _source_subtitle(status: SourceStatus) -> str:
    kind = config.KINDS[status.kind].title if status.kind in config.KINDS else status.kind
    if not status.online:
        return f"{kind} · {status.url} · {status.error or 'sem resposta'}"
    count = "nenhum download" if not status.count else f"{status.count} download{'s' if status.count != 1 else ''}"
    return f"{kind} · {status.url} · {count}"


class SourcesGroup:
    def __init__(self, on_remove: Callable[[str], None]) -> None:
        self._on_remove = on_remove
        self.group = Adw.PreferencesGroup(title="Gerenciadores de downloads")
        self.rows: dict[str, Adw.ActionRow] = {}

    def show(self, sources: list[SourceStatus]) -> None:
        self.group.set_visible(bool(sources))
        if [status.id for status in sources] != list(self.rows):
            for row in self.rows.values():
                self.group.remove(row)
            self.rows = {}
            for status in sources:
                row = Adw.ActionRow(subtitle_lines=2)
                row.add_suffix(_flat_button("user-trash-symbolic", "Tirar este gerenciador",
                                            lambda source_id=status.id: self._on_remove(source_id)))
                self.group.add(row)
                self.rows[status.id] = row
        for status in sources:
            row = self.rows[status.id]
            row.set_title(GLib.markup_escape_text(status.name))
            row.set_subtitle(GLib.markup_escape_text(_source_subtitle(status)))
            _set_class(row, "error", not status.online)


class SourceForm:
    def __init__(self, toast: Callable[[str], None], on_added: Callable[[], None], path: Path | None = None) -> None:
        self._toast = toast
        self._on_added = on_added
        self._path = path
        self._kinds = list(config.KINDS.values())
        self._busy = False
        self.group = Adw.PreferencesGroup(title="Adicionar gerenciador")
        self.kind_row = Adw.ComboRow(title="Programa", model=Gtk.StringList.new([kind.title for kind in self._kinds]))
        self.kind_row.connect("notify::selected", lambda *_: self._show_fields())
        self.group.add(self.kind_row)
        self.status_row = Adw.ActionRow(title="Conferir a conexão", subtitle_lines=3)
        self.check_button = Gtk.Button(label="Testar", valign=Gtk.Align.CENTER)
        self.check_button.connect("clicked", lambda *_: self.check())
        self.add_button = Gtk.Button(label="Adicionar", valign=Gtk.Align.CENTER)
        self.add_button.add_css_class("suggested-action")
        self.add_button.connect("clicked", lambda *_: self.add())
        self.status_row.add_suffix(self.check_button)
        self.status_row.add_suffix(self.add_button)
        self.entries: dict[str, Adw.EntryRow] = {}
        self._show_fields()

    @property
    def kind(self) -> str:
        return self._kinds[max(self.kind_row.get_selected(), 0)].kind

    def values(self) -> dict[str, str]:
        return {name: entry.get_text().strip() for name, entry in self.entries.items()}

    def _show_fields(self) -> None:
        for entry in self.entries.values():
            self.group.remove(entry)
        if self.status_row.get_parent() is not None:
            self.group.remove(self.status_row)
        self.entries = {}
        for field in config.connector_class(self.kind).fields:
            entry = Adw.PasswordEntryRow(title=field.label) if field.secret else Adw.EntryRow(title=field.label)
            if field.name == "url":
                entry.set_text(field.placeholder)
            self.group.add(entry)
            self.entries[field.name] = entry
        self.group.add(self.status_row)
        self.status_row.set_subtitle("")

    def _run(self, work: Callable[[], str], done: Callable[[], None] | None = None) -> None:
        if self._busy:
            return
        self._busy = True
        self.check_button.set_sensitive(False)
        self.add_button.set_sensitive(False)
        self.status_row.set_subtitle("Conectando…")

        def thread() -> None:
            try:
                message, ok = work(), True
            except DownloadsError as exc:
                message, ok = exc.message, False
            GLib.idle_add(finish, message, ok)

        def finish(message: str, ok: bool) -> bool:
            self._busy = False
            self.check_button.set_sensitive(True)
            self.add_button.set_sensitive(True)
            self.status_row.set_subtitle(GLib.markup_escape_text(message))
            if ok and done is not None:
                done()
            return False

        threading.Thread(target=thread, name="downloads-source", daemon=True).start()

    def check(self) -> None:
        kind, values = self.kind, self.values()

        def work() -> str:
            count = config.check(kind, values)
            return f"Conectado. {count} download{'s' if count != 1 else ''} na lista."

        self._run(work)

    def add(self) -> None:
        kind, values = self.kind, self.values()

        def work() -> str:
            connector = config.add(kind, values, self._path)
            return f"{connector.name} adicionado."

        def done() -> None:
            self._toast("Gerenciador adicionado")
            self._show_fields()
            self._on_added()

        self._run(work, done)


class DownloadsPage(Adw.NavigationPage):
    def __init__(self, window, reader: Reader | None = None, config_path: Path | None = None) -> None:
        super().__init__(title="Downloads", tag="downloads")
        add_css(CSS)
        self._window = window
        self._config_path = config_path
        self._reader = reader or Reader(config_path)
        self._timer = 0
        self._loading = False

        self.running = Section("Baixando", "Nada baixando agora", self._act)
        self.queued = Section("Na fila", None, self._act)
        self.finished = Section("Terminados", None, self._act)
        self.sources = SourcesGroup(self._remove_source)
        self.form = SourceForm(self._toast, self._changed, config_path)
        self.page = Adw.PreferencesPage()
        for group in (self.running.group, self.queued.group, self.finished.group, self.sources.group, self.form.group):
            self.page.add(group)

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(self.page)
        self.set_child(content)

        self.connect("map", lambda *_: self._watch(True))
        self.connect("unmap", lambda *_: self._watch(False))
        self.connect("destroy", lambda *_: self._watch(False))

    def _watch(self, on: bool) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if on:
            self.refresh()
            self._timer = GLib.timeout_add(REFRESH_MS, self._tick)

    def _tick(self) -> bool:
        self.refresh()
        return GLib.SOURCE_CONTINUE

    def _toast(self, message: str) -> None:
        if self._window is not None:
            self._window.toast(message)

    def refresh(self) -> None:
        if self._loading:
            return
        self._loading = True

        def work() -> None:
            snapshot = self._reader.read()
            GLib.idle_add(finish, snapshot)

        def finish(snapshot: Snapshot) -> bool:
            self._loading = False
            self.show(snapshot)
            return False

        threading.Thread(target=work, name="downloads-page", daemon=True).start()

    def show(self, snapshot: Snapshot) -> None:
        configured = snapshot.configured
        self.page.set_description("" if configured else INTRO)
        self.sources.show(snapshot.sources)
        self.running.group.set_visible(configured)
        self.running.show(snapshot.running, len(snapshot.running))
        waiting = snapshot.queued + snapshot.paused
        self.queued.show(waiting, SHOW_QUEUED)
        self.queued.group.set_visible(bool(waiting))
        self.finished.show(snapshot.finished, SHOW_FINISHED)
        self.finished.group.set_visible(bool(snapshot.finished))

    def _changed(self) -> None:
        self._reader.reload()
        self.refresh()

    def _run(self, work: Callable[[], str]) -> None:
        def thread() -> None:
            try:
                message = work()
            except DownloadsError as exc:
                message = exc.message
            GLib.idle_add(finish, message)

        def finish(message: str) -> bool:
            self._toast(message)
            self._changed()
            return False

        threading.Thread(target=thread, name="downloads-action", daemon=True).start()

    def _act(self, action: str, download: Download) -> None:
        self._run(lambda: control.act(self._reader, action, download.id))

    def _remove_source(self, source_id: str) -> None:
        def work() -> str:
            removed = config.remove(source_id, self._config_path)
            return "Gerenciador tirado da lista" if removed else "Esse gerenciador já não estava na lista"

        self._run(work)
