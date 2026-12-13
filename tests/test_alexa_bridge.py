import io
import json
import os
import queue
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from mylinux.alexa_bridge import installer, service, settings
from mylinux.alexa_bridge.actions import Actions, Sound, failure, failure_reason
from mylinux.alexa_bridge.commands import (
    Command, defaults, describe, level_to_percent, name_problem, parse, percent_to_level, phrases,
)
from mylinux.alexa_bridge.installer import node_binary
from mylinux.alexa_bridge.service import (
    AMAZON, AlexaBridge, State, firewall_command, format_code, home_interface,
)
from mylinux.alexa_bridge.settings import INVALID_PASSCODES, Settings, new_passcode

BRIDGE = installer.PACKAGE


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class FakeProc:
    def __init__(self) -> None:
        self._lines: queue.Queue = queue.Queue()
        self.stdin = io.StringIO()
        self.terminated = False

    @property
    def stdout(self):
        def read():
            while True:
                line = self._lines.get()
                if line is None:
                    return
                yield line
        return read()

    def terminate(self) -> None:
        self.terminated = True
        self._lines.put(None)

    def kill(self) -> None:
        self.terminate()

    def wait(self, timeout=None) -> int:
        return 0

    def updates(self) -> list[dict]:
        return [json.loads(line) for line in self.stdin.getvalue().splitlines()]


class FakeSound:
    def __init__(self, muted=False, volume=50) -> None:
        self.is_muted = muted
        self.volume = volume
        self.requests: list = []
        self.works = True

    def read(self):
        return (self.is_muted, self.volume) if self.works else None

    def muted(self):
        return self.is_muted

    def mute(self, muted: bool) -> bool:
        self.requests.append(muted)
        if self.works:
            self.is_muted = muted
        return self.works

    def set_volume(self, percent: int) -> bool:
        self.requests.append(("volume", percent))
        self.volume = percent
        return True


class FakeRoutines:
    def __init__(self) -> None:
        self.active_now = None
        self.requests: list = []

    def active(self):
        return self.active_now

    def turn_on(self, routine_id):
        self.requests.append(("turn_on", routine_id))
        self.active_now = routine_id
        return f"começou {routine_id}"

    def turn_off(self, routine_id):
        if self.active_now != routine_id:
            return None
        self.requests.append(("turn_off", routine_id))
        self.active_now = None
        return "voltou ao normal"


class FakeMusic:
    def __init__(self, playing=False) -> None:
        self.state = playing
        self.toggles = 0

    def playing(self):
        return self.state

    def toggle(self):
        self.toggles += 1
        if self.state is not None:
            self.state = not self.state
        return True


def fake_actions(sound=None):
    done: list = []
    actions = Actions(
        sound=sound or FakeSound(), routines=FakeRoutines(), music=FakeMusic(),
        opener=lambda name, kind, target: done.append((kind, target)) or f"abriu {name}",
        asker=lambda text: done.append(("request", text)) or f"pediu ao PC: {text}",
        screen_locker=lambda: done.append(("lock",)) or True,
        power=lambda action: done.append((action,)) or True,
    )
    actions.done = done
    return actions


ROUTINES = [("modo-gamer", "Modo gamer"), ("trabalho", "Trabalho")]


@pytest.fixture()
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "SETTINGS_FILE", tmp_path / "config.json")
    monkeypatch.setattr(settings, "MATTER_DIR", tmp_path / "matter")
    monkeypatch.setattr(service, "MATTER_DIR", tmp_path / "matter")
    monkeypatch.setattr(service, "STATE_FILE", tmp_path / "alexa_bridge.json")
    monkeypatch.setattr(service, "LOG_FILE", tmp_path / "alexa_bridge.log")
    monkeypatch.setattr(service, "BRIDGE_DIR", tmp_path / "matter-bridge")
    monkeypatch.setattr(installer, "BRIDGE_DIR", tmp_path / "matter-bridge")
    monkeypatch.setattr(service, "home_interface", lambda run=None: "enp5s0")
    return tmp_path


