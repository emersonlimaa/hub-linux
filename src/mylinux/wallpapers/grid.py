from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from mylinux.design.fixed_picture import FixedPicture  # noqa: E402

TILE_WIDTH, TILE_HEIGHT = 200, 112
TILE_SPACING = 10
MIN_COLUMNS, MAX_COLUMNS = 2, 12
THUMB_WORKERS = 4


def packed_width(available: int, item: int, spacing: int, min_columns: int, max_columns: int) -> int:
    fitting = (available + spacing) // (item + spacing)
    columns = max(min_columns, min(max_columns, fitting))
    return min(available, columns * item + (columns - 1) * spacing)


class PackedFlowBox(Gtk.FlowBox):
    __gtype_name__ = "MyLinuxPackedFlowBox"

    def _packed(self, available: int) -> int:
        first = self.get_child_at_index(0)
        if first is None or available <= 0:
            return available
        item = first.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        return packed_width(available, item, self.get_column_spacing(),
                            self.get_min_children_per_line(), self.get_max_children_per_line())

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.VERTICAL and for_size >= 0:
            for_size = self._packed(for_size)
        minimum, natural, minimum_baseline, natural_baseline = Gtk.FlowBox.do_measure(self, orientation, for_size)
        if orientation == Gtk.Orientation.HORIZONTAL:
            return minimum, natural, -1, -1
        return minimum, natural, minimum_baseline, natural_baseline

    def do_size_allocate(self, width, height, baseline) -> None:
        Gtk.FlowBox.do_size_allocate(self, self._packed(width), height, baseline)


class Grid:
    def __init__(self, on_click) -> None:
        self._on_click = on_click
        self._pool = ThreadPoolExecutor(max_workers=THUMB_WORKERS)
        self.widget = PackedFlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            homogeneous=True,
            min_children_per_line=MIN_COLUMNS,
            max_children_per_line=MAX_COLUMNS,
            column_spacing=TILE_SPACING,
            row_spacing=TILE_SPACING,
        )
        self.widget.add_css_class("ml-wallpaper-grid")

    def clear(self) -> None:
        self.widget.remove_all()

    def add(self, data, tooltip: str, load_thumb) -> None:
        picture = FixedPicture(TILE_WIDTH, TILE_HEIGHT)
        button = Gtk.Button(child=picture, tooltip_text=tooltip, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        button.add_css_class("ml-wallpaper")
        button.add_css_class("flat")
        button.connect("clicked", lambda b: self._on_click(data, b))
        self.widget.append(button)

        def work() -> None:
            try:
                path = load_thumb()
            except Exception:
                return
            GLib.idle_add(lambda: (picture.set_filename(str(path)), False)[1])

        self._pool.submit(work)
