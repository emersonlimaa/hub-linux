import gi
import pytest

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from mylinux import ui  # noqa: E402


@pytest.fixture
def style_manager():
    if Gdk.Display.get_default() is None and not Gtk.init_check():
        pytest.skip("GTK has no display")
    Adw.init()
    manager = Adw.StyleManager.get_default()
    before = manager.get_color_scheme()
    yield manager
    ui.reload_user_css(None)
    manager.set_color_scheme(before)


def test_reloaded_theme_follows_the_app_dark_mode_and_its_changes(style_manager, tmp_path):
    css = tmp_path / "mylinux.css"
    css.write_text("@media (prefers-color-scheme: light) { :root { --window-bg-color: #ffffff; } }\n")
    style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    ui.reload_user_css(css)
    assert ui._user_css.get_property("prefers-color-scheme") == Gtk.InterfaceColorScheme.DARK
    style_manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
    assert ui._user_css.get_property("prefers-color-scheme") == Gtk.InterfaceColorScheme.LIGHT
