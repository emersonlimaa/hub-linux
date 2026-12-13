from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from mylinux.webapps import model  # noqa: E402


def _flat_button(icon: str, tooltip: str, callback) -> Gtk.Button:
    button = Gtk.Button(icon_name=icon, valign=Gtk.Align.CENTER, tooltip_text=tooltip)
    button.add_css_class("flat")
    button.connect("clicked", lambda *_: callback())
    return button


class WebAppsPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Web apps", tag="webapps")
        self._window = window
        self._browsers = model.available_browsers()
        self._browser_keys = list(self._browsers)
        self._rows: list[Gtk.Widget] = []

        page = Adw.PreferencesPage()
        page.add(self._new_group())
        self._list = Adw.PreferencesGroup(title="Seus web apps")
        page.add(self._list)
        self._fill()

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(page)
        self.set_child(content)

    def _new_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Novo web app",
            description="O site abre numa janela própria, sem a barra do navegador, com ícone na grade de "
            "aplicativos e na dock. Precisa de um navegador da família Chromium (o Firefox não tem esse modo).",
        )
        self._name = Adw.EntryRow(title="Nome (ex.: YouTube Music)")
        self._url = Adw.EntryRow(title="Endereço (ex.: music.youtube.com)")
        self._browser = Adw.ComboRow(title="Navegador", model=Gtk.StringList.new(list(self._browsers.values())))
        self._create = Adw.ButtonRow(title="Criar web app")
        self._create.add_css_class("suggested-action")
        self._create.connect("activated", lambda *_: self._add())
        for row in (self._name, self._url, self._browser, self._create):
            group.add(row)
        if not self._browsers:
            self._create.set_sensitive(False)
            self._browser.set_subtitle("Nenhum navegador compatível instalado (Chrome, Chromium, Brave, Edge, Vivaldi)")
        return group

    def _app_row(self, app: model.WebApp) -> Adw.ActionRow:
        row = Adw.ActionRow(title=GLib.markup_escape_text(app.name), subtitle=GLib.markup_escape_text(app.url))
        image = Gtk.Image(pixel_size=32)
        if app.icon_path.exists():
            image.set_from_file(str(app.icon_path))
        row.add_prefix(image)
        row.add_suffix(_flat_button("media-playback-start-symbolic", "Abrir", lambda: self._launch(app)))
        row.add_suffix(_flat_button("user-trash-symbolic", "Apagar", lambda: self._remove(app)))
        return row

    def _fill(self) -> None:
        for row in self._rows:
            self._list.remove(row)
        apps = model.load()
        self._rows = [self._app_row(app) for app in apps]
        if not apps:
            self._rows = [Adw.ActionRow(title="Nenhum ainda", subtitle="Crie o primeiro aqui em cima.")]
        for row in self._rows:
            self._list.add(row)

    def _add(self) -> None:
        name, url = self._name.get_text(), self._url.get_text()
        if not url.strip():
            self._window.toast("Escreva o endereço do site")
            return
        browser = self._browser_keys[self._browser.get_selected()]
        self._create.set_sensitive(False)

        def work() -> None:
            try:
                app, error = model.create(name, url, browser), None
            except Exception as exc:
                app, error = None, exc
            GLib.idle_add(done, app, error)

        def done(app: model.WebApp | None, error: Exception | None) -> bool:
            self._create.set_sensitive(True)
            if error is not None:
                self._window.toast(f"Não consegui criar: {error}")
                return GLib.SOURCE_REMOVE
            self._name.set_text("")
            self._url.set_text("")
            self._fill()
            self._window.toast(f"“{app.name}” criado: já está na grade de aplicativos")
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _launch(self, app: model.WebApp) -> None:
        info = Gio.DesktopAppInfo.new_from_filename(str(model.APPS_DIR / app.desktop_id))
        if info is None:
            self._window.toast("O atalho sumiu; crie de novo")
            return
        info.launch([], None)

    def _remove(self, app: model.WebApp) -> None:
        model.remove(app)
        self._fill()
        self._window.toast(f"“{app.name}” apagado")
