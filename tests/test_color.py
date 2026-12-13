import pytest

from mylinux.theme.color import (
    Color,
    accent_distance,
    in_family,
    map_colors,
    shift_family,
    standalone,
    text_on,
    tint,
)

BLUE = Color.parse("#3584e4")
PURPLE = Color.parse("#7764d8")


def test_parse_and_back():
    for value in ("#2c2c2c", "#7764d8", "#ffffff", "#000000"):
        assert Color.parse(value).hex() == value
    assert Color.parse("#abc").hex() == "#aabbcc"
    assert Color.parse("rgba(255, 0, 0, 0.5)").css() == "rgba(255, 0, 0, 0.5)"


def test_oklch_round_trip():
    for value in ("#7764d8", "#e95420", "#2ec27e", "#36363a"):
        color = Color.parse(value)
        assert Color.from_oklch(*color.oklch()).hex() == value


def test_tint_keeps_lightness_and_gets_hue():
    gray = Color.parse("#2c2c2c")
    tinted = tint(gray, BLUE, 0.5)
    assert abs(tinted.lightness - gray.lightness) < 0.01
    assert not tinted.is_neutral
    assert tint(gray, BLUE, 0) == gray


def test_gray_tone_does_not_tint():
    gray = Color.parse("#2c2c2c")
    assert tint(gray, Color.parse("#808080"), 1) == gray


def test_white_and_black_stay():
    assert tint(Color.parse("#ffffff"), BLUE, 1).hex() == "#ffffff"
    assert tint(Color.parse("#000000"), BLUE, 1).hex() == "#000000"


def test_family_shift_follows_target():
    dark_yaru_purple = Color.parse("#5138c9")
    error_red, link_blue = Color.parse("#c7162b"), Color.parse("#337fdc")
    assert in_family(dark_yaru_purple, PURPLE)
    assert not in_family(error_red, PURPLE)
    assert not in_family(link_blue, PURPLE)
    shifted = shift_family(dark_yaru_purple, PURPLE, BLUE)
    assert in_family(shifted, BLUE)
    assert shifted.lightness < BLUE.lightness


def test_text_and_standalone():
    yellow = Color.parse("#f6d32d")
    assert text_on(BLUE).hex() == "#ffffff"
    assert text_on(yellow).a < 1
    assert standalone(BLUE, dark=True).lightness >= 0.84
    assert standalone(BLUE, dark=False).lightness <= 0.51


def test_accent_distance_prefers_hue():
    green, olive, brown = (Color.parse(v) for v in ("#2ec27e", "#4b8501", "#b39169"))
    assert accent_distance(green, olive) < accent_distance(green, brown)


def test_map_colors_only_touches_values():
    css = (
        "#add:hover { color: #2c2c2c; background: rgba(44, 44, 44, 0.5) }\n"
        "@define-color x #2c2c2c;\n"
        "/* note */ @define-color y #2c2c2c;\n"
    )
    seen = []

    def record(color):
        seen.append(color.hex())
        return Color(0x12 / 255, 0x34 / 255, 0x56 / 255, color.a) if color.is_neutral else color

    out = map_colors(css, record)
    assert out.startswith("#add:hover")
    assert out.count("#123456") == 3
    assert "rgba(18, 52, 86, 0.5)" in out
    assert len(seen) == 4


def test_parse_rejects_garbage():
    for text in ("#12", "#zzzzzz", "blue", "rgb(1, 2)"):
        with pytest.raises(ValueError):
            Color.parse(text)


def test_out_of_gamut_oklch_keeps_hue_and_fits():
    color = Color.from_oklch(0.7, 0.4, 145)
    assert all(0 <= c <= 1 for c in (color.r, color.g, color.b))
    assert abs(color.oklch()[2] - 145) < 3
