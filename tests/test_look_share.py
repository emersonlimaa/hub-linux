import json
import zipfile

import pytest
from PIL import Image

from mylinux.looks import catalog, share
from mylinux.looks.catalog import Look


@pytest.fixture()
def dirs(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "USER_DIR", tmp_path / "looks")
    monkeypatch.setattr(catalog, "IMPORT_DIR", tmp_path / "imported")
    monkeypatch.setattr(share, "_for_these_screens", lambda mural: mural)
    return tmp_path


def _look(tmp_path) -> Look:
    picture = tmp_path / "background.png"
    Image.new("RGB", (32, 18), (10, 120, 200)).save(picture)
    return Look(
        "user-abc",
        "Meu tema",
        "teste",
        "#3584e4",
        "#1a5fb4",
        30,
        widgets=[
            {"type": "weather", "monitor": "DP-1", "x": 10, "y": 20, "style": "theme", "scale": 1.0,
             "options": {"city": "Lisboa", "lat": 38.72, "lon": -9.14}},
            {"type": "clock", "monitor": "DP-1", "x": 40, "y": 50, "style": "transparent", "scale": 1.2, "options": {}},
        ],
        wallpaper={"mural": {"DP-1": str(picture), "HDMI-1": str(picture)}},
        builtin=False,
    )


def test_export_then_import(dirs):
    exported = share.export(_look(dirs), dirs / "my look")
    assert exported.suffix == ".zip"
    with zipfile.ZipFile(exported) as archive:
        names = set(archive.namelist())
        data = json.loads(archive.read(share.MANIFEST))
    assert names == {share.MANIFEST, "wallpapers/1.png"}
    assert data["wallpaper"]["mural"] == {"DP-1": "wallpapers/1.png", "HDMI-1": "wallpapers/1.png"}
    weather = data["widgets"][0]["options"]
    assert weather["city"] == "" and weather["lat"] is None

    look = share.import_zip(exported)
    assert look.id != "user-abc" and look.id.startswith(catalog.USER_ID_PREFIX) and not look.builtin
    assert look.name == "Meu tema" and look.accent == "#3584e4"
    images = set(look.wallpaper["mural"].values())
    assert len(images) == 1
    assert next(iter(images)).startswith(str(dirs / "imported" / look.id))
    assert [l.id for l in catalog.user_looks()] == [look.id]


def test_delete_removes_imported_images(dirs):
    look = share.import_zip(share.export(_look(dirs), dirs / "my look"))
    assert (dirs / "imported" / look.id).is_dir()
    catalog.delete_user_look(look)
    assert not (dirs / "imported" / look.id).exists()
    assert catalog.user_looks() == []


def test_import_rejects_bad_files(dirs):
    not_zip = dirs / "x.zip"
    not_zip.write_text("hello", encoding="utf-8")
    with pytest.raises(share.ShareError):
        share.import_zip(not_zip)

    no_manifest = dirs / "empty.zip"
    with zipfile.ZipFile(no_manifest, "w") as archive:
        archive.writestr("readme.txt", "nothing")
    with pytest.raises(share.ShareError):
        share.import_zip(no_manifest)

    bad_color = dirs / "color.zip"
    with zipfile.ZipFile(bad_color, "w") as archive:
        archive.writestr(share.MANIFEST, json.dumps({"name": "x", "accent": "not-a-color"}))
    with pytest.raises(share.ShareError):
        share.import_zip(bad_color)


def test_import_ignores_escaping_paths_and_fake_images(dirs):
    evil = dirs / "evil.zip"
    manifest = {
        "name": "Evil",
        "accent": "#ff0000",
        "widgets": [{"type": "does-not-exist"}, {"type": "clock", "style": "x", "anchor": "top-left"}],
        "dock": {"position": "BOTTOM", "icon_size": "big", "rm": "-rf"},
        "wallpaper": {"mural": {"DP-1": "../../outside.png", "DP-2": "wallpapers/fake.png", "DP-3": "/etc/passwd"}},
    }
    with zipfile.ZipFile(evil, "w") as archive:
        archive.writestr(share.MANIFEST, json.dumps(manifest))
        archive.writestr("wallpapers/fake.png", "this is not an image")
        archive.writestr("../../outside.png", "x")
    look = share.import_zip(evil)
    assert look.wallpaper == catalog.generated_wallpaper()
    assert not (dirs.parent / "outside.png").exists()
    imported = dirs / "imported" / look.id
    assert not imported.exists() or list(imported.glob("*")) == []
    assert [w["type"] for w in look.widgets] == ["clock"]
    assert look.widgets[0]["style"] == share.DEFAULT_WIDGET_STYLE
    assert look.dock == {"position": "BOTTOM"}


def test_share_keeps_corners_and_date():
    clean = share._clean(
        {"name": "x", "clock": {"date": True, "weekday": False}, "corners": {"enabled": True, "radius": 999}}
    )
    assert clean["clock"] == {"weekday": False, "date": True}
    assert clean["corners"] == {"enabled": True, "radius": share.MAX_CORNER_RADIUS, "hideFullscreen": True}
    assert "corners" not in share._clean({"name": "y"})


def test_share_keeps_dock_color():
    clean = share._clean({"name": "x", "dock": {"position": "BOTTOM", "color": "#FFFFFF"}})
    assert clean["dock"] == {"position": "BOTTOM", "color": "#ffffff"}


def test_share_accepts_only_known_panel_styles():
    assert share._clean({"name": "x", "panel": {"style": "floating", "opacity": 3}})["panel"] == {
        "style": "floating",
        "opacity": 1.0,
    }
    assert "panel" not in share._clean({"name": "x", "panel": {"style": "neon"}})
