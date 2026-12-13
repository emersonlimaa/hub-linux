from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
from gi.repository import Adw, Gio, GLib, Graphene, Gsk, Gtk  # noqa: E402

from mylinux import service
from mylinux.mural.apply import render_and_apply
from mylinux.mural.config import Config
from mylinux.mural.layout import Monitor, bounding_box, read_monitors
from mylinux.ui import add_css

CSS = """
.ml-display-tile {
  padding: 0;
  border-radius: 8px;
  background: alpha(currentColor, 0.07);
  border: 1px solid alpha(currentColor, 0.18);
}
.ml-display-tile:hover { border-color: alpha(currentColor, 0.5); }
.ml-display-tile picture { border-radius: 7px; }
.ml-display-badge {
  margin: 6px;
  padding: 2px 7px;
  border-radius: 5px;
  background: alpha(black, 0.6);
  color: white;
  font-size: 0.8em;
}
.ml-display-hint { color: alpha(currentColor, 0.55); font-size: 0.85em; }
.ml-display-map { padding: 12px; }
"""
MIN_MAP_HEIGHT = 150
MAX_MAP_HEIGHT = 380
IMAGE_PATTERNS = ("*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp", "*.tif", "*.tiff")


class _MapLayout(Gtk.LayoutManager):
    def do_measure(self, widget, orientation, for_size):
        monitors = getattr(widget, "monitors", [])
        if not monitors:
            return (0, 0, -1, -1)

        _x, _y, box_w, box_h = bounding_box(monitors)

        if orientation == Gtk.Orientation.HORIZONTAL:
            return (240, 560, -1, -1)

        if for_size > 0:
            height = min(MAX_MAP_HEIGHT, max(1, round(for_size * box_h / box_w)))
            return (min(MIN_MAP_HEIGHT, height), height, -1, -1)

        return (MIN_MAP_HEIGHT, 280, -1, -1)

    def do_allocate(self, widget, width, height, baseline):
        monitors = getattr(widget, "monitors", [])
        tiles = getattr(widget, "tiles", {})
        if not monitors or not tiles:
            return

        origin_x, origin_y, box_w, box_h = bounding_box(monitors)
        scale = min(width / box_w, height / box_h)
        offset_x = (width - box_w * scale) / 2
        offset_y = (height - box_h * scale) / 2

        for monitor in monitors:
            tile = tiles.get(monitor.connector)
            if tile is None:
                continue

            point = Graphene.Point()
            point.init(
                offset_x + (monitor.x - origin_x) * scale,
                offset_y + (monitor.y - origin_y) * scale,
            )
            tile.allocate(
                max(1, round(monitor.width * scale)),
                max(1, round(monitor.height * scale)),
                -1,
                Gsk.Transform().translate(point),
            )


class MonitorMap(Gtk.Widget):
    def __init__(self, on_pick) -> None:
        super().__init__()
        self.set_layout_manager(_MapLayout())
        self._on_pick = on_pick
        self.monitors: list[Monitor] = []
        self.tiles: dict[str, Gtk.Widget] = {}

    def update(self, monitors: list[Monitor], wallpapers: dict[str, str]) -> None:
        for tile in self.tiles.values():
            tile.unparent()
        self.tiles = {}
        self.monitors = monitors

        for monitor in monitors:
            self.tiles[monitor.connector] = self._build_tile(
                monitor, wallpapers.get(monitor.connector)
            )

        self.queue_resize()

    def _build_tile(self, monitor: Monitor, source: str | None) -> Gtk.Widget:
        overlay = Gtk.Overlay()

        if source and Path(source).is_file():
            picture = Gtk.Picture.new_for_filename(source)
            picture.set_content_fit(Gtk.ContentFit.COVER)
            picture.set_can_shrink(True)
            overlay.set_child(picture)
        else:
            hint = Gtk.Label(label="clique para escolher", wrap=True)
            hint.add_css_class("ml-display-hint")
            hint.set_valign(Gtk.Align.CENTER)
            overlay.set_child(hint)

        badge = Gtk.Label(label=monitor.connector + (" ·" if monitor.primary else ""))
        badge.add_css_class("ml-display-badge")
        badge.set_halign(Gtk.Align.START)
        badge.set_valign(Gtk.Align.START)
        overlay.add_overlay(badge)

        button = Gtk.Button(child=overlay)
        button.add_css_class("ml-display-tile")
        button.set_tooltip_text(f"{monitor.label} — {monitor.width}×{monitor.height}")
        button.connect("clicked", lambda _b, m=monitor: self._on_pick(m))
        button.set_parent(self)
        return button

    def do_unroot(self) -> None:
        for tile in self.tiles.values():
            tile.unparent()
        self.tiles = {}
        Gtk.Widget.do_unroot(self)


class MuralPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Mural", tag="mural")
        add_css(CSS)

        self._window = window
        self._config = Config.load()
        self._monitors: list[Monitor] = []
        self._rows: list[Adw.ActionRow] = []

        header = Adw.HeaderBar()

        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Reler telas")
        refresh.connect("clicked", lambda *_: self._reload())
        header.pack_start(refresh)

        self._apply_button = Gtk.Button(label="Aplicar")
        self._apply_button.add_css_class("suggested-action")
        self._apply_button.connect("clicked", lambda *_: self._apply())
        header.pack_end(self._apply_button)

        self._map = MonitorMap(self._pick_image)

        page = Adw.PreferencesPage()

        map_group = Adw.PreferencesGroup(
            title="Telas",
            description="Clique numa tela para escolher a imagem dela.",
        )
        frame = Gtk.Frame()
        frame.add_css_class("ml-display-map")
        frame.set_child(self._map)
        map_group.add(frame)
        page.add(map_group)

        self._rows_group = Adw.PreferencesGroup(title="Imagens")
        page.add(self._rows_group)

        service_group = Adw.PreferencesGroup(
            title="Em segundo plano",
            description=(
                "Quando você move, gira ou liga um monitor, a imagem montada deixa "
                "de servir: ela foi feita para o arranjo antigo. Com isto ligado, "
                "ela é refeita sozinha."
            ),
        )
        self._service_row = Adw.SwitchRow(title="Refazer ao mudar o arranjo de telas")
        self._service_row.connect("notify::active", self._toggle_service)
        service_group.add(self._service_row)
        page.add(service_group)

        content = Adw.ToolbarView()
        content.add_top_bar(header)
        content.set_content(page)
        self.set_child(content)

        self._reload()
        self._sync_service_switch()

    def _reload(self) -> None:
        try:
            self._monitors = read_monitors()
        except Exception as exc:
            self._toast(f"Não consegui ler as telas: {exc}")
            return

        self._config = Config.load()
        self._refresh_views()

    def _refresh_views(self) -> None:
        self._map.update(self._monitors, self._config.wallpapers)

        for row in self._rows:
            self._rows_group.remove(row)
        self._rows = []

        for monitor in self._monitors:
            chosen = self._config.wallpapers.get(monitor.connector)
            row = Adw.ActionRow(
                title=monitor.label,
                subtitle=(
                    Path(chosen).name
                    if chosen
                    else f"{monitor.width}×{monitor.height} — sem imagem"
                ),
            )

            choose = Gtk.Button(label="Escolher", valign=Gtk.Align.CENTER)
            choose.connect("clicked", lambda _b, m=monitor: self._pick_image(m))
            row.add_suffix(choose)

            if chosen:
                clear = Gtk.Button(
                    icon_name="edit-clear-symbolic",
                    tooltip_text="Remover",
                    valign=Gtk.Align.CENTER,
                )
                clear.add_css_class("flat")
                clear.connect("clicked", lambda _b, m=monitor: self._clear(m))
                row.add_suffix(clear)

            self._rows_group.add(row)
            self._rows.append(row)

    def _pick_image(self, monitor: Monitor) -> None:
        image_filter = Gtk.FileFilter(name="Imagens")
        for pattern in IMAGE_PATTERNS:
            image_filter.add_pattern(pattern)

        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(image_filter)

        dialog = Gtk.FileDialog(title=f"Imagem para {monitor.connector}", filters=filters)
        dialog.open(self._window, None, self._on_image_chosen, monitor)

    def _on_image_chosen(self, dialog, result, monitor: Monitor) -> None:
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return

        if file is None or (path := file.get_path()) is None:
            return

        self._config.wallpapers[monitor.connector] = path
        self._config.save()
        self._refresh_views()

    def _clear(self, monitor: Monitor) -> None:
        self._config.wallpapers.pop(monitor.connector, None)
        self._config.save()
        self._refresh_views()

    def _apply(self) -> None:
        self._apply_button.set_sensitive(False)
        try:
            render_and_apply(self._config, self._monitors)
        except Exception as exc:
            self._toast(str(exc))
        else:
            self._toast("Papel de parede aplicado")
        finally:
            self._apply_button.set_sensitive(True)

    def _sync_service_switch(self) -> None:
        self._service_row.handler_block_by_func(self._toggle_service)
        self._service_row.set_active(self._config.auto)
        self._service_row.handler_unblock_by_func(self._toggle_service)

    def _toggle_service(self, row, _pspec) -> None:
        self._config.auto = row.get_active()
        self._config.save()
        self._toast(service.sync())

    def _toast(self, message: str) -> None:
        self._window.toast(message)
