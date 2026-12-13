import pytest
from PIL import Image

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from mylinux.design.data import Music  # noqa: E402
from mylinux.home.music_card import COVER_SIZE, MusicCard  # noqa: E402


@pytest.fixture
def music_card():
    if Gdk.Display.get_default() is None and not Gtk.init_check():
        pytest.skip("GTK has no display")
    Adw.init()
    return MusicCard(lambda: None)


def measured_size(widget: Gtk.Widget) -> tuple[int, int]:
    width = widget.measure(Gtk.Orientation.HORIZONTAL, -1)
    height = widget.measure(Gtk.Orientation.VERTICAL, -1)
    return width[1], height[1]


@pytest.mark.parametrize("image_size", [(320, 320), (1200, 600), (40, 90), (3000, 3000)])
def test_cover_stays_a_small_square_whatever_the_image_size(music_card, tmp_path, image_size):
    cover = tmp_path / "cover.png"
    Image.new("RGB", image_size, "purple").save(cover)
    music_card.show(Music("Faixa", "Artista", "Player", True, str(cover)), None)

    assert music_card.cover.get_paintable() is not None
    assert measured_size(music_card.cover) == (COVER_SIZE, COVER_SIZE)
    assert measured_size(music_card.cover.get_parent()) == (COVER_SIZE, COVER_SIZE)


def test_cover_keeps_its_size_without_music(music_card):
    music_card.show(None, None)

    assert music_card.cover.get_paintable() is None
    assert measured_size(music_card.cover) == (COVER_SIZE, COVER_SIZE)
