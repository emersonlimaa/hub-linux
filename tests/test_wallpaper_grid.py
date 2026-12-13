import pytest
from PIL import Image

gi = pytest.importorskip("gi")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from mylinux.wallpapers.grid import MAX_COLUMNS, TILE_HEIGHT, TILE_SPACING, TILE_WIDTH, Grid, packed_width  # noqa: E402

PAGE_WIDTH = 1224
TILE_COUNT = 9


def test_packed_width_fits_whole_tiles_with_the_spacing_between_them():
    assert packed_width(1224, 200, 10, 2, 12) == 5 * 200 + 4 * 10
    assert packed_width(1250, 200, 10, 2, 12) == 6 * 200 + 5 * 10
    assert packed_width(1249, 200, 10, 2, 12) == 5 * 200 + 4 * 10


def test_packed_width_keeps_the_column_limits():
    assert packed_width(5000, 200, 10, 2, 6) == 6 * 200 + 5 * 10
    assert packed_width(300, 200, 10, 2, 6) == 300
    assert packed_width(0, 200, 10, 2, 6) == 0


@pytest.fixture
def grid(tmp_path):
    if Gdk.Display.get_default() is None and not Gtk.init_check():
        pytest.skip("GTK has no display")
    thumb = tmp_path / "thumb.jpg"
    Image.new("RGB", (320, 180), "teal").save(thumb)
    grid = Grid(lambda _data, _button: None)
    for index in range(TILE_COUNT):
        grid.add(index, f"imagem {index}", lambda: thumb)
    grid._pool.shutdown(wait=True)
    while GLib.MainContext.default().iteration(False):
        pass
    return grid


def tile_pictures(grid: Grid) -> list[Gtk.Picture]:
    return [grid.widget.get_child_at_index(index).get_child().get_child() for index in range(TILE_COUNT)]


def test_tiles_keep_the_tile_size_once_the_thumbnails_load(grid):
    for picture in tile_pictures(grid):
        assert picture.get_paintable() is not None
        assert picture.measure(Gtk.Orientation.HORIZONTAL, -1)[1] == TILE_WIDTH
        assert picture.measure(Gtk.Orientation.VERTICAL, -1)[1] == TILE_HEIGHT


def test_tiles_are_packed_side_by_side(grid):
    box = grid.widget
    box.measure(Gtk.Orientation.HORIZONTAL, -1)
    height = box.measure(Gtk.Orientation.VERTICAL, PAGE_WIDTH)[1]
    box.allocate(PAGE_WIDTH, height, -1, None)

    children = [box.get_child_at_index(index) for index in range(TILE_COUNT)]
    lefts = [child.compute_bounds(box)[1].get_x() for child in children]
    tops = [child.compute_bounds(box)[1].get_y() for child in children]
    item = children[0].measure(Gtk.Orientation.HORIZONTAL, -1)[1]
    columns = min(MAX_COLUMNS, (PAGE_WIDTH + TILE_SPACING) // (item + TILE_SPACING))

    assert tops[:columns] == [tops[0]] * columns and tops[columns] > tops[0]
    assert [round(b - a) for a, b in zip(lefts, lefts[1:columns])] == [item + TILE_SPACING] * (columns - 1)
    assert columns >= 5


def test_grid_reports_no_horizontal_baseline(grid):
    assert tuple(grid.widget.do_measure(Gtk.Orientation.HORIZONTAL, -1))[2:] == (-1, -1)
