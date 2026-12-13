import json

import pytest

from mylinux.mural import config as mural_config


@pytest.fixture()
def config_file(tmp_path, monkeypatch):
    path = tmp_path / "mylinux" / "mural.json"
    monkeypatch.setattr(mural_config, "CONFIG_FILE", path)
    return path


def test_missing_or_broken_config_gives_defaults(config_file):
    assert mural_config.Config.load() == mural_config.Config()
    config_file.parent.mkdir()
    config_file.write_text("{broken", encoding="utf-8")
    assert mural_config.Config.load() == mural_config.Config()
    config_file.write_text("[1, 2]", encoding="utf-8")
    assert mural_config.Config.load() == mural_config.Config()


def test_config_round_trip(config_file):
    mural_config.Config(wallpapers={"DP-3": "/img/a.png"}, background="#101010", auto=True).save()
    assert json.loads(config_file.read_text(encoding="utf-8")) == {
        "wallpapers": {"DP-3": "/img/a.png"}, "background": "#101010", "auto": True,
    }
    loaded = mural_config.Config.load()
    assert loaded.wallpapers == {"DP-3": "/img/a.png"}
    assert loaded.background_rgb == (16, 16, 16)
    assert loaded.auto is True


@pytest.mark.parametrize(("background", "rgb"), [("#ff8000", (255, 128, 0)), ("#fff", (0, 0, 0)), ("#zzzzzz", (0, 0, 0))])
def test_background_rgb_falls_back_to_black(background, rgb):
    assert mural_config.Config(background=background).background_rgb == rgb