def bridge(files, sound=None, ready=True, spawn=None, actions=None):
    opened = []

    def open_process(argv, **kwargs):
        proc = FakeProc()
        opened.append(SimpleNamespace(argv=argv, kwargs=kwargs, proc=proc))
        return proc

    result = AlexaBridge(spawn=spawn or open_process, clock=Clock(), actions=actions or fake_actions(sound),
                         ready_check=lambda: ready, node=Path("/opt/node/bin/node"), routines=lambda: ROUTINES,
                         threaded=False)
    return result, opened


def options_of(argv) -> dict:
    return dict(zip(argv[2::2], argv[3::2]))


def test_passcode_is_never_a_forbidden_one():
    draws = iter([11111111 - 1, 12345678 - 1, 20202021 - 1])
    assert new_passcode(lambda _n: next(draws)) == 20202021
    for _ in range(200):
        code = new_passcode()
        assert 1 <= code <= 99999998 and code not in INVALID_PASSCODES


def test_code_as_alexa_shows_it():
    assert format_code("11403521097") == "1140-352-1097"
    assert format_code("1140-352-1097") == "1140-352-1097"
    assert format_code("") == ""


def test_switch_draws_codes_once_and_keeps_them_private(files):
    first = service.set_enabled(True)
    assert first.on and first.passcode and 0 < first.discriminator <= 4095
    assert first.serial.startswith("mylinux-")
    assert oct(os.stat(settings.SETTINGS_FILE).st_mode & 0o777) == "0o600"
    second = service.set_enabled(False)
    assert (second.passcode, second.discriminator, second.serial) == \
        (first.passcode, first.discriminator, first.serial)
    assert not Settings.load().on


def test_forget_changes_codes_and_deletes_with_the_bridge_off(files):
    before = service.set_enabled(False)
    (files / "matter" / "mylinux-pc").mkdir(parents=True)
    after = service.forget()
    assert after.generation == before.generation + 1
    assert after.serial != before.serial
    assert not (files / "matter").exists()


def test_forget_with_the_bridge_on_lets_the_service_delete(files):
    service.set_enabled(True)
    (files / "matter").mkdir()
    service.forget()
    assert (files / "matter").exists()


def test_broken_config_becomes_default(files):
    settings.SETTINGS_FILE.write_text("{nothing")
    assert Settings.load() == Settings()
    settings.SETTINGS_FILE.write_text(json.dumps({"on": True, "passcode": "abc"}))
    assert Settings.load() == Settings()
    settings.SETTINGS_FILE.write_text("[]")
    assert Settings.load() == Settings()


def _fake_node(folder: Path, version: str) -> Path:
    binary = folder / ".nvm" / "versions" / "node" / version / "bin" / "node"
    binary.parent.mkdir(parents=True)
    binary.write_text("")
    return binary


def test_newest_nvm_node_when_the_path_has_none(tmp_path):
    _fake_node(tmp_path, "v18.19.0")
    _fake_node(tmp_path, "v22.16.0")
    newest = _fake_node(tmp_path, "v24.21.0")
    assert node_binary(home=tmp_path, which=lambda _n: None) == newest


def test_node_on_the_path_through_a_link_becomes_the_original(tmp_path):
    original = _fake_node(tmp_path, "v22.16.0")
    original.chmod(0o755)
    original.write_text("#!/bin/sh\necho v22.16.0\n")
    link = tmp_path / "bin" / "node"
    link.parent.mkdir()
    link.symlink_to(original)
    assert node_binary(home=tmp_path / "empty", which=lambda _n: str(link)) == original


def test_old_node_means_no_bridge(tmp_path):
    _fake_node(tmp_path, "v18.19.0")
    assert node_binary(home=tmp_path, which=lambda _n: None) is None


def _dependencies(target: Path, version="0.18.0") -> None:
    main = target / "node_modules" / "@matter" / "main"
    main.mkdir(parents=True, exist_ok=True)
    (main / "package.json").write_text(json.dumps({"version": version}))
    (target / "node_modules" / ".package-lock.json").write_text("{}")


def test_prepare_copies_and_runs_npm_once(files, monkeypatch):
    monkeypatch.setattr(installer, "node_binary", lambda: files / "node" / "bin" / "node")
    (files / "node" / "bin").mkdir(parents=True)
    (files / "node" / "bin" / "npm").write_text("")
    calls = []

    def run(argv, cwd=None, **kwargs):
        calls.append((argv, cwd))
        _dependencies(Path(cwd))
        return subprocess.CompletedProcess(argv, 0, "", "")

    target = files / "matter-bridge"
    said = []
    assert service.prepare(said.append, source=BRIDGE, target=target, run=run)
    assert (target / "bridge.mjs").read_text() == (BRIDGE / "bridge.mjs").read_text()
    assert calls[0][0][1:3] == ["ci", "--omit=dev"] and calls[0][1] == target
    assert service.prepare(said.append, source=BRIDGE, target=target, run=run)
    assert len(calls) == 1


