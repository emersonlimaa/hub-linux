import json
import re

import pytest
from PIL import Image

from mylinux import cli
from mylinux.aura import active, audio, library, paths, photo3d
from mylinux.aura.photo3d import build_alpha, generate
from mylinux.aura.settings import Settings


@pytest.fixture(autouse=True)
def aura_folders(tmp_path, monkeypatch):
    config, cache, data = tmp_path / "config", tmp_path / "cache", tmp_path / "data"
    for name, value in {
        "CONFIG": config, "CACHE": cache, "DATA": data,
        "ACTIVE": config / "active.json", "SETTINGS": config / "settings.json", "VIDEOS": config / "videos.json",
        "STATE": cache / "state.json", "THUMBNAILS": cache / "thumbnails", "PHOTOS3D": data / "photos3d",
        "VIDEO_FOLDER": tmp_path / "Videos" / "Aura",
    }.items():
        monkeypatch.setattr(paths, name, value)
    return tmp_path


def test_every_packaged_shader_defines_aura_and_has_metadata():
    items = library.shaders()
    assert len(items) >= 6
    for item in items:
        text = item.path.read_text(encoding="utf-8")
        assert "vec4 aura(vec2 uv)" in text, item.id
        assert item.name and item.description, item.id
        assert item.path.with_suffix(".json").is_file(), item.id
        assert "uniform " not in text, item.id
        assert "//" not in text and "/*" not in text, item.id
    assert {i.id for i in items if i.music} >= {"pulse", "aurora_sound"}


def test_shaders_use_the_engine_uniform_names():
    texts = {item.id: item.path.read_text(encoding="utf-8") for item in library.shaders()}
    texts["photo3d"] = active.PHOTO3D_GLSL.read_text(encoding="utf-8")
    assert re.search(r"\bstrength\b", texts["photo3d"]) and re.search(r"\bsound\.x\b", texts["pulse"])
    assert re.search(r"\bday\b", texts["sky"])
    for ident, text in texts.items():
        assert not re.search(r"\b(forca|som|dia)\b", text), ident


def test_applying_a_shader_writes_what_the_engine_reads():
    item = library.find("waves")
    spec = active.apply(item, Settings(fps=60, mouse=0.5, pause_game=False))
    written = json.loads(paths.ACTIVE.read_text(encoding="utf-8"))
    assert written == spec
    assert spec["type"] == "shader" and "vec4 aura" in spec["glsl"] and spec["fps"] == 60 and spec["mouse"] == 0.5
    assert spec["pause"] == {"maximized": True, "game": False}
    assert spec["version"] == 1 and spec["name"] == "Ondas" and spec["music"] is False
    assert active.current()["id"] == "waves"


def test_new_settings_reach_the_running_background_and_stop_turns_it_off():
    active.apply(library.find("aurora"), Settings())
    assert active.reapply(Settings(fps=60, mouse=2.0))
    spec = active.current()
    assert spec["id"] == "aurora" and spec["fps"] == 60 and spec["mouse"] == 2.0
    active.stop()
    assert active.current() is None
    assert not active.reapply(Settings())


def test_bad_settings_fall_back_to_defaults():
    paths.SETTINGS.parent.mkdir(parents=True)
    paths.SETTINGS.write_text('{"fps": 7, "mouse": 9, "pause_game": false}', encoding="utf-8")
    settings = Settings.load()
    assert settings.fps == 30 and settings.mouse == 1.0
    assert settings.pause_game is False and settings.pause_maximized is True


def test_settings_round_trip():
    Settings(fps=60, mouse=1.5, pause_maximized=False).save()
    assert Settings.load() == Settings(fps=60, mouse=1.5, pause_maximized=False, pause_game=True)


def test_videos_from_the_folder_and_added_ones(tmp_path):
    paths.VIDEO_FOLDER.mkdir(parents=True)
    (paths.VIDEO_FOLDER / "calm_sea.mp4").write_bytes(b"x")
    (paths.VIDEO_FOLDER / "note.txt").write_text("x")
    elsewhere = tmp_path / "other" / "rain.webm"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(b"x")
    item = library.add_video(elsewhere)
    assert [i.name for i in library.videos()] == ["calm sea", "rain"]
    spec = active.apply(item, Settings())
    assert spec["type"] == "video" and spec["video"] == str(elsewhere.resolve())
    library.remove_video(item)
    assert [i.name for i in library.videos()] == ["calm sea"]


def test_adding_a_video_rejects_other_files(tmp_path):
    text = tmp_path / "notes.txt"
    text.write_text("x")
    with pytest.raises(ValueError):
        library.add_video(text)
    with pytest.raises(FileNotFoundError):
        library.add_video(tmp_path / "missing.mp4")
    assert not paths.VIDEOS.exists()


