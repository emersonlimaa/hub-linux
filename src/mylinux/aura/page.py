from __future__ import annotations

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

from mylinux import __version__
from mylinux.aura import active, library, paths
from mylinux.aura.library import Item
from mylinux.aura.settings import FRAME_RATES, Settings
from mylinux.ui import add_css

WIDTH = 1100
THUMBNAIL = (256, 144)
STATE_REFRESH_MS = 1500
VIDEO_TYPES = ["video/mp4", "video/webm", "video/x-matroska", "video/quicktime"]
PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"]
TRANSFORM_LABEL = "Transformar uma foto"

CSS = """
.ml-aura-card { padding: 0; border-radius: 12px; border: 1px solid alpha(currentColor, 0.14);
  background: alpha(currentColor, 0.03); }
.ml-aura-card:hover { background: alpha(currentColor, 0.07); }
.ml-aura-card.in-use { border-color: @accent_color; box-shadow: inset 0 0 0 1px @accent_color; }
.ml-aura-thumbnail { border-radius: 11px 11px 0 0; background: alpha(currentColor, 0.08); }
.ml-aura-name { font-weight: 600; }
.ml-aura-tag { font-size: smaller; padding: 0 8px; border-radius: 999px; border: 1px solid alpha(currentColor, 0.22); }
.ml-aura-tag.in-use { border-color: @accent_color; color: @accent_color; }
.ml-aura-state { padding: 6px 8px 6px 14px; border-radius: 10px; border: 1px solid alpha(currentColor, 0.14); }
.ml-aura-state.paused { border-color: alpha(@warning_color, 0.6); }
.ml-aura-state.error { border-color: alpha(@error_color, 0.7); }
flowbox.ml-aura-grid > flowboxchild { padding: 0; }
"""

ANIMATED_NOTE = (
    "Fundos que se mexem e seguem o mouse. Um clique põe no fundo da tela; o fundo para sozinho quando uma janela "
    "maximizada, a tela cheia ou um jogo cobre a área de trabalho."
)
MUSIC_NOTE = (
    "Reagem ao som que está tocando. Enquanto o MyLinux escuta o som do PC, o GNOME mostra o ícone de gravação na "
    "barra de cima; ele só escuta com um player tocando."
)
PHOTOS_NOTE = (
    "A profundidade da foto sai da IA de imagem deste PC (Depth Anything, na placa de vídeo). No fundo, o que está "
    "perto acompanha o mouse e o que está longe vai ao contrário. Na primeira vez, Preparar baixa o PyTorch e o "
    "modelo (alguns GB)."
)
PREPARE_LABEL = "Preparar"


def _video_folder_label() -> str:
    return f"{paths.VIDEO_FOLDER.parent.name}/{paths.VIDEO_FOLDER.name}"


def _thumbnail(item: Item) -> Gtk.Widget:
    if item.thumbnail and item.thumbnail.exists():
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(item.thumbnail), THUMBNAIL[0], THUMBNAIL[1], True)
            picture = Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))
        except GLib.Error:
            picture = Gtk.Picture.new_for_filename(str(item.thumbnail))
        picture.set_content_fit(Gtk.ContentFit.COVER)
        picture.set_can_shrink(True)
    else:
        picture = Gtk.Image.new_from_icon_name("image-x-generic-symbolic")
        picture.set_pixel_size(32)
        picture.add_css_class("dim-label")
    picture.set_size_request(*THUMBNAIL)
    picture.add_css_class("ml-aura-thumbnail")
    return picture


def _tag(text: str, in_use: bool = False) -> Gtk.Label:
    tag = Gtk.Label(label=text)
    tag.add_css_class("ml-aura-tag")
    if in_use:
        tag.add_css_class("in-use")
    return tag


def _title_line(item: Item, in_use: bool, extra: Gtk.Widget | None) -> Gtk.Box:
    line = Gtk.Box(spacing=8)
    name = Gtk.Label(label=item.name, xalign=0, hexpand=True, ellipsize=3, max_width_chars=18)
    name.add_css_class("ml-aura-name")
    line.append(name)
    if in_use:
        line.append(_tag("Em uso", in_use=True))
    elif item.music:
        line.append(_tag("Música"))
    if extra is not None:
        line.append(extra)
    return line


def _card(item: Item, in_use: bool, on_use, extra: Gtk.Widget | None = None) -> Gtk.Widget:
    texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=10, margin_bottom=12,
                    margin_start=12, margin_end=12)
    texts.append(_title_line(item, in_use, extra))
    if item.description and item.type != library.PHOTO3D:
        description = Gtk.Label(label=item.description, xalign=0, wrap=True, lines=2, ellipsize=3,
                                max_width_chars=26, width_chars=20)
        description.add_css_class("dim-label")
        description.add_css_class("caption")
        texts.append(description)

    body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    body.append(_thumbnail(item))
    body.append(texts)

    button = Gtk.Button(child=body, tooltip_text=f"Pôr {item.name} no fundo")
    button.add_css_class("flat")
    button.add_css_class("ml-aura-card")
    if in_use:
        button.add_css_class("in-use")
    button.connect("clicked", lambda *_: on_use(item))
    return button