def test_prepare_reports_npm_failures(files, monkeypatch):
    monkeypatch.setattr(installer, "node_binary", lambda: files / "node" / "bin" / "node")
    (files / "node" / "bin").mkdir(parents=True)
    (files / "node" / "bin" / "npm").write_text("")

    def run(argv, **kwargs):
        raise subprocess.CalledProcessError(1, argv, "", "npm ERR! network\nnpm ERR! offline")

    said = []
    assert not service.prepare(said.append, source=BRIDGE, target=files / "matter-bridge", run=run)
    assert said[-1] == "o npm não deu: npm ERR! offline"
    monkeypatch.setattr(installer, "node_binary", lambda: None)
    assert not service.prepare(said.append, source=BRIDGE, target=files / "matter-bridge", run=run)
    assert "Node 20" in said[-1]


def test_ready_needs_the_matter_version_of_the_lock(files, monkeypatch):
    monkeypatch.setattr(installer, "node_binary", lambda: Path("/usr/bin/node"))
    target = files / "matter-bridge"
    installer.copy_files(BRIDGE, target)
    assert not service.is_ready(target, BRIDGE)
    lock = json.loads((BRIDGE / "package-lock.json").read_text())
    _dependencies(target, lock["packages"]["node_modules/@matter/main"]["version"])
    assert service.is_ready(target, BRIDGE)
    _dependencies(target, "0.1.0")
    assert not service.is_ready(target, BRIDGE)


def test_new_mylinux_replaces_the_bridge_script(files):
    target = files / "matter-bridge"
    installer.copy_files(BRIDGE, target)
    (target / "bridge.mjs").write_text("old")
    assert installer.copy_files(BRIDGE, target) is False
    assert (target / "bridge.mjs").read_text() == (BRIDGE / "bridge.mjs").read_text()
    assert sorted(p.name for p in target.iterdir()) == sorted(installer.FILES)


def test_interface_is_the_lowest_metric_route():
    out = json.dumps([{"dst": "default", "dev": "wlo1", "metric": 600}, {"dst": "default", "dev": "enp5s0",
                                                                          "metric": 100}])
    assert home_interface(lambda *a, **k: subprocess.CompletedProcess(a, 0, out, "")) == "enp5s0"
    assert home_interface(lambda *a, **k: subprocess.CompletedProcess(a, 0, "[]", "")) is None


def test_firewall_rule_only_on_the_home_interface():
    assert firewall_command("enp5s0") == \
        "sudo ufw allow in on enp5s0 to any port 5540 proto udp comment 'MyLinux: Alexa'"
    assert "in on" not in firewall_command(None)


def test_list_starts_with_sound_volume_music_and_the_routines(files):
    items = service.commands(routines=lambda: ROUTINES)
    assert [(c.id, c.type, c.target) for c in items] == [
        ("sound", "sound", ""), ("volume", "volume", ""), ("music", "music", ""),
        ("modo-gamer", "routine", "modo-gamer"), ("trabalho", "routine", "trabalho")]
    assert len(service.commands(routines=lambda: [*ROUTINES, ("estudos", "Estudos")])) == 5


def test_routine_with_a_taken_name_stays_out_of_the_defaults():
    assert [c.name for c in defaults([("x", "Som do PC"), ("y", "volume do pc")])] == \
        ["Som do PC", "Volume do PC", "Música do PC"]


def test_names_alexa_would_confuse():
    items = defaults([])
    assert name_problem("", items)
    assert name_problem("volume do pc", items)
    assert name_problem("TV", items, alexa_devices=["TV"])
    assert name_problem("x" * 33, items)
    assert name_problem("Spotify", items) is None
    assert name_problem("Som do PC", items, ignore="sound") is None


