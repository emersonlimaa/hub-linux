import json
from dataclasses import dataclass

import pytest
from PIL import Image

from mylinux.dock import appearance
from mylinux.looks import apply as looks
from mylinux.looks import catalog, preview
from mylinux.looks.catalog import BUILTIN, MAC_BUTTONS, PATTERNS, find
from mylinux.screen import panel
from mylinux.widgets import model

INTERFACE = "org.gnome.desktop.interface"


@dataclass
class FakeMonitor:
    connector: str
    width: int
    height: int
    primary: bool = False


MONITORS = [FakeMonitor("DP-1", 1920, 1080), FakeMonitor("DP-2", 2560, 1440, primary=True)]


def _memory_settings(schema):
    from gi.repository import Gio

    return Gio.Settings.new_with_backend(schema, Gio.memory_settings_backend_new())


def _truncated_png(path):
    Image.new("RGB", (400, 300), (40, 90, 200)).save(path)
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])
    return path


@pytest.fixture()
def no_side_effects(monkeypatch, tmp_path):
    monkeypatch.setattr(looks, "BACKUP_FILE", tmp_path / "backup.json")
    monkeypatch.setattr(looks, "snapshot", lambda: {})
    monkeypatch.setattr(looks, "_finish", lambda: None)
    return tmp_path


def test_widgets_go_to_the_primary_monitor_inside_the_screen():
    for look in BUILTIN:
        for widget in looks.place_widgets(look, MONITORS):
            assert widget["monitor"] == "DP-2"
            width, height = model.ESTIMATED_SIZE[widget["type"]]
            assert 0 <= widget["x"] <= 2560 - width * widget["scale"]
            assert 0 <= widget["y"] <= 1440 - height * widget["scale"] + 1


def test_same_corner_stacks_without_overlap():
    clock, calendar, _weather = looks.place_widgets(find("ocean"), MONITORS)
    clock_height = model.ESTIMATED_SIZE["clock"][1] * clock["scale"]
    assert calendar["y"] >= clock["y"] + clock_height


def test_saved_widgets_keep_their_exact_place():
    look = catalog.Look(
        "user-1", "Mine", "", "#3584e4", "#3584e4", 0,
        widgets=[{"type": "clock", "monitor": "HDMI-1", "x": 12, "y": 34, "style": "glass", "scale": 1.0}],
        builtin=False,
    )
    (widget,) = looks.place_widgets(look, [])
    assert (widget["monitor"], widget["x"], widget["y"], widget["style"]) == ("HDMI-1", 12, 34, "glass")


def _assert_known_options(spec: dict) -> None:
    options = spec.get("options", {})
    known_looks = {"clock": model.CLOCK_LOOKS, "system": model.SYSTEM_LOOKS}
    if "look" in options:
        assert options["look"] in known_looks[spec["type"]]
    if spec["type"] == "note" and "color" in options:
        assert options["color"] in model.NOTE_COLORS


def test_catalog_is_valid():
    ids = [look.id for look in BUILTIN]
    assert len(ids) == len(set(ids)) >= 8
    assert catalog.DEFAULT_LOOK_ID in ids
    assert all(look.id in ids for look in catalog.gallery())
    for look in BUILTIN:
        for spec in look.widgets:
            assert spec["type"] in model.TYPES
            assert spec["style"] in model.STYLES
            _assert_known_options(spec)
        assert look.panel["style"] in panel.STYLES
        assert look.wallpaper["kind"] == catalog.GENERATED
        assert look.wallpaper["pattern"] in PATTERNS
        assert set(look.clock) <= {"weekday", "seconds", "date"}
        assert 0 <= look.dock.get("visibility", 0) < len(appearance.VISIBILITY)


def test_every_builtin_has_a_packaged_preview():
    for look in BUILTIN:
        assert preview.path_for(look) == preview.PACKAGED / f"{look.id}.jpg"


def test_weather_gets_the_city():
    widgets = looks.place_widgets(find("ocean"), MONITORS)
    looks._weather(widgets, {"city": "Lisboa", "lat": 38.72, "lon": -9.14})
    weather = next(w for w in widgets if w["type"] == "weather")
    assert weather["options"]["city"] == "Lisboa"


def test_wallpaper_is_deterministic():
    from mylinux.looks.wallpaper import render

    for pattern in PATTERNS:
        look = catalog.Look("x", "X", "", "#3584e4", "#1c71d8", 30, wallpaper=catalog.generated_wallpaper(pattern))
        first = render(look, (160, 90)).tobytes()
        assert render(look, (160, 90)).tobytes() == first


def test_drawn_preview_for_user_look(monkeypatch, tmp_path):
    monkeypatch.setattr(preview, "CACHE", tmp_path)
    look = catalog.Look(
        "user-2", "Mine", "", "#3584e4", "#1c71d8", 30,
        panel={"style": panel.FLOATING, "opacity": 0.8},
        dock={"position": "LEFT", "icon_size": 48, "visibility": appearance.ALWAYS_VISIBLE, "extend": True},
        widgets=[{"type": "clock", "anchor": "top-right", "style": "glass", "scale": 1.0}],
        builtin=False,
    )
    path = preview.path_for(look)
    assert path == preview.cached_path(look) and path.exists()
    with Image.open(path) as image:
        assert image.size == preview.SIZE


