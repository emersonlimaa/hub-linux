import json
from configparser import ConfigParser

import pytest
from PIL import Image

from mylinux.theme import material
from mylinux.theme.color import Color, hue_distance

BLUE_SEED = (30, 90, 220)
ORANGE_SEED = (240, 130, 30)


@pytest.fixture()
def colorful(tmp_path):
    image = Image.new("RGB", (120, 90), (128, 128, 128))
    image.paste(BLUE_SEED, (0, 0, 60, 90))
    image.paste(ORANGE_SEED, (60, 0, 100, 90))
    path = tmp_path / "colorful.png"
    image.save(path)
    return path


@pytest.fixture()
def gray(tmp_path):
    image = Image.new("RGB", (120, 90), (90, 92, 95))
    image.paste((200, 200, 198), (0, 0, 120, 30))
    path = tmp_path / "gray.png"
    image.save(path)
    return path


@pytest.fixture()
def truncated(tmp_path):
    image = Image.new("RGB", (200, 120), (30, 90, 220))
    path = tmp_path / "truncated.png"
    image.save(path)
    data = path.read_bytes()
    path.write_bytes(data[: len(data) // 2])
    return path


def _hue(rgb: tuple[int, int, int]) -> float:
    return Color(*(c / 255 for c in rgb)).oklch()[2]


def test_lightness_for_tone_matches_gray_luminance():
    assert material.lightness_for_tone(0) == pytest.approx(0, abs=1e-6)
    assert material.lightness_for_tone(100) == pytest.approx(1, abs=1e-6)
    middle_gray = Color.from_oklch(material.lightness_for_tone(50), 0, 0)
    assert middle_gray.hex() == "#777777"


def test_seeds_pick_the_dominant_hues(colorful):
    found = material.seeds(colorful)
    assert len(found) == 2
    blue, orange = found
    assert hue_distance(blue.oklch()[2], _hue(BLUE_SEED)) < 10
    assert hue_distance(orange.oklch()[2], _hue(ORANGE_SEED)) < 10


def test_gray_image_has_fallback_seed_and_neutral_style(gray):
    assert material.seeds(gray) == [Color.parse(material.FALLBACK_SEED)]
    assert material.auto_variant(gray) == material.NEUTRAL


def test_colorful_image_uses_tonal(colorful):
    assert material.colorfulness(colorful) > material.NEUTRAL_COLORFULNESS
    assert material.auto_variant(colorful) == material.TONAL
    assert material.from_image(colorful).variant == material.TONAL


def test_seed_index_changes_the_hue_and_is_clamped(colorful):
    first = material.from_image(colorful, material.TONAL, 0)
    second = material.from_image(colorful, material.TONAL, 1)
    assert hue_distance(first.primary.hue, second.primary.hue) > 30
    assert material.from_image(colorful, material.TONAL, 9).seed == second.seed


def test_every_variant_has_a_recipe_and_a_label():
    assert set(material.VARIANTS) == set(material.RECIPES) | {material.AUTO}


@pytest.mark.parametrize("variant", [v for v in material.VARIANTS if v != material.AUTO])
def test_every_variant_builds_every_role(variant):
    p = material.palettes(Color.parse("#3584e4"), variant)
    assert p.variant == variant
    for dark in (False, True):
        roles = material.roles(p, dark)
        assert {name for name, *_ in material.ROLES} | {"error", "on_error"} == set(roles)
        assert all(value.startswith("#") and len(value) == 7 for value in roles.values())
        surface, text = Color.parse(roles["surface"]), Color.parse(roles["on_surface"])
        assert abs(surface.oklch()[0] - text.oklch()[0]) > 0.6


def test_unknown_variant_falls_back_to_tonal():
    seed = Color.parse("#3584e4")
    unknown, tonal = material.palettes(seed, "unknown"), material.palettes(seed, material.TONAL)
    assert (unknown.primary, unknown.neutral) == (tonal.primary, tonal.neutral)


def test_monochrome_has_no_color_and_vibrant_is_more_vivid():
    seed = Color.parse("#3584e4")
    mono = material.palettes(seed, material.MONOCHROME)
    for key in (mono.primary, mono.secondary, mono.tertiary, mono.neutral, mono.neutral_variant):
        assert key.chroma == 0
    vibrant, tonal = material.palettes(seed, material.VIBRANT), material.palettes(seed, material.TONAL)
    assert vibrant.primary.chroma > tonal.primary.chroma
    assert material.palettes(seed, material.EXPRESSIVE).primary.hue != pytest.approx(seed.oklch()[2])


def test_theme_values():
    accent, _tone, amount = material.theme_values(material.palettes(Color.parse("#3584e4"), material.TONAL))
    assert hue_distance(Color.parse(accent).oklch()[2], Color.parse("#3584e4").oklch()[2]) < 5
    assert 0 < amount <= 100
    _accent, _tone, amount = material.theme_values(material.palettes(Color.parse("#3584e4"), material.MONOCHROME))
    assert amount == 0


def test_terminal_palette_file():
    from mylinux.theme import terminal

    p = material.palettes(Color.parse("#e66100"), material.TONAL)
    parser = ConfigParser()
    parser.optionxform = str
    parser.read_string(terminal.palette_file(p))
    assert parser["Palette"]["Name"] == "MyLinux"
    for section in ("Light", "Dark"):
        keys = set(parser[section])
        assert {f"Color{i}" for i in range(16)} <= keys
        assert {"Background", "Foreground", "TitlebarForeground", "Cursor"} <= keys
    dark_background = Color.parse(parser["Dark"]["Background"]).oklch()[0]
    light_background = Color.parse(parser["Light"]["Background"]).oklch()[0]
    assert dark_background < 0.3 < 0.9 < light_background
    red_hue = Color.parse(parser["Dark"]["Color1"]).oklch()[2]
    assert hue_distance(red_hue, material.ANSI_HUES[0]) <= material.MAX_HARMONIZE_DEGREES


def test_from_theme_follows_tone_and_amount():
    p = material.from_theme("#3584e4", "#e66100", 40)
    assert hue_distance(p.neutral.hue, Color.parse("#e66100").oklch()[2]) < 1
    assert p.neutral.chroma > 0
    assert material.from_theme("#3584e4", "#e66100", 0).neutral.chroma == 0
    _accent, _tone, amount = material.theme_values(p)
    assert abs(amount - 40) <= 2


def test_theme_config_reads_known_fields(tmp_path, monkeypatch):
    from mylinux.theme import config as theme_config

    path = tmp_path / "theme.json"
    monkeypatch.setattr(theme_config, "CONFIG_FILE", path)
    path.write_text(
        json.dumps({
            "accent": "#ABC", "tone": "nope", "amount": 250, "source": theme_config.WALLPAPER,
            "variant": material.VIBRANT, "seed": -3, "targets": {"terminal": False, "gtk3": "yes"},
        }),
        encoding="utf-8",
    )
    config = theme_config.ThemeConfig.load()
    assert (config.accent, config.tone, config.amount, config.seed) == ("#aabbcc", "#7764d8", 100, 0)
    assert config.follows_wallpaper and config.variant == material.VIBRANT
    assert config.targets.terminal is False and config.targets.gtk3 is True

    path.write_text(json.dumps({"source": "elsewhere"}), encoding="utf-8")
    assert theme_config.ThemeConfig.load().source == theme_config.MANUAL


def test_theme_config_round_trip(tmp_path, monkeypatch):
    from mylinux.theme import config as theme_config

    monkeypatch.setattr(theme_config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(theme_config, "CONFIG_FILE", tmp_path / "theme.json")
    config = theme_config.ThemeConfig(accent="#123456", amount=42, source=theme_config.WALLPAPER, seed=2)
    config.targets.flatpak = False
    config.save()
    assert theme_config.ThemeConfig.load() == config


def test_truncated_image_is_not_readable(truncated, colorful):
    assert not material.readable(truncated)
    assert material.readable(colorful)
    with pytest.raises(material.ImageError):
        material.seeds(truncated)


def test_follow_wallpaper_with_broken_image_keeps_chosen_colors(monkeypatch, truncated):
    from mylinux.theme import apply as theme
    from mylinux.theme import source
    from mylinux.theme.config import WALLPAPER, ThemeConfig

    monkeypatch.setattr(source, "current_wallpaper", lambda: truncated)
    config = ThemeConfig(accent="#2ec27e", tone="#2190a4", amount=20, source=WALLPAPER)
    palettes = theme.resolve(config)
    assert config.accent == "#2ec27e"
    assert palettes == material.from_theme("#2ec27e", "#2190a4", 20)


def test_follow_wallpaper_takes_the_image_colors(monkeypatch, colorful):
    from mylinux.theme import apply as theme
    from mylinux.theme import source
    from mylinux.theme.config import WALLPAPER, ThemeConfig

    monkeypatch.setattr(source, "current_wallpaper", lambda: colorful)
    config = ThemeConfig(accent="#2ec27e", tone="#2190a4", amount=20, preset="mint", source=WALLPAPER)
    palettes = theme.resolve(config)
    assert palettes == material.from_image(colorful)
    assert (config.accent, config.tone, config.amount) == material.theme_values(palettes)
    assert config.preset == ""


def test_broken_mural_image_is_skipped(truncated, colorful):
    from mylinux.theme import source

    assert not source._usable(truncated)
    assert source._usable(colorful)