def test_add_and_remove(files):
    service.commands(routines=lambda: [])
    spotify = service.add("Spotify", "app", "spotify_spotify.desktop")
    news = service.add("Live da NASA", "site", "youtube.com/@NASA")
    assert news.target == "https://youtube.com/@NASA"
    with pytest.raises(ValueError, match="Escreva o pedido"):
        service.add("Notícias", "request", "  ")
    with pytest.raises(ValueError, match="Já existe"):
        service.add("spotify", "app", "other.desktop")
    with pytest.raises(ValueError, match="tipo desconhecido"):
        service.add("Café", "coffee")
    assert [c.id for c in service.commands()][-2:] == ["spotify", "live-da-nasa"]
    assert service.remove(spotify.id)
    assert not service.remove("sound")
    assert not service.remove("missing")
    assert "spotify" not in [c.id for c in service.commands()]


def test_broken_list_keeps_what_is_good():
    items = parse([{"id": "Bad!", "name": "x", "type": "app"}, {"id": "a", "name": "A", "type": "app"},
                   {"id": "b", "name": "B", "type": "volume"}, "junk"])
    assert [c.id for c in items] == ["sound", "b"]
    assert parse(None) is None


def test_phrases_and_description():
    routine = Command("modo-gamer", "Modo gamer", "routine", "modo-gamer")
    assert phrases(routine)[0] == ("Alexa, liga o Modo gamer", "começa a rotina")
    assert phrases(Command("x", "Bloqueio", "lock")) == [("Alexa, liga o Bloqueio", "bloqueia a tela")]
    assert describe(routine, "Modo gamer") == "Rotina do MyLinux: Modo gamer"
    assert describe(Command("sound", "Som do PC", "sound")) == "Mudo (fica sempre)"


def test_percent_and_matter_level():
    assert level_to_percent(76) == 30 and level_to_percent(254) == 100 and level_to_percent(1) == 0
    assert percent_to_level(30) == 76 and percent_to_level(0) == 1 and percent_to_level(100) == 254


def test_failure_outcomes():
    assert failure("o som não mudou") == "erro: o som não mudou"
    assert failure_reason("erro: o som não mudou") == "o som não mudou"
    assert failure_reason("mutou") is None


def test_sound_reads_volume_and_changes_through_wpctl():
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        out = "Volume: 0.92 [MUTED]\n" if argv[1] == "get-volume" else ""
        return subprocess.CompletedProcess(argv, 0, out, "")

    sound = Sound(run)
    assert sound.read() == (True, 92) and sound.muted() is True
    assert sound.mute(False)
    assert calls[-1] == ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"]
    assert sound.set_volume(30)
    assert calls[-1] == ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "0.30"]
    assert Sound(lambda argv, **k: subprocess.CompletedProcess(argv, 0, "Volume: 0.40\n", "")).read() == (False, 40)
    assert Sound(lambda argv, **k: subprocess.CompletedProcess(argv, 1, "", "erro")).read() is None


def test_each_type_does_its_thing():
    actions = fake_actions()

    def command(kind, target=""):
        return Command(kind, kind.title(), kind, target)

    assert actions.run(command("sound"), False) == "mutou" and actions.sound.is_muted is True
    assert actions.set_level(command("volume"), 30) == "volume em 30%" and actions.sound.volume == 30
    assert actions.set_level(command("sound"), 30) is None
    assert actions.run(command("music"), True) == "tocou a música"
    assert actions.run(command("music"), True) is None
    assert actions.run(command("routine", "trabalho"), True) == "começou trabalho"
    assert actions.run(command("routine", "modo-gamer"), False) is None
    assert actions.run(command("routine", "trabalho"), False) == "voltou ao normal"
    assert actions.run(command("app", "spotify.desktop"), True) == "abriu App"
    assert actions.run(command("app", "spotify.desktop"), False) is None
    assert actions.run(command("site", "https://youtube.com/@NASA"), True)
    assert actions.run(command("request", "abre o YouTube"), True)
    assert actions.run(command("lock"), True) == "bloqueou a tela"
    assert actions.run(command("suspend"), True) == "suspendeu o PC"
    assert actions.done == [("app", "spotify.desktop"), ("site", "https://youtube.com/@NASA"),
                            ("request", "abre o YouTube"), ("lock",), ("suspend",)]