def test_settings_round_trip():
    settings = _memory_settings(INTERFACE)
    settings.set_string("color-scheme", "prefer-dark")
    settings.set_double("text-scaling-factor", 1.25)
    saved = looks._dump(settings, ("color-scheme", "text-scaling-factor"))

    settings.set_string("color-scheme", "default")
    settings.set_double("text-scaling-factor", 1.0)
    looks._load(settings, saved)
    assert settings.get_string("color-scheme") == "prefer-dark"
    assert settings.get_double("text-scaling-factor") == 1.25


def test_broken_generated_wallpaper_is_remade(monkeypatch, tmp_path):
    monkeypatch.setattr(looks, "WALLPAPER_DIR", tmp_path)
    monkeypatch.setattr("mylinux.looks.wallpaper.render", lambda look, size=(2560, 1440): Image.new("RGB", (64, 36)))
    target = tmp_path / f"ocean-v{looks.WALLPAPER_VERSION}.png"
    _truncated_png(target)
    assert not looks._intact(target)

    assert looks.wallpaper_file(find("ocean")) == target
    assert looks._intact(target)
    assert [p.name for p in tmp_path.iterdir()] == [target.name]


def test_intact_wallpaper_is_reused(monkeypatch, tmp_path):
    monkeypatch.setattr(looks, "WALLPAPER_DIR", tmp_path)
    target = tmp_path / f"ocean-v{looks.WALLPAPER_VERSION}.png"
    Image.new("RGB", (64, 36), (1, 2, 3)).save(target)

    def fail(*_args, **_kwargs):
        raise AssertionError("should not render again")

    monkeypatch.setattr("mylinux.looks.wallpaper.render", fail)
    assert looks.wallpaper_file(find("ocean")) == target


def test_look_colors_win_over_follow_wallpaper(monkeypatch, no_side_effects):
    from mylinux.theme import apply as theme
    from mylinux.theme import config as theme_config

    config_file = no_side_effects / "theme.json"
    config_file.write_text(
        json.dumps({"accent": "#e95420", "tone": "#e95420", "amount": 0, "source": theme_config.WALLPAPER})
    )
    monkeypatch.setattr(theme_config, "CONFIG_FILE", config_file)
    interface = _memory_settings(INTERFACE)
    monkeypatch.setattr(looks, "_settings", lambda schema: interface if schema == INTERFACE else None)
    applied = []
    monkeypatch.setattr(theme, "apply", lambda config: applied.append((config.source, config.accent)))

    mac = find("mac")
    assert looks.apply(mac, {"colors"}) == ["cores"]
    assert applied == [(theme_config.MANUAL, mac.accent)]
    assert json.loads(config_file.read_text())["source"] == theme_config.MANUAL
    assert interface.get_string("color-scheme") == "prefer-dark"


def test_restore_remakes_mural_when_the_old_slot_is_gone(monkeypatch, tmp_path):
    from mylinux.mural import apply as mural_apply
    from mylinux.mural import config as mural_config

    monkeypatch.setattr(mural_config, "STATE_DIR", tmp_path)
    background = _memory_settings("org.gnome.desktop.background")
    slot = tmp_path / mural_apply.SLOT_B
    background.set_string("picture-uri", slot.as_uri())
    made = []
    monkeypatch.setattr(mural_apply, "render_and_apply", lambda config: made.append(dict(config.wallpapers)))

    config = mural_config.Config(wallpapers={"DP-2": "/x.png"})
    looks._remake_missing_mural(background, config)
    assert made == [{"DP-2": "/x.png"}]

    slot.write_bytes(b"png")
    looks._remake_missing_mural(background, config)
    background.set_string("picture-uri", "file:///usr/share/backgrounds/x.png")
    looks._remake_missing_mural(background, config)
    assert len(made) == 1


def test_mac_look_is_like_the_mac():
    mac = find("mac")
    assert mac is not None and mac.builtin
    assert mac.buttons == MAC_BUTTONS
    assert mac.panel["style"] == panel.TRANSPARENT
    assert mac.dock["position"] == "BOTTOM" and not mac.dock["extend"]
    assert mac.dock["visibility"] == appearance.ALWAYS_VISIBLE
    assert mac.clock["date"] is True
    assert mac.corners["enabled"] is True
    assert all(w["style"] == "glass" and w["anchor"] == "top-left" for w in mac.widgets)


def test_mac_wallpaper_layers():
    from mylinux.looks.wallpaper import render

    mac = find("mac")
    image = render(mac, (320, 180))
    assert image.size == (320, 180)
    assert render(mac, (320, 180)).tobytes() == image.tobytes()
    dark_sky = image.getpixel((160, 4))
    assert max(dark_sky) < 60
    middle_row = (image.getpixel((x, 90)) for x in range(0, 320, 16))
    assert any(b > r + 40 and b > 120 for r, _g, b in middle_row)


def test_mac_dock_is_light_glass_and_other_looks_undo_it(monkeypatch, no_side_effects):
    dock = _memory_settings(appearance.DOCK_SCHEMA)
    interface = _memory_settings(INTERFACE)
    monkeypatch.setattr(looks, "_settings", lambda schema: {appearance.DOCK_SCHEMA: dock, INTERFACE: interface}.get(schema))

    looks.apply(find("mac"), {"dock"})
    assert dock.get_boolean("custom-background-color")
    assert dock.get_string("background-color") == "#ffffff"
    assert dock.get_string("dock-position") == "BOTTOM" and dock.get_boolean("dock-fixed")

    looks.apply(find("ocean"), {"dock"})
    assert not dock.get_boolean("custom-background-color")
    assert appearance.read_visibility(dock) == appearance.HIDES_FOR_WINDOWS