def test_state_without_engine_and_paused():
    assert not active.state().engine and "MyLinux" in active.state().describe()
    paths.STATE.parent.mkdir(parents=True)
    paths.STATE.write_text(json.dumps({"active": True, "name": "Ondas", "paused": True,
                                       "reason": "janela maximizada"}), encoding="utf-8")
    assert active.state().describe() == "Ondas: pausado (janela maximizada)"


def test_photo3d_alpha_stays_between_128_and_255_and_near_is_bright():
    depth = Image.new("L", (40, 20), 0)
    depth.paste(255, (0, 0, 20, 20))
    alpha = build_alpha(depth, (400, 200))
    assert alpha.size == (400, 200)
    low, high = alpha.getextrema()
    assert low >= 128 and high == 255
    assert alpha.getpixel((50, 100)) > alpha.getpixel((350, 100))


def test_generate_photo3d_with_fake_depth(tmp_path):
    photo = tmp_path / "Beach_at_sun-set.jpg"
    Image.new("RGB", (800, 450), (200, 120, 60)).save(photo)
    seen = []

    def fake_depth(path):
        seen.append(path)
        return Image.new("L", (80, 45), 200)

    item = generate(photo, depth=fake_depth)
    assert item.type == "photo3d" and item.name == "Beach at sun set" and item.description == str(photo)
    image = Image.open(item.path)
    assert image.mode == "RGBA" and image.size == (800, 450)
    assert item.thumbnail.exists() and not seen[0].exists()
    assert [i.id for i in library.photos3d()] == [item.id]
    spec = active.apply(item, Settings())
    assert spec["type"] == "photo3d" and spec["image"] == str(item.path) and "cogl_sampler0" in spec["glsl"]


def _fake_depth_environment(venv):
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "python").write_text("")
    for module in photo3d.DEPTH_MODULES:
        (venv / "lib" / "python3.12" / "site-packages" / module).mkdir(parents=True)


def test_photo3d_needs_its_own_prepared_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(photo3d, "DEPTH_VENV", tmp_path / "venv")
    assert not photo3d.available()
    with pytest.raises(photo3d.Photo3DError, match="Preparar"):
        photo3d.depth_from_gpu(tmp_path / "photo.jpg")
    _fake_depth_environment(tmp_path / "venv")
    assert photo3d.available()


def test_photo3d_prepare_installs_and_downloads_the_model(tmp_path, monkeypatch):
    venv, calls, said = tmp_path / "venv", [], []

    def run(command, **kwargs):
        calls.append((command, kwargs.get("env", {})))
        if command[1] == "venv":
            _fake_depth_environment(venv)
        return photo3d.subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(photo3d, "DEPTH_VENV", venv)
    monkeypatch.setattr(photo3d, "uv_binary", lambda: "/usr/bin/uv")
    monkeypatch.setattr(photo3d.subprocess, "run", run)
    assert photo3d.prepare(said.append)
    commands = [command for command, _env in calls]
    assert commands[1][-1] == "--offline" and set(photo3d.DEPTH_PACKAGES) <= set(commands[1])
    assert commands[-1] == [str(venv / "bin" / "python"), "-I", str(photo3d.DEPTH_WORKER), "--download"]
    assert "HF_HUB_OFFLINE" not in calls[-1][1] and said[-1].startswith("baixando o modelo")


def test_photo3d_prepare_without_uv(monkeypatch):
    said = []
    monkeypatch.setattr(photo3d, "uv_binary", lambda: None)
    assert not photo3d.prepare(said.append) and "uv" in said[0]


def test_sound_levels():
    silence = [-90.0] * 128
    assert audio.levels(silence) == (0.0, 0.0, 0.0, 0.0)
    bass_only = [-10.0, -10.0] + [-90.0] * 126
    bass, mids, treble, volume = audio.levels(bass_only)
    assert bass == 1.0 and mids == 0.0 and treble == 0.0 and 0 < volume < 0.1
    assert audio.smooth((1.0, 0, 0, 0), (0.0, 0.5, 0, 0)) == (audio.DECAY, 0.5, 0, 0)


def test_magnitudes_are_read_from_the_spectrum_message():
    class Structure:
        def __init__(self, text):
            self._text = text

        def to_string(self):
            return self._text

    assert audio.magnitudes(Structure("spectrum, magnitude=(float){ -60.5, -12 };")) == [-60.5, -12.0]
    assert audio.magnitudes(Structure("spectrum, other=1;")) is None


def test_command_line_uses_and_stops(capsys):
    assert cli.main(["aura", "use", "Partículas"]) == 0
    assert active.current()["id"] == "particles"
    assert cli.main(["aura", "list"]) == 0
    assert "* particles" in capsys.readouterr().out
    assert cli.main(["aura", "use", "does-not-exist"]) == 1
    assert cli.main(["aura", "state"]) == 0
    assert cli.main(["aura", "stop"]) == 0 and active.current() is None


def test_the_engine_listens_through_mylinux():
    from mylinux import shell

    js = (shell.SOURCE / "aura.js").read_text(encoding="utf-8")
    assert "'aura', 'listen'" in js
    assert "'ouvido'" not in js