def test_pc_state_for_alexa():
    actions = fake_actions(FakeSound(muted=True, volume=40))
    actions.routines().active_now = "trabalho"
    items = defaults(ROUTINES) + [Command("spotify", "Spotify", "app", "spotify.desktop")]
    on, levels = actions.state(items)
    assert on == {"sound": False, "volume": False, "music": False, "modo-gamer": False, "trabalho": True}
    assert levels == {"volume": 40}


def test_switch_on_opens_the_bridge_with_the_devices(files):
    saved = service.set_enabled(True)
    running, opened = bridge(files, sound=FakeSound(muted=True, volume=30))
    running.tick()
    assert len(opened) == 1
    argv = opened[0].argv
    assert argv[0] == "/opt/node/bin/node" and argv[1] == str(files / "matter-bridge" / "bridge.mjs")
    options = options_of(argv)
    assert options["--passcode"] == str(saved.passcode)
    assert options["--discriminator"] == str(saved.discriminator)
    assert options["--serial"] == saved.serial
    assert options["--interface"] == "enp5s0"
    assert options["--data"] == str(files / "matter")
    devices = {d["id"]: d for d in json.loads(options["--devices"])}
    assert devices["sound"] == {"id": "sound", "name": "Som do PC", "type": "plug", "momentary": False, "on": False}
    assert devices["volume"]["type"] == "dimmer" and devices["volume"]["level"] == 76
    assert devices["trabalho"]["on"] is False
    assert State.load().opening
    running.tick()
    assert len(opened) == 1
    running.stop()


def test_one_tap_starts_off_and_marked(files):
    service.set_enabled(True)
    service.commands(routines=lambda: [])
    service.add("Spotify", "app", "spotify.desktop")
    running, opened = bridge(files)
    running.tick()
    spotify = next(d for d in json.loads(options_of(opened[0].argv)["--devices"]) if d["id"] == "spotify")
    assert spotify["momentary"] is True and spotify["on"] is False
    running.stop()


def test_switch_off_closes_the_bridge(files):
    service.set_enabled(True)
    running, opened = bridge(files)
    running.tick()
    service.set_enabled(False)
    running.tick()
    assert opened[0].proc.terminated
    assert running._proc is None


def test_new_command_reopens_the_bridge(files):
    service.set_enabled(True)
    running, opened = bridge(files)
    running.tick()
    service.add("Spotify", "app", "spotify.desktop")
    running.tick()
    assert opened[0].proc.terminated and len(opened) == 2
    assert "spotify" in options_of(opened[1].argv)["--devices"]
    running.tick()
    assert len(opened) == 2
    running.stop()


def test_ready_and_pairing_with_alexa(files):
    service.set_enabled(True)
    running, _ = bridge(files)
    running.tick()
    running.on_event({"event": "ready", "paired": False, "qr": "MT:Y.K9", "qrMatrix": ["101"],
                      "code": "11403521097", "fabrics": []})
    state = State.load()
    assert state.running and not state.opening and not state.paired and state.code == "11403521097"
    running.on_event({"event": "commissioning", "paired": True,
                      "fabrics": [{"index": 1, "label": "", "vendor": AMAZON}], "qr": "MT:Y.K9",
                      "code": "11403521097"})
    state = State.load()
    assert state.paired and state.alexa
    running.stop()


def test_alexa_turns_the_sound_off_and_the_pc_mutes(files):
    service.set_enabled(True)
    sound = FakeSound(muted=False)
    running, opened = bridge(files, sound=sound)
    running.tick()
    running.on_event({"event": "command", "device": "sound", "on": False})
    assert sound.requests == [True]
    state = State.load()
    assert state.muted is True and state.last == "Som do PC: mutou" and state.last_at > 0
    assert opened[0].proc.updates() == [{"state": {"volume": False}}]
    running.on_event({"event": "command", "device": "sound", "on": True})
    assert State.load().last == "Som do PC: voltou o som"
    running.on_event({"event": "command", "device": "missing", "on": True})
    running.stop()


def test_alexa_changes_the_volume(files):
    service.set_enabled(True)
    sound = FakeSound(volume=50)
    running, opened = bridge(files, sound=sound)
    running.tick()
    running.on_event({"event": "level", "device": "volume", "level": 76})
    assert sound.volume == 30 and State.load().last == "Volume do PC: volume em 30%"
    running.watch_pc()
    assert opened[0].proc.updates() == []
    running.stop()


