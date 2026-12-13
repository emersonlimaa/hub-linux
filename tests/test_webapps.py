import pytest
from gi.repository import GLib
from PIL import Image

from mylinux.webapps import model as webapps


def test_normalize_url():
    assert webapps.normalize_url("music.youtube.com") == "https://music.youtube.com/"
    assert webapps.normalize_url("http://example.com/app?x=1") == "http://example.com/app?x=1"
    with pytest.raises(ValueError):
        webapps.normalize_url("ftp://example.com")
    with pytest.raises(ValueError):
        webapps.normalize_url("https://")


def test_slug_and_window_class():
    assert webapps.slugify("YouTube Música!") == "youtube-musica"
    assert webapps.slugify("***") == "site"
    assert webapps.window_class("https://web.whatsapp.com/", "google-chrome") == "chrome-web.whatsapp.com__-Default"
    assert webapps.window_class("https://example.com/app/", "brave-browser") == "brave-example.com__app_-Default"


def test_desktop_entry_quotes_the_url():
    app = webapps.WebApp("test", "Test", 'https://example.com/a?b=1&c=50%"x', "google-chrome")
    text = webapps.desktop_entry(app)
    keyfile = GLib.KeyFile()
    keyfile.load_from_data(text, len(text.encode()), GLib.KeyFileFlags.NONE)
    exec_line = keyfile.get_string("Desktop Entry", "Exec")
    assert exec_line.startswith('google-chrome "--app=https://example.com/a?b=1&c=50%%\\"x"')
    assert keyfile.get_string("Desktop Entry", "Icon") == "mylinux-webapp-test"
    _ok, argv = GLib.shell_parse_argv(exec_line.replace("%%", "%"))
    assert argv == ["google-chrome", '--app=https://example.com/a?b=1&c=50%"x']


def test_create_and_remove_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr(webapps, "APPS_DIR", tmp_path / "applications")
    monkeypatch.setattr(webapps, "ICONS_DIR", tmp_path / "icons" / "hicolor" / "256x256" / "apps")
    monkeypatch.setattr(webapps, "_favicon", lambda host: None)
    first = webapps.create("Agenda", "calendar.google.com", "google-chrome")
    second = webapps.create("Agenda", "calendar.google.com/r/week", "google-chrome")
    assert (first.slug, second.slug) == ("agenda", "agenda-2")
    urls = {a.slug: a.url for a in webapps.load()}
    assert urls == {"agenda": "https://calendar.google.com/", "agenda-2": "https://calendar.google.com/r/week"}
    icon = webapps.ICONS_DIR / "mylinux-webapp-agenda.png"
    with Image.open(icon) as image:
        assert image.size == (256, 256)
        corner_outside_squircle = image.getpixel((0, 0))
        center = image.getpixel((128, 128))
        assert corner_outside_squircle[3] == 0
        assert center[3] == 255
    webapps.remove(first)
    assert not icon.exists()
    assert [a.slug for a in webapps.load()] == ["agenda-2"]
