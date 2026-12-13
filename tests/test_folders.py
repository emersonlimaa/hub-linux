import pytest

from mylinux.dock import folders


@pytest.fixture
def dock(monkeypatch, tmp_path):
    state = {"favs": ["a.desktop", "b.desktop", "c.desktop", "d.desktop"], "folders": []}

    monkeypatch.setattr(folders, "favorites", lambda: list(state["favs"]))
    monkeypatch.setattr(folders, "_set_favorites", lambda ids: state.__setitem__("favs", list(dict.fromkeys(ids))))
    monkeypatch.setattr(folders.shell, "read_json", lambda key, fallback: list(state["folders"]))
    monkeypatch.setattr(folders.shell, "write_json", lambda key, value: state.__setitem__("folders", value))
    monkeypatch.setattr(folders, "_write_desktop", lambda folder: None)
    monkeypatch.setattr(folders, "_write_icon", lambda folder: None)
    monkeypatch.setattr(folders, "_remove_files", lambda folder: None)
    return state


def test_folder_takes_the_place_of_its_first_app(dock):
    folder = folders.save(folders.new("Office", ["c.desktop", "b.desktop"]), take_from_dock=True)
    assert dock["favs"] == ["a.desktop", folder.desktop_id, "d.desktop"]
    assert folder.took == ["c.desktop", "b.desktop"]


def test_keep_apps_in_dock_appends_folder(dock):
    folder = folders.save(folders.new("Games", ["b.desktop"]), take_from_dock=False)
    assert dock["favs"] == ["a.desktop", "b.desktop", "c.desktop", "d.desktop", folder.desktop_id]
    assert folder.took == []


def test_delete_puts_apps_back_where_the_folder_was(dock):
    folder = folders.save(folders.new("Office", ["b.desktop", "c.desktop"]), take_from_dock=True)
    folders.delete(folder)
    assert dock["favs"] == ["a.desktop", "b.desktop", "c.desktop", "d.desktop"]
    assert dock["folders"] == []


def test_removing_an_app_from_the_folder_returns_it(dock):
    folder = folders.save(folders.new("Office", ["b.desktop", "c.desktop"]), take_from_dock=True)
    folder.apps = ["b.desktop"]
    folders.save(folder, take_from_dock=True)
    assert dock["favs"] == ["a.desktop", folder.desktop_id, "c.desktop", "d.desktop"]
    assert folder.took == ["b.desktop"]


def test_turning_off_take_returns_everything(dock):
    folder = folders.save(folders.new("Office", ["b.desktop", "c.desktop"]), take_from_dock=True)
    folders.save(folder, take_from_dock=False)
    assert dock["favs"] == ["a.desktop", folder.desktop_id, "b.desktop", "c.desktop", "d.desktop"]
    assert folder.took == []


def test_missing_app_is_none():
    assert folders.desktop_app("surely-not-installed.desktop") is None


def test_folder_loads_only_valid_entries(monkeypatch):
    raw = [{"id": "a1", "name": "Office", "apps": ["x.desktop"]}, {"name": "no id"}, "garbage", {"id": "b2"}]
    monkeypatch.setattr(folders.shell, "read_json", lambda key, fallback: raw)
    loaded = folders.load()
    assert [(f.id, f.name, f.apps, f.took) for f in loaded] == [
        ("a1", "Office", ["x.desktop"], []),
        ("b2", folders.DEFAULT_NAME, [], []),
    ]
    assert loaded[0].desktop_id == "mylinux-folder-a1.desktop"


def test_dock_visibility_index_matches_the_flags():
    from mylinux.dock import appearance

    for fixed, autohide, intellihide in appearance.VISIBILITY:
        index = appearance.visibility_index(fixed, autohide, intellihide)
        assert appearance.VISIBILITY[index] == (fixed, autohide, intellihide)
    assert appearance.visibility_index(True, True, True) == appearance.ALWAYS_VISIBLE
    assert appearance.visibility_index(False, False, True) == appearance.HIDES_FOR_WINDOWS


def test_dock_visibility_round_trip_in_settings():
    from gi.repository import Gio

    from mylinux.dock import appearance

    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(appearance.DOCK_SCHEMA, True) is None:
        pytest.skip("dash-to-dock is not installed")
    dock = Gio.Settings.new_with_backend(appearance.DOCK_SCHEMA, Gio.memory_settings_backend_new())
    appearance.write_visibility(dock, appearance.HIDDEN)
    assert appearance.read_visibility(dock) == appearance.HIDDEN
    assert not dock.get_boolean("dock-fixed") and dock.get_boolean("autohide") and not dock.get_boolean("intellihide")