def test_alexa_turns_a_routine_on_and_off(files):
    service.set_enabled(True)
    actions = fake_actions()
    running, opened = bridge(files, actions=actions)
    running.tick()
    running.on_event({"event": "command", "device": "trabalho", "on": True})
    assert actions.routines().requests == [("turn_on", "trabalho")]
    running.watch_pc()
    assert opened[0].proc.updates() == []
    actions.routines().active_now = "modo-gamer"
    running.watch_pc()
    assert opened[0].proc.updates() == [{"state": {"modo-gamer": True, "trabalho": False}}]
    running.stop()


def test_one_tap_opens_and_keeps_no_state(files):
    service.set_enabled(True)
    service.commands(routines=lambda: [])
    service.add("Spotify", "app", "spotify.desktop")
    actions = fake_actions()
    running, opened = bridge(files, actions=actions)
    running.tick()
    running.on_event({"event": "command", "device": "spotify", "on": True})
    running.on_event({"event": "command", "device": "spotify", "on": False})
    assert actions.done == [("app", "spotify.desktop")]
    assert State.load().last == "Spotify: abriu Spotify"
    running.watch_pc()
    assert opened[0].proc.updates() == []
    running.stop()


def test_failing_wpctl_becomes_a_visible_error(files):
    service.set_enabled(True)
    sound = FakeSound()
    sound.works = False
    running, _ = bridge(files, sound=sound)
    running.tick()
    running.on_event({"event": "command", "device": "sound", "on": False})
    assert State.load().error == "Som do PC: o som não mudou"
    running.stop()


def test_action_that_raises_is_recorded(files):
    service.set_enabled(True)
    actions = fake_actions()
    actions._screen_locker = lambda: 1 / 0
    service.commands(routines=lambda: [])
    service.add("Bloqueio do PC", "lock")
    running, _ = bridge(files, actions=actions)
    running.tick()
    running.on_event({"event": "command", "device": "bloqueio-do-pc", "on": True})
    assert State.load().error.startswith("Bloqueio do PC: division by zero")
    running.stop()


def test_pc_muted_from_the_keyboard_tells_the_bridge(files):
    service.set_enabled(True)
    sound = FakeSound(muted=False, volume=50)
    running, opened = bridge(files, sound=sound)
    running.tick()
    running.watch_pc()
    assert opened[0].proc.updates() == []
    sound.is_muted = True
    running.watch_pc()
    sound.is_muted, sound.volume = False, 80
    running.watch_pc()
    assert opened[0].proc.updates() == [
        {"state": {"sound": False, "volume": False}},
        {"state": {"sound": True, "volume": True}, "level": {"volume": 203}},
    ]
    assert State.load().muted is False
    running.stop()


def test_forget_closes_deletes_and_reopens_with_a_new_code(files):
    service.set_enabled(True)
    running, opened = bridge(files)
    running.tick()
    (files / "matter" / "mylinux-pc").mkdir(parents=True)
    fresh = service.forget()
    running.tick()
    assert opened[0].proc.terminated
    assert not (files / "matter").exists()
    running.tick()
    assert len(opened) == 2
    assert options_of(opened[1].argv)["--passcode"] == str(fresh.passcode)
    running.stop()


def test_not_prepared_does_not_open_and_says_so(files):
    service.set_enabled(True)
    running, opened = bridge(files, ready=False)
    running.tick()
    assert opened == []
    assert "Preparar" in State.load().error
    running.clock.now += 1000
    running.tick()
    assert opened == []


def test_bridge_that_falls_retries_later(files):
    service.set_enabled(True)
    running, opened = bridge(files)
    running.tick()
    running._proc = None
    running._fail("a ponte parou")
    running.tick()
    assert len(opened) == 1
    running.clock.now += service.RETRY_S[0]
    running.tick()
    assert len(opened) == 2
    running.stop()


def test_bridge_exit_is_read_as_a_failure(files):
    service.set_enabled(True)
    running, _ = bridge(files)
    proc = FakeProc()
    running._proc = proc
    for line in (json.dumps({"event": "error", "message": "porta ocupada"}), "not json"):
        proc._lines.put(line + "\n")
    proc._lines.put(None)
    running._read(proc)
    assert running._proc is None and State.load().error == "porta ocupada"