def _grid() -> Gtk.FlowBox:
    return Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, column_spacing=14, row_spacing=14,
                       min_children_per_line=1, max_children_per_line=6, valign=Gtk.Align.START,
                       css_classes=["ml-aura-grid"])


def _clamped(child: Gtk.Widget) -> Adw.Clamp:
    return Adw.Clamp(maximum_size=WIDTH, tightening_threshold=WIDTH - 200, child=child)


def _page(*children: Gtk.Widget) -> Gtk.Widget:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin_top=12, margin_bottom=24,
                  margin_start=12, margin_end=12)
    for child in children:
        box.append(child)
    return Gtk.ScrolledWindow(child=_clamped(box), vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)


def _note(text: str) -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=0, wrap=True)
    label.add_css_class("dim-label")
    return label


def _file_filters(name: str, mime_types: list[str]) -> Gio.ListStore:
    file_filter = Gtk.FileFilter(name=name)
    for mime_type in mime_types:
        file_filter.add_mime_type(mime_type)
    filters = Gio.ListStore.new(Gtk.FileFilter)
    filters.append(file_filter)
    return filters


def _choose_file(parent, title: str, filters: Gio.ListStore, on_chosen) -> None:
    dialog = Gtk.FileDialog(title=title, filters=filters)

    def chosen(source, result) -> None:
        try:
            file = source.open_finish(result)
        except GLib.Error:
            return
        if file is not None and file.get_path():
            on_chosen(Path(file.get_path()))

    dialog.open(parent, None, chosen)


class AuraPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Fundo vivo", tag="aura")
        add_css(CSS)
        self._window = window
        self._settings = Settings.load()
        self._in_use: str | None = None
        self._busy = False
        self._making_thumbnails = False
        self._clock = 0
        self._grids: dict[str, Gtk.FlowBox] = {}
        self._empty: dict[str, Gtk.Widget] = {}

        self._stack = Adw.ViewStack()
        self._stack.add_titled_with_icon(self._list_tab("animated", ANIMATED_NOTE), "animated", "Animados",
                                         "media-playlist-shuffle-symbolic")
        self._stack.add_titled_with_icon(self._list_tab("music", MUSIC_NOTE), "music", "Música",
                                         "audio-x-generic-symbolic")
        self._stack.add_titled_with_icon(self._videos_tab(), "videos", "Vídeos", "video-x-generic-symbolic")
        self._stack.add_titled_with_icon(self._photos_tab(), "photos", "Fotos em 3D", "image-x-generic-symbolic")
        self._stack.add_titled_with_icon(self._settings_tab(), "settings", "Ajustes", "emblem-system-symbolic")

        header = Adw.HeaderBar(title_widget=Adw.ViewSwitcher(stack=self._stack, policy=Adw.ViewSwitcherPolicy.WIDE))
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(_clamped(self._state_bar()))
        content.append(self._stack)

        body = Adw.ToolbarView()
        body.add_top_bar(header)
        body.set_content(content)
        self.set_child(body)

        self._reload()
        self._refresh_state()
        self.connect("map", lambda *_: self._watch(True))
        self.connect("unmap", lambda *_: self._watch(False))

    def _state_bar(self) -> Gtk.Box:
        self._state_label = Gtk.Label(xalign=0, wrap=True, hexpand=True, valign=Gtk.Align.CENTER)
        self._stop_button = Gtk.Button(label="Parar", tooltip_text="Voltar ao papel de parede comum",
                                       valign=Gtk.Align.CENTER)
        self._stop_button.connect("clicked", lambda *_: self._stop())
        self._state_box = Gtk.Box(spacing=12, margin_top=6, margin_start=12, margin_end=12)
        self._state_box.add_css_class("ml-aura-state")
        self._state_box.append(self._state_label)
        self._state_box.append(self._stop_button)
        return self._state_box

    def _watch(self, on: bool) -> None:
        if self._clock:
            GLib.source_remove(self._clock)
            self._clock = 0
        if on:
            self._refresh_state()
            self._clock = GLib.timeout_add(STATE_REFRESH_MS, self._refresh_state)

    def _list_tab(self, key: str, text: str) -> Gtk.Widget:
        grid = _grid()
        self._grids[key] = grid
        return _page(_note(text), grid)

    def _videos_tab(self) -> Gtk.Widget:
        add = Gtk.Button(label="Adicionar vídeo")
        add.add_css_class("suggested-action")
        add.connect("clicked", lambda *_: self._choose_video())
        folder = Gtk.Button(label=f"Abrir a pasta {_video_folder_label()}")
        folder.connect("clicked", lambda *_: self._open_video_folder())
        buttons = Gtk.Box(spacing=10)
        buttons.append(add)
        buttons.append(folder)
        grid = _grid()
        self._grids["videos"] = grid
        empty = Adw.StatusPage(icon_name="video-x-generic-symbolic", title="Nenhum vídeo ainda",
                               description=f"Ponha vídeos em {_video_folder_label()} ou adicione de outra pasta. "
                                           "O vídeo toca sem som, em repetição, decodificado pela placa de vídeo.")
        self._empty["videos"] = empty
        return _page(buttons, empty, grid)

    def _photos_tab(self) -> Gtk.Widget:
        from mylinux.aura import photo3d

        ready = photo3d.available()
        self._transform = Gtk.Button(label=TRANSFORM_LABEL, halign=Gtk.Align.START, visible=ready)
        self._transform.add_css_class("suggested-action")
        self._transform.connect("clicked", lambda *_: self._choose_photo())
        self._prepare = Gtk.Button(label=PREPARE_LABEL, halign=Gtk.Align.START, visible=not ready)
        self._prepare.add_css_class("suggested-action")
        self._prepare.connect("clicked", lambda *_: self._prepare_photos())
        buttons = Gtk.Box(spacing=8)
        buttons.append(self._prepare)
        buttons.append(self._transform)
        grid = _grid()
        self._grids["photos"] = grid
        empty = Adw.StatusPage(icon_name="image-x-generic-symbolic", title="Nenhuma foto em 3D ainda",
                               description="Escolha uma foto: paisagem, rua ou retrato com fundo funcionam melhor.")
        self._empty["photos"] = empty
        return _page(buttons, _note(PHOTOS_NOTE), empty, grid)

    def _settings_tab(self) -> Gtk.Widget:
        page = Adw.PreferencesPage()
        page.add(self._drawing_group())
        page.add(self._pause_group())
        about = Adw.PreferencesGroup(title="Sobre")
        about.add(Adw.ActionRow(title="Aura, o fundo vivo do MyLinux",
                                subtitle=f"MyLinux {__version__}: a página e o motor que desenha vêm juntos"))
        page.add(about)
        return page

    def _drawing_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Desenho", description="Valem para todos os fundos e trocam na hora.")
        frames = Adw.ComboRow(title="Quadros por segundo", subtitle="30 basta para fundo e gasta metade da placa",
                              model=Gtk.StringList.new([str(rate) for rate in FRAME_RATES]))
        frames.set_selected(FRAME_RATES.index(self._settings.fps))
        frames.connect("notify::selected", lambda r, _p: self._change(fps=FRAME_RATES[r.get_selected()]))
        group.add(frames)
        mouse = Adw.SpinRow.new_with_range(0, 2, 0.1)
        mouse.set_title("Força do mouse")
        mouse.set_subtitle("0 desliga a reação ao mouse; 1 é o normal")
        mouse.set_digits(1)
        mouse.set_value(self._settings.mouse)
        mouse.connect("notify::value", lambda r, _p: self._change(mouse=round(r.get_value(), 1)))
        group.add(mouse)
        return group

    def _pause_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(title="Pausar sozinho", description="Com a área de trabalho coberta, o fundo "
                                                                        "para de desenhar e a placa descansa. Tela "
                                                                        "cheia sempre pausa.")
        maximized = Adw.SwitchRow(title="Com janela maximizada", active=self._settings.pause_maximized)
        maximized.connect("notify::active", lambda r, _p: self._change(pause_maximized=r.get_active()))
        group.add(maximized)
        game = Adw.SwitchRow(title="Com jogo da Steam aberto", active=self._settings.pause_game)
        game.connect("notify::active", lambda r, _p: self._change(pause_game=r.get_active()))
        group.add(game)
        return group

    def _listed_items(self) -> dict[str, list[Item]]:
        shaders = library.shaders()
        return {
            "animated": [item for item in shaders if not item.music],
            "music": [item for item in shaders if item.music],
            "videos": library.videos(),
            "photos": library.photos3d(),
        }

    def _remove_button(self, item: Item) -> Gtk.Widget:
        button = Gtk.Button(icon_name="list-remove-symbolic", tooltip_text="Tirar da lista (o arquivo fica)",
                            valign=Gtk.Align.CENTER)
        button.add_css_class("flat")
        button.add_css_class("circular")
        button.connect("clicked", lambda *_: self._remove_video(item))
        return button

    def _fill_grid(self, key: str, items: list[Item]) -> None:
        grid = self._grids[key]
        while (child := grid.get_first_child()) is not None:
            grid.remove(child)
        for item in items:
            removable = key == "videos" and item.path.parent != paths.VIDEO_FOLDER
            extra = self._remove_button(item) if removable else None
            grid.append(_card(item, item.id == self._in_use, self._use, extra))
        if key in self._empty:
            self._empty[key].set_visible(not items)
            grid.set_visible(bool(items))

    def _reload(self) -> None:
        self._in_use = (active.current() or {}).get("id")
        listed = self._listed_items()
        for key, items in listed.items():
            self._fill_grid(key, items)
        self._stop_button.set_sensitive(self._in_use is not None)
        self._make_video_thumbnails(listed["videos"])

    def _make_video_thumbnails(self, items: list[Item]) -> None:
        missing = [item for item in items if item.thumbnail is None]
        if not missing or self._making_thumbnails:
            return
        self._making_thumbnails = True

        def work() -> None:
            made = sum(1 for item in missing if library.video_thumbnail(item))
            GLib.idle_add(finish, made)

        def finish(made: int) -> bool:
            self._making_thumbnails = False
            if made:
                self._reload()
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()

    def _refresh_state(self) -> bool:
        state = active.state()
        self._state_label.set_label(state.describe())
        for css_class in ("paused", "error"):
            self._state_box.remove_css_class(css_class)
        if state.error or not state.engine:
            self._state_box.add_css_class("error")
        elif state.paused:
            self._state_box.add_css_class("paused")
        if (active.current() or {}).get("id") != self._in_use:
            self._reload()
        return GLib.SOURCE_CONTINUE

    def _alert(self, text: str) -> None:
        toast = getattr(self._window, "toast", None)
        if toast is not None:
            toast(text)

    def _use(self, item: Item) -> None:
        try:
            active.apply(item, self._settings)
        except (OSError, ValueError) as e:
            self._alert(f"Não deu: {e}")
            return
        self._reload()
        self._alert(f"{item.name} no fundo")

    def _stop(self) -> None:
        active.stop()
        self._reload()
        self._alert("Papel de parede comum de volta")

    def _change(self, **changes) -> None:
        for key, value in changes.items():
            setattr(self._settings, key, value)
        self._settings.save()
        active.reapply(self._settings)

    def _open_video_folder(self) -> None:
        paths.VIDEO_FOLDER.mkdir(parents=True, exist_ok=True)
        Gio.AppInfo.launch_default_for_uri(paths.VIDEO_FOLDER.as_uri(), None)

    def _choose_video(self) -> None:
        _choose_file(self.get_root(), "Adicionar vídeo", _file_filters("Vídeos", VIDEO_TYPES), self._add_video)

    def _add_video(self, file: Path) -> None:
        try:
            item = library.add_video(file)
        except (OSError, ValueError) as e:
            self._alert(f"Não deu: {e}")
            return
        self._reload()
        self._alert(f"{item.name} na lista")

    def _remove_video(self, item: Item) -> None:
        library.remove_video(item)
        self._reload()

    def _prepare_photos(self) -> None:
        from mylinux.aura import photo3d

        self._prepare.set_sensitive(False)
        said: list[str] = []

        def say(text: str) -> None:
            said.append(text)
            GLib.idle_add(lambda: (self._prepare.set_label(text[:1].upper() + text[1:]), GLib.SOURCE_REMOVE)[1])

        def work() -> None:
            GLib.idle_add(finish, photo3d.prepare(say))

        def finish(ok: bool) -> bool:
            self._prepare.set_sensitive(True)
            self._prepare.set_label(PREPARE_LABEL)
            self._prepare.set_visible(not ok)
            self._transform.set_visible(ok)
            self._alert("Fotos em 3D prontas" if ok else f"Não deu: {said[-1] if said else 'tente de novo'}")
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, name="mylinux-aura-prepare", daemon=True).start()

    def _choose_photo(self) -> None:
        if self._busy:
            return
        _choose_file(self.get_root(), TRANSFORM_LABEL, _file_filters("Fotos", PHOTO_TYPES), self._transform_photo)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._transform.set_sensitive(not busy)
        self._transform.set_label("Transformando…" if busy else TRANSFORM_LABEL)

    def _transform_photo(self, source: Path) -> None:
        from mylinux.aura.photo3d import Photo3DError, generate

        self._set_busy(True)

        def work() -> None:
            try:
                item, error = generate(source), None
            except Photo3DError as e:
                item, error = None, str(e)
            GLib.idle_add(finish, item, error)

        def finish(item: Item | None, error: str | None) -> bool:
            self._set_busy(False)
            if error:
                self._alert(f"Não deu: {error}")
            else:
                self._reload()
                self._alert(f"{item.name} pronta em 3D")
            return GLib.SOURCE_REMOVE

        threading.Thread(target=work, daemon=True).start()
