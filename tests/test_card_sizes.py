import json

import pytest

from mylinux.design import prefs, sizes
from mylinux.design.sizes import CardSizes


def test_defaults_use_one_of_the_four_sizes(tmp_path):
    card_sizes = CardSizes(tmp_path / "mylinux.json")
    cards = ("pc", "music", "ac", "light:room", "servers", "scenes", "today", "downloading")
    assert [card_sizes.columns(c) for c in cards] == [6, 3, 3, 3, 3, 9, 9, 3]
    assert card_sizes.columns("alert") == card_sizes.columns("ask") == 12
    assert card_sizes.choice("pc") is None and not card_sizes.changed()
    assert [card_sizes.current(c) for c in ("pc", "music", "scenes")] == ["medium", "small", "large"]
    assert not (tmp_path / "mylinux.json").exists()


def test_a_change_applies_at_once_and_is_saved(tmp_path):
    path = tmp_path / "mylinux.json"
    card_sizes = CardSizes(path)
    assert card_sizes.set_size("pc", "large") == 9
    assert card_sizes.columns("pc") == 9 and card_sizes.choice("pc") == "large"
    card_sizes.set_size("light:room", "small")
    card_sizes.set_size("today", "full")
    card_sizes.set_size("music", "medium")
    assert json.loads(path.read_text())[sizes.KEY] == {"pc": "large", "light:room": "small", "today": "full",
                                                         "music": "medium"}
    reopened = CardSizes(path)
    cards = ("pc", "light:room", "today", "music", "light:bedroom")
    assert [reopened.columns(c) for c in cards] == [9, 3, 12, 6, 3]


def test_alert_and_ask_bar_never_change(tmp_path):
    card_sizes = CardSizes(tmp_path / "mylinux.json")
    assert card_sizes.set_size("alert", "small") == 12
    assert card_sizes.set_size("ask", "medium") == 12
    assert not card_sizes.changed()
    (tmp_path / "other.json").write_text(json.dumps({sizes.KEY: {"alert": "small", "pc": "medium"}}))
    assert CardSizes(tmp_path / "other.json").columns("alert") == 12


def test_unknown_size_is_refused(tmp_path):
    card_sizes = CardSizes(tmp_path / "mylinux.json")
    with pytest.raises(ValueError):
        card_sizes.set_size("pc", "huge")
    assert card_sizes.columns("pc") == 6


def test_reset_undoes_everything_and_keeps_other_settings(tmp_path):
    path = tmp_path / "mylinux.json"
    prefs.update("theme", "light", path)
    card_sizes = CardSizes(path)
    card_sizes.set_size("pc", "full")
    card_sizes.set_size("scenes", "small")
    card_sizes.reset()
    assert card_sizes.columns("pc") == 6 and card_sizes.columns("scenes") == 9 and not card_sizes.changed()
    saved = json.loads(path.read_text())
    assert sizes.KEY not in saved and saved["theme"] == "light"
    assert CardSizes(path).columns("pc") == 6


def test_broken_file_opens_with_defaults(tmp_path):
    path = tmp_path / "mylinux.json"
    path.write_text("{ not json")
    assert CardSizes(path).columns("pc") == 6
    path.write_text(json.dumps({sizes.KEY: {"pc": "huge", "today": 7, "scenes": "medium"}}))
    card_sizes = CardSizes(path)
    assert (card_sizes.columns("pc"), card_sizes.columns("today"), card_sizes.columns("scenes")) == (6, 9, 6)


def test_narrow_window_squeezes_cards():
    assert [sizes.in_window(c, False) for c in (3, 4, 5, 6, 8, 9, 12)] == [3, 4, 5, 6, 8, 9, 12]
    assert [sizes.in_window(c, True) for c in (3, 4, 5, 6, 7, 8, 9, 12)] == [6, 6, 6, 6, 6, 12, 12, 12]


def test_positions_without_holes():
    widths = [12, 12, 6, 3, 3, 3, 3, 3, 3, 3, 9]
    assert sizes.positions(widths) == [(0, 0), (0, 1), (0, 2), (6, 2), (9, 2), (0, 3), (3, 3), (6, 3), (9, 3),
                                       (0, 4), (3, 4)]
    assert sizes.positions([9, 6, 3]) == [(0, 0), (0, 1), (9, 0)]
    assert sizes.positions([3, 3, 3, 3, 3, 3, 9, 3]) == [(0, 0), (3, 0), (6, 0), (9, 0), (0, 1), (3, 1), (0, 2),
                                                         (6, 1)]


def test_window_settings(tmp_path):
    path = tmp_path / "mylinux.json"
    assert prefs.theme(path) == "system" and prefs.accent(path) == "system"
    prefs.update("theme", "dark", path)
    prefs.update("accent", "green", path)
    assert prefs.theme(path) == "dark" and prefs.accent(path) == "green"
    assert prefs.accent_color("green", True) == "#3ccf8e" and prefs.accent_color("green", False) == "#14945a"
    assert prefs.accent_color("missing", True) is None
    prefs.update("accent", None, path)
    assert prefs.accent(path) == "system"
    prefs.update("theme", "purple", path)
    assert prefs.theme(path) == "system"
