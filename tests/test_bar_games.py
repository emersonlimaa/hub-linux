import json

from mylinux.bar import games


def fake_steam(home, open_game=0, downloading=None):
    root = home / "snap/steam/common/.local/share/Steam"
    apps = root / "steamapps"
    apps.mkdir(parents=True)
    (apps / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % root)

    def manifest(appid, name, flags, done=0, total=0):
        (apps / f"appmanifest_{appid}.acf").write_text(
            '"AppState"\n{\n\t"appid"\t\t"%d"\n\t"name"\t\t"%s"\n\t"StateFlags"\t\t"%d"\n'
            '\t"BytesDownloaded"\t\t"%d"\n\t"BytesToDownload"\t\t"%d"\n}\n' % (appid, name, flags, done, total)
        )

    manifest(1091500, "Cyberpunk 2077", 4)
    manifest(1002300, "Fear & Hunger", 4)
    manifest(1493710, "Proton Experimental", 4)
    if downloading:
        manifest(2947440, "SILENT HILL f", 1026, *downloading)

    account = 1112836267
    (root / "config").mkdir()
    (root / "config/loginusers.vdf").write_text(
        '"users"\n{\n\t"%d"\n\t{\n\t\t"PersonaName"\t\t"x"\n\t\t"MostRecent"\t\t"1"\n\t}\n}\n' % (games.STEAM_ID_BASE + account)
    )
    local = root / f"userdata/{account}/config"
    local.mkdir(parents=True)
    (local / "localconfig.vdf").write_text(
        '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n\t\t\t\t"apps"\n\t\t\t\t{\n'
        '\t\t\t\t\t"1091500"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LastPlayed"\t\t"1700000000"\n\t\t\t\t\t\t"Playtime"\t\t"2530"\n\t\t\t\t\t}\n'
        '\t\t\t\t\t"1002300"\n\t\t\t\t\t{\n\t\t\t\t\t\t"LastPlayed"\t\t"1800000000"\n\t\t\t\t\t\t"Playtime"\t\t"11"\n\t\t\t\t\t}\n'
        "\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n"
    )
    registry = home / "snap/steam/common/.steam/registry.vdf"
    registry.parent.mkdir(parents=True)
    registry.write_text(
        '"Registry"\n{\n\t"HKCU"\n\t{\n\t\t"Software"\n\t\t{\n\t\t\t"Valve"\n\t\t\t{\n\t\t\t\t"Steam"\n\t\t\t\t{\n'
        '\t\t\t\t\t"RunningAppID"\t\t"%d"\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n' % open_game
    )
    return root


def test_text_vdf():
    data = games.vdf('"A"\n{\n\t"b"\t\t"1"\n\t"c"\n\t{\n\t\t"d"\t\t"with \\"quotes\\""\n\t}\n\t"empty"\t\t""\n}\n')
    assert data == {"A": {"b": "1", "c": {"d": 'with "quotes"'}, "empty": ""}}
    assert games.lookup(data, "a", "C", "d") == 'with "quotes"'
    assert games.lookup(data, "a", "x", "d") is None


def test_nothing_open_recent_by_last_played(tmp_path):
    fake_steam(tmp_path)
    data = games.Reader(home=tmp_path).read(2_000_000_000)
    assert data["steam"] is True
    assert data["playing"] is None
    assert data["downloading"] == []
    assert [r["name"] for r in data["recent"]] == ["Fear & Hunger", "Cyberpunk 2077"]
    assert data["recent"][1]["minutes"] == 2530
    assert data["recent"][1]["last"] == 1700000000
    assert set(data) == {"steam", "playing", "downloading", "recent"}


def test_open_game_counts_the_session_from_when_it_opened(tmp_path):
    fake_steam(tmp_path, open_game=1091500)
    reader = games.Reader(home=tmp_path)
    assert games.find_steam(tmp_path) is not None
    assert reader.open_game(games.find_steam(tmp_path)) == 1091500
    assert reader.read(1000)["playing"] == {"id": 1091500, "name": "Cyberpunk 2077", "since": 1000}
    assert reader.read(1600)["playing"]["since"] == 1000


def test_downloading_with_percentage(tmp_path):
    fake_steam(tmp_path, downloading=(9_000_000_000, 20_000_000_000))
    data = games.Reader(home=tmp_path).read(5)
    assert data["downloading"] == [{"id": 2947440, "name": "SILENT HILL f", "fraction": 0.45}]
    assert "SILENT HILL f" not in [r["name"] for r in data["recent"]]


def test_without_steam(tmp_path):
    data = games.Reader(home=tmp_path).read(1)
    assert data["steam"] is False and data["recent"] == []


def test_writes_on_change_and_beats_with_a_game_open(tmp_path):
    path = tmp_path / "games.json"
    writer = games.Writer(path)
    idle = {"playing": None, "downloading": [], "recent": []}
    assert writer.write(idle, 100)
    assert not writer.write(idle, 200)
    playing = {**idle, "playing": {"id": 1, "name": "X", "since": 300}}
    assert writer.write(playing, 300)
    assert not writer.write(playing, 305)
    assert writer.write(playing, 300 + games.HEARTBEAT_SECONDS)
    assert json.loads(path.read_text())["updated"] == 310
    assert games.output_path().name == "games.json"