def test_summary_for_the_window(files, monkeypatch):
    monkeypatch.setattr(service, "is_ready", lambda *a, **k: True)
    service.set_enabled(True)
    State(pid=os.getpid(), running=True, code="11403521097", qr="MT:Y", qr_matrix=["1"], interface="enp5s0").save()
    info = service.summary()
    assert info["on"] and info["ready"] and info["running"] and not info["paired"]
    assert info["code"] == "1140-352-1097" and info["qrMatrix"] == ["1"]
    assert "enp5s0" in info["firewall"]
    State(pid=99999999, running=True).save()
    assert "serviço do MyLinux" in service.summary()["error"]


def test_page_texts():
    pytest.importorskip("gi")
    from mylinux.alexa_bridge.page import qr_pixels, status_text

    data, side = qr_pixels(["10", "01"], module=1, border=1)
    assert side == 4 and len(data) == 4 * 4 * 3
    assert data[3 * 5:3 * 6] == b"\x00\x00\x00" and data[3 * 6:3 * 7] == b"\xff\xff\xff"
    base = {"on": True, "ready": True, "error": "", "opening": False, "running": True, "alexa": False,
            "paired": False, "muted": None}
    assert status_text({**base, "on": False, "ready": False})[0] == "Desligado"
    assert status_text(base)[0] == "Esperando o pareamento"
    assert status_text({**base, "alexa": True, "muted": True})[1].endswith("O PC está mudo agora.")
    assert status_text({**base, "error": "x"})[:2] == ("A ponte não está funcionando", "x")
    assert status_text(base, "Instalando")[3] is True


@pytest.mark.skipif(os.environ.get("MYLINUX_MATTER_TEST") != "1", reason="abre a ponte Matter de verdade na rede")
def test_real_bridge_with_controller(tmp_path):
    node = node_binary()
    if node is None or not (BRIDGE / "node_modules" / "@matter" / "main").exists():
        pytest.skip("sem Node 20+ ou sem npm ci na pasta bridge/")
    interface = home_interface() or ""
    items = defaults([("trabalho", "Trabalho")]) + [Command("spotify", "Spotify", "app", "spotify.desktop")]
    devices = service.bridge_devices(items, {"sound": True, "volume": True, "trabalho": False}, {"volume": 50})
    args = [str(node), str(BRIDGE / "bridge.mjs"), "--data", str(tmp_path / "bridge"), "--port", "5541",
            "--passcode", "34567891", "--discriminator", "1234", "--serial", "test",
            "--devices", json.dumps(devices)]
    if interface:
        args += ["--interface", interface]
    steps = [
        {"name": "Som do PC", "action": "off"},
        {"name": "Volume do PC", "action": "level", "value": 76},
        {"name": "Trabalho", "action": "on"},
        {"name": "Spotify", "action": "on"},
        {"name": "Spotify", "action": "wait", "onOff": False},
        {"action": "signal", "id": "pc"},
        {"name": "Som do PC", "action": "wait", "onOff": True},
        {"name": "Volume do PC", "action": "wait", "level": 200},
    ]
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, bufsize=1)
    try:
        ready = json.loads(proc.stdout.readline())
        assert ready["event"] == "ready" and len(ready["qrMatrix"]) == 21
        controller = subprocess.Popen([str(node), str(BRIDGE / "test-controller.mjs"), "--data", str(tmp_path / "ctrl"),
                                       "--code", ready["code"], "--steps", json.dumps(steps),
                                       *(["--interface", interface] if interface else [])],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1)
        results = []
        for line in controller.stdout:
            result = json.loads(line)
            results.append(result)
            if result["step"] == "signal":
                proc.stdin.write(json.dumps({"state": {"sound": True}, "level": {"volume": 200}}) + "\n")
                proc.stdin.flush()
        controller.wait(timeout=60)
        proc.stdin.close()
        events = [json.loads(line) for line in proc.stdout]
        assert all(r["ok"] for r in results), results
        assert [(e["device"], e.get("on", e.get("level"))) for e in events
                if e["event"] in ("command", "level")] == [("sound", False), ("volume", 76), ("trabalho", True),
                                                          ("spotify", True)]
    finally:
        proc.kill()
        shutil.rmtree(tmp_path, ignore_errors=True)
