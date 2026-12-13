from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from mylinux import service
from mylinux.ui import add_css
from mylinux.wallpapers import online, shaped, thumbs
from mylinux.wallpapers.config import WallConfig, images
from mylinux.wallpapers.grid import Grid
from mylinux.widgets import shapes

CSS = """
.ml-wallpaper-grid { padding: 6px 0; }
.ml-wallpaper { padding: 0; border-radius: 10px; }
.ml-wallpaper picture { border-radius: 10px; }
.ml-wallpaper-busy { opacity: 0.5; }
.ml-shape-preview { border-radius: 10px; }
"""

PREVIEW_SIZE = (480, 270)
DEFAULT_SHAPE_SIZE = 60


def _run(work, done) -> None:
    def target() -> None:
        try:
            result, error = work(), None
        except Exception as exc:
            result, error = None, exc
        GLib.idle_add(lambda: (done(result, error), False)[1])

    threading.Thread(target=target, daemon=True).start()


class WallpapersPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Papéis de parede", tag="wallpapers")
        add_css(CSS)
        self._window = window
        self._config = WallConfig.load()
        self._online_page = 1
        self._shape_source: Path | None = None

        stack = Adw.ViewStack()
        stack.add_titled_with_icon(self._local_view(), "mine", "Meus", "folder-pictures-symbolic")
        stack.add_titled_with_icon(self._online_view(), "online", "On-line", "web-browser-symbolic")
        stack.add_titled_with_icon(self._auto_view(), "auto", "Automático", "media-playlist-shuffle-symbolic")
        stack.add_titled_with_icon(self._shape_view(), "shape", "Com forma", "image-x-generic-symbolic")
        stack.connect("notify::visible-child-name", self._on_tab)

        header = Adw.HeaderBar()
        header.set_title_widget(Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        content = Adw.ToolbarView()
        content.add_top_bar(header)
        content.set_content(stack)
        self.set_child(content)

        self._fill_local()

    def _on_tab(self, stack, _pspec) -> None:
        if stack.get_visible_child_name() == "online" and not self._online_loaded:
            self._search(reset=True)

    def _apply(self, path: Path, button: Gtk.Widget | None, message: str) -> None:
        from mylinux.wallpapers.apply import set_everywhere

        if button is not None:
            button.add_css_class("ml-wallpaper-busy")

        def done(_result, error) -> None:
            if button is not None:
                button.remove_css_class("ml-wallpaper-busy")
            self._window.toast(f"Não consegui trocar: {error}" if error else message)

        _run(lambda: set_everywhere(path), done)

    def _local_view(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        folder_group = Adw.PreferencesGroup()
        self._folder_row = Adw.ActionRow(title="Pasta", subtitle=str(self._config.folder_path))
        open_button = Gtk.Button(label="Abrir", valign=Gtk.Align.CENTER)
        open_button.connect("clicked", lambda *_: self._open_folder())
        change = Gtk.Button(label="Trocar", valign=Gtk.Align.CENTER)
        change.connect("clicked", lambda *_: self._pick_folder())
        self._folder_row.add_suffix(open_button)
        self._folder_row.add_suffix(change)
        folder_group.add(self._folder_row)
        page.add(folder_group)

        self._local_group = Adw.PreferencesGroup(
            title="Imagens", description="Clique numa imagem para usar em todas as telas."
        )
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Atualizar")
        refresh.add_css_class("flat")
        refresh.connect("clicked", lambda *_: self._fill_local())
        self._local_group.set_header_suffix(refresh)
        self._local_grid = Grid(lambda path, button: self._apply(path, button, "Papel de parede trocado"))
        self._local_empty = Gtk.Label(
            label="Nenhuma imagem nesta pasta. Baixe na aba On-line ou troque a pasta.", wrap=True
        )
        self._local_empty.add_css_class("dim-label")
        self._local_group.add(self._local_empty)
        self._local_group.add(self._local_grid.widget)
        page.add(self._local_group)
        return page

    def _fill_local(self) -> None:
        self._local_grid.clear()
        found = images(self._config.folder_path)
        self._local_empty.set_visible(not found)
        for path in found:
            self._local_grid.add(path, path.name, lambda p=path: thumbs.local(p))

    def _open_folder(self) -> None:
        folder = self._config.folder_path
        folder.mkdir(parents=True, exist_ok=True)
        Gtk.FileLauncher.new(Gio.File.new_for_path(str(folder))).launch(self._window, None, None)

    def _pick_folder(self) -> None:
        dialog = Gtk.FileDialog(title="Pasta dos papéis de parede")
        if self._config.folder_path.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(self._config.folder_path)))

        def chosen(dialog, result) -> None:
            try:
                folder = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if folder is None or folder.get_path() is None:
                return
            self._config = WallConfig.load()
            self._config.folder = folder.get_path()
            self._config.save()
            self._folder_row.set_subtitle(folder.get_path())
            self._fill_local()

        dialog.select_folder(self._window, None, chosen)

    def _online_view(self) -> Gtk.Widget:
        self._online_loaded = False
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(
            description="Imagens do Wallhaven e de coleções no GitHub. A imagem escolhida vai para a sua pasta e já "
            "vira o papel de parede."
        )
        self._source_keys = list(online.SOURCES)
        self._source = Adw.ComboRow(title="Fonte", model=Gtk.StringList.new(list(online.SOURCES.values())))
        self._source.connect("notify::selected", lambda *_: self._search(reset=True))
        group.add(self._source)
        self._query = Adw.EntryRow(title="Procurar (em inglês: mountain, city, anime...)", show_apply_button=True)
        self._query.connect("apply", lambda *_: self._search(reset=True))
        group.add(self._query)
        page.add(group)

        self._online_group = Adw.PreferencesGroup()
        self._online_status = Gtk.Label(wrap=True)
        self._online_status.add_css_class("dim-label")
        self._online_group.add(self._online_status)
        self._online_grid = Grid(self._download)
        self._online_group.add(self._online_grid.widget)
        page.add(self._online_group)

        more_group = Adw.PreferencesGroup()
        self._more = Adw.ButtonRow(title="Carregar mais")
        self._more.connect("activated", lambda *_: self._search(reset=False))
        more_group.add(self._more)
        page.add(more_group)
        return page

    def _search(self, reset: bool) -> None:
        self._online_loaded = True
        if reset:
            self._online_page = 1
            self._online_grid.clear()
        source = self._source_keys[self._source.get_selected()]
        query = self._query.get_text().strip()
        page = self._online_page
        self._online_status.set_label("Procurando…")
        self._online_status.set_visible(True)
        self._more.set_sensitive(False)

        def done(items, error) -> None:
            if error is not None:
                self._online_status.set_label(f"Sem conexão com a fonte: {error}")
                return
            if not items:
                self._online_status.set_label("Nada encontrado." if page == 1 else "Acabou a lista.")
                return
            self._online_status.set_visible(False)
            for item in items:
                tip = f"{item.name} · {item.resolution}" if item.name else item.resolution
                self._online_grid.add(item, tip, lambda i=item: thumbs.remote(i.thumb))
            self._online_page += 1
            self._more.set_sensitive(True)

        _run(lambda: online.fetch(source, query, page), done)

    def _download(self, item: online.Item, button: Gtk.Widget) -> None:
        from mylinux.wallpapers.apply import set_everywhere

        button.add_css_class("ml-wallpaper-busy")
        folder = self._config.folder_path

        def work() -> Path:
            path = online.download(item, folder)
            set_everywhere(path)
            return path

        def done(path, error) -> None:
            button.remove_css_class("ml-wallpaper-busy")
            if error is not None:
                self._window.toast(f"Não consegui baixar: {error}")
                return
            self._window.toast(f"Salvo em {folder.name} e aplicado")
            self._fill_local()

        _run(work, done)

    def _auto_view(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(
            title="Trocar sozinho", description="Usa as imagens da pasta de Meus. O serviço do MyLinux faz a troca."
        )
        rotate = Adw.SwitchRow(title="Trocar o papel de parede sozinho", active=self._config.rotate)
        rotate.connect("notify::active", lambda r, _p: self._set_auto(rotate=r.get_active()))
        group.add(rotate)

        interval = Adw.SpinRow.new_with_range(1, 1440, 5)
        interval.set_title("A cada (minutos)")
        interval.set_value(self._config.interval)
        interval.connect("notify::value", lambda r, _p: self._set_auto(interval=int(r.get_value())))
        group.add(interval)

        shuffle = Adw.SwitchRow(title="Ordem aleatória", subtitle="Desligado, segue a ordem dos nomes", active=self._config.shuffle)
        shuffle.connect("notify::active", lambda r, _p: self._set_auto(shuffle=r.get_active()))
        group.add(shuffle)

        now = Adw.ButtonRow(title="Trocar agora")
        now.connect("activated", lambda *_: self._change_now())
        group.add(now)
        page.add(group)
        return page

    def _set_auto(self, **changes) -> None:
        self._config = WallConfig.load()
        for key, value in changes.items():
            setattr(self._config, key, value)
        self._config.save()
        if "rotate" in changes:
            service.sync()

    def _change_now(self) -> None:
        from mylinux.wallpapers.watch import change_now

        def done(image, error) -> None:
            if error is not None:
                self._window.toast(f"Não consegui trocar: {error}")
            elif image is None:
                self._window.toast("A pasta não tem imagens")
            else:
                self._window.toast(f"Agora: {image.name}")

        _run(change_now, done)

    def _shape_view(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        group = Adw.PreferencesGroup(
            title="Papel de parede com forma",
            description="A imagem recortada numa forma, no meio de uma cor tirada dela.",
        )
        self._shape_image = Adw.ActionRow(title="Imagem", subtitle="nenhuma")
        choose = Gtk.Button(label="Escolher", valign=Gtk.Align.CENTER)
        choose.connect("clicked", lambda *_: self._pick_shape_image())
        self._shape_image.add_suffix(choose)
        group.add(self._shape_image)

        self._shape_keys = list(shaped.SHAPES)
        self._shape = Adw.ComboRow(title="Forma", model=Gtk.StringList.new(list(shaped.SHAPES.values())))
        self._shape.set_selected(self._shape_keys.index(shapes.COOKIE))
        self._shape.connect("notify::selected", lambda *_: self._preview_shape())
        group.add(self._shape)

        self._shape_size = Adw.SpinRow.new_with_range(20, 90, 5)
        self._shape_size.set_title("Tamanho (% da altura da tela)")
        self._shape_size.set_value(DEFAULT_SHAPE_SIZE)
        self._shape_size.connect("notify::value", lambda *_: self._preview_shape())
        group.add(self._shape_size)

        self._color_keys = list(shaped.COLORS)
        self._shape_color = Adw.ComboRow(title="Cor do fundo", model=Gtk.StringList.new(list(shaped.COLORS.values())))
        self._shape_color.connect("notify::selected", lambda *_: self._preview_shape())
        group.add(self._shape_color)
        page.add(group)

        preview_group = Adw.PreferencesGroup(title="Prévia")
        self._shape_preview = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True, height_request=270)
        self._shape_preview.add_css_class("ml-shape-preview")
        preview_group.add(self._shape_preview)
        page.add(preview_group)

        apply_group = Adw.PreferencesGroup()
        apply = Adw.ButtonRow(title="Usar como papel de parede")
        apply.add_css_class("suggested-action")
        apply.connect("activated", lambda *_: self._apply_shape())
        apply_group.add(apply)
        page.add(apply_group)

        found = images(self._config.folder_path)
        if found:
            self._set_shape_source(found[0])
        return page

    def _set_shape_source(self, path: Path) -> None:
        self._shape_source = path
        self._shape_image.set_subtitle(path.name)
        self._preview_shape()

    def _pick_shape_image(self) -> None:
        images_filter = Gtk.FileFilter(name="Imagens")
        images_filter.add_mime_type("image/*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(images_filter)
        dialog = Gtk.FileDialog(title="Imagem do papel com forma", filters=filters)

        def chosen(dialog, result) -> None:
            try:
                file = dialog.open_finish(result)
            except GLib.Error:
                return
            if file is not None and file.get_path():
                self._set_shape_source(Path(file.get_path()))

        dialog.open(self._window, None, chosen)

    def _shape_args(self) -> tuple:
        return (
            self._shape_keys[self._shape.get_selected()],
            int(self._shape_size.get_value()),
            self._color_keys[self._shape_color.get_selected()],
        )

    def _preview_shape(self) -> None:
        source = self._shape_source
        if source is None:
            return
        shape, size, color = self._shape_args()
        _run(
            lambda: shaped.compose(source, shape, size, color, *PREVIEW_SIZE, preview=True),
            lambda path, error: path and self._shape_preview.set_filename(str(path)),
        )

    def _apply_shape(self) -> None:
        from mylinux.mural.layout import read_monitors

        source = self._shape_source
        if source is None:
            self._window.toast("Escolha a imagem primeiro")
            return
        shape, size, color = self._shape_args()

        def work() -> Path:
            from mylinux.wallpapers.apply import set_everywhere

            monitors = read_monitors()
            primary = next((m for m in monitors if m.primary), monitors[0])
            width, height = round(primary.width * primary.scale), round(primary.height * primary.scale)
            path = shaped.compose(source, shape, size, color, width, height)
            set_everywhere(path)
            return path

        _run(work, lambda _p, error: self._window.toast(f"Não consegui: {error}" if error else "Papel com forma aplicado"))
