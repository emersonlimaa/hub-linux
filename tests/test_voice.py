import io
import json
import os
import sys
import time
from pathlib import Path

import pytest

from mylinux.ask import voice
from mylinux.ask.voice import Listener, VoiceSettings, VoiceState
from mylinux.ask.wake import clean_name, is_stop, request_after_call, vocabulary
from mylinux.remote.api import Api, ApiError


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(voice, "SETTINGS_FILE", tmp_path / "voice.json")
    monkeypatch.setattr(voice, "STATE_FILE", tmp_path / "voice-state.json")
    monkeypatch.setattr(voice, "LOG_FILE", tmp_path / "voice-listener.log")
    monkeypatch.setattr(voice, "VENV", tmp_path / "venv")
    monkeypatch.setattr(voice, "VOCABULARY_FILE", tmp_path / "voice-vocabulary.txt")
    monkeypatch.setattr(voice, "NVIDIA_DRIVER", tmp_path / "no-nvidia-driver")
    monkeypatch.setattr(voice, "system_libraries", lambda: set())
    return tmp_path


def make_ready(tmp_path: Path) -> None:
    (tmp_path / "venv" / "bin").mkdir(parents=True)
    (tmp_path / "venv" / "bin" / "python").write_text("")
    (tmp_path / "venv" / "lib" / "python3.12" / "site-packages" / "faster_whisper").mkdir(parents=True)


def import_listener_script():
    sys.path.insert(0, str(Path(voice.LISTENER).parent))
    try:
        import whisper_listener
    finally:
        sys.path.pop(0)
    return whisper_listener


@pytest.mark.parametrize("text, expected", [
    ("Orion, liga as luzes.", "liga as luzes"),
    ("Orion volume em 30", "volume em 30"),
    ("Ei Orion, abre o Steam", "abre o Steam"),
    ("Oron, muta o PC", "muta o PC"),
    ("Orionn. Abre o Discord", "Abre o Discord"),
    ("O rion, abre o Gmail", "abre o Gmail"),
    ("Órion, pausa a música", "pausa a música"),
    ("Orion.", ""),
    ("Orion", ""),
    ("Oriental é uma direção", None),
    ("PC, abre o YouTube", None),
    ("Abre o YouTube", None),
    ("", None),
])
def test_only_phrases_that_start_with_the_name_become_requests(text, expected):
    assert request_after_call(text, "Orion") == expected


def test_the_default_name_is_pc():
    assert request_after_call("PC, abre o YouTube") == "abre o YouTube"
    assert request_after_call("Orion, abre o YouTube") is None


def test_name_with_two_words():
    assert request_after_call("Dona Rosa, liga a luz", "Dona Rosa") == "liga a luz"
    assert request_after_call("dona roza liga a luz", "Dona Rosa") == "liga a luz"
    assert request_after_call("Dona, liga a luz", "Dona Rosa") is None


@pytest.mark.parametrize("text, expected", [
    ("PC, abre a live do canal na Kick.", "abre a live do canal na Kick"),
    ("Pc abre o YouTube no Chrome", "abre o YouTube no Chrome"),
    ("P.C., abre o Steam!", "abre o Steam"),
    ("Pê cê, abre o Spotify", "abre o Spotify"),
    ("Ei PC, abre o Discord", "abre o Discord"),
    ("Ok, computador: abre o Gmail.", "abre o Gmail"),
    ("PC.", ""),
    ("PC", ""),
    ("Abre o YouTube", None),
    ("O PC está lento hoje", None),
    ("Legendas pela comunidade Amara.org", None),
    ("", None),
])
def test_the_name_pc_keeps_the_ways_whisper_writes_it(text, expected):
    assert request_after_call(text, "PC") == expected


def test_names_that_work():
    assert clean_name("Orion") == "Orion"
    assert clean_name("  Dona   Rosa ") == "Dona Rosa"
    assert clean_name("Íris") == "Íris" and clean_name("Ana-Lu") == "Ana-Lu"
    assert clean_name("R2D2") is None and clean_name("A") is None and clean_name("x" * 25) is None
    assert clean_name("um dois tres quatro") is None and clean_name(None) is None


def test_name_and_model_change_and_are_checked(files):
    path = files / "voice.json"
    assert VoiceSettings.load(path) == VoiceSettings(on=False, model="turbo", name="PC")
    voice.update(path, name="  Íris ")
    assert VoiceSettings.load(path).name == "Íris"
    with pytest.raises(ValueError):
        voice.update(path, name="R2")
    with pytest.raises(ValueError):
        voice.update(path, model="medium")
    voice.update(path, model="small")
    assert VoiceSettings.load(path) == VoiceSettings(on=False, model="small", name="Íris")
    assert voice.summary(path, files / "voice-state.json")["name"] == "Íris"


def test_vocabulary_for_whisper():
    text = vocabulary("Orion", ["Esquerda", "Ar condicionado da sala", "AnyDesk", "orion", "Esquerda", "Luzes"])
    assert text.startswith("Orion, pedidos de voz ao Orion: Esquerda, Ar condicionado da sala, AnyDesk, Luzes, ")
    assert text.count("Esquerda") == 1 and text.count("Orion") == 2 and "luzes" not in text
    assert text.endswith("rotina.")
    long = vocabulary("Orion", [f"App número {i}" for i in range(200)])
    assert len(long) <= 701 and long.endswith(".")


def test_stop_listening_by_voice():
    assert is_stop("para de ouvir")
    assert is_stop("Pare de escutar.")
    assert is_stop("desliga o microfone")
    assert not is_stop("abre o YouTube")


def listener(files, asked, clock=None, **kwargs):
    sounds = []
    result = Listener(ask=asked.append, clock=clock or Clock(), sound=lambda: sounds.append(1),
                      settings_path=files / "voice.json", state_path=files / "voice-state.json", **kwargs)
    return result, sounds


def test_phrase_with_the_call_asks_the_pc(files):
    asked = []
    listening, sounds = listener(files, asked)
    listening.on_phrase("Abre o YouTube")
    assert asked == [] and sounds == []
    state = VoiceState.load(files / "voice-state.json")
    assert state.heard == "Abre o YouTube" and not state.request
    listening.on_phrase("PC, abre a live do canal na Kick.")
    assert asked == ["abre a live do canal na Kick"] and sounds == [1]
    assert VoiceState.load(files / "voice-state.json").request


def test_new_name_counts_without_reopening(files):
    make_ready(files)
    voice.set_enabled(True, files / "voice.json")
    asked, spawned = [], []
    listening, _ = listener(files, asked, spawn=lambda argv, **kw: spawned.append(argv) or FakeProc([]),
                            cuda=lambda: None)
    listening._read = lambda p: None
    listening.tick()
    assert "PC, pedidos de voz ao PC:" in (files / "voice-vocabulary.txt").read_text()
    voice.update(files / "voice.json", name="Íris")
    listening.tick()
    assert len(spawned) == 1
    assert (files / "voice-vocabulary.txt").read_text().startswith("Íris, pedidos de voz ao Íris:")
    listening.on_phrase("PC, abre o Steam")
    listening.on_phrase("Iris, abre o Steam")
    assert asked == ["abre o Steam"]


def test_call_alone_waits_for_the_next_phrase(files):
    asked, clock = [], Clock()
    listening, sounds = listener(files, asked, clock)
    listening.on_phrase("PC.")
    assert asked == [] and sounds == [1]
    assert VoiceState.load(files / "voice-state.json").waiting
    clock.now += 3
    listening.on_phrase("Abre o Steam.")
    assert asked == ["Abre o Steam"]
    assert not VoiceState.load(files / "voice-state.json").waiting
    listening.on_phrase("PC")
    clock.now += voice.ARMED_S + 1
    listening.on_phrase("Abre o Spotify")
    assert asked == ["Abre o Steam"]


def test_stop_by_voice_turns_the_switch_off(files):
    voice.set_enabled(True, files / "voice.json")
    asked = []
    listening, sounds = listener(files, asked)
    listening.on_phrase("PC, para de ouvir.")
    assert asked == [] and sounds == [1]
    assert not VoiceSettings.load(files / "voice.json").on


def test_failed_request_keeps_listening(files):
    def broken(text):
        raise RuntimeError("sem rede")

    listening = Listener(ask=broken, clock=Clock(), sound=lambda: None, settings_path=files / "voice.json",
                         state_path=files / "voice-state.json")
    listening.on_phrase("PC, abre o Steam")
    assert VoiceState.load(files / "voice-state.json").request


class FakeProc:
    def __init__(self, lines, code=0):
        self.stdout = io.StringIO("".join(json.dumps(line) + "\n" for line in lines))
        self.code = code
        self.terminated = False

    def wait(self, timeout=None):
        return self.code

    def terminate(self):
        self.terminated = True

    def kill(self):
        pass


def test_switch_opens_and_closes_the_listener(files):
    make_ready(files)
    spawned, envs = [], []
    proc = FakeProc([])

    def spawn(argv, **kwargs):
        spawned.append(argv)
        envs.append(kwargs["env"])
        return proc

    listening, _ = listener(files, [], spawn=spawn, cuda=lambda: None)
    listening._read = lambda p: None
    listening.tick()
    assert spawned == []
    voice.set_enabled(True, files / "voice.json")
    listening.tick()
    assert len(spawned) == 1
    argv = spawned[0]
    assert argv[0] == str(files / "venv" / "bin" / "python") and argv[1] == "-I"
    assert argv[2].endswith("whisper_listener.py") and argv[argv.index("--model") + 1] == "large-v3-turbo"
    assert argv[argv.index("--device") + 1] == "cpu"
    assert argv[argv.index("--vocabulary") + 1] == str(files / "voice-vocabulary.txt")
    assert "/cuda" not in envs[0].get("LD_LIBRARY_PATH", "")
    assert VoiceState.load(files / "voice-state.json").loading
    listening.tick()
    assert len(spawned) == 1
    voice.set_enabled(False, files / "voice.json")
    listening.tick()
    assert proc.terminated and listening._proc is None


def test_listener_events_become_live_state(files):
    make_ready(files)
    voice.set_enabled(True, files / "voice.json")
    asked = []
    proc = FakeProc([
        {"event": "loading", "model": "small"},
        {"event": "ready", "model": "small"},
        {"event": "speaking"},
        {"event": "partial", "text": "PC, abre a"},
    ])
    listening, _ = listener(files, asked, spawn=lambda argv, **kw: proc, cuda=lambda: None)
    listening._open("small")
    state_path = files / "voice-state.json"
    for _ in range(100):
        if listening._proc is None:
            break
        time.sleep(0.01)
    assert listening._failures == 1 and listening._retry_at == 100.0 + voice.RETRY_S[0]
    assert "parou" in VoiceState.load(state_path).error

    listening._proc = object()
    listening.state = VoiceState(pid=os.getpid())
    for event in ({"event": "ready", "device": "cuda"}, {"event": "speaking"},
                  {"event": "partial", "text": "PC, abre a"}, {"event": "unknown"}):
        listening.on_event(event)
    info = voice.summary(files / "voice.json", state_path)
    assert info["listening"] and info["speaking"] and info["partial"] == "PC, abre a"
    assert info["device"] == "cuda" and info["name"] == "PC"
    listening.on_event({"event": "phrase", "text": "PC, abre a live do canal."})
    info = voice.summary(files / "voice.json", state_path)
    assert not info["speaking"] and info["partial"] == "" and info["request"]
    assert info["heard"] == "PC, abre a live do canal." and info["heardAt"] > 0 and asked == ["abre a live do canal"]


class Inline:
    def __init__(self, target, args, **kwargs):
        self._run = lambda: target(*args)

    def start(self):
        self._run()


def test_listener_error_is_shown_and_retried(files, monkeypatch):
    make_ready(files)
    voice.set_enabled(True, files / "voice.json")
    clock = Clock()
    procs = []

    def spawn(argv, **kw):
        procs.append(FakeProc([{"event": "error", "message": "o microfone parou"}], code=1))
        return procs[-1]

    listening, _ = listener(files, [], clock, spawn=spawn, cuda=lambda: None)
    monkeypatch.setattr(voice.threading, "Thread", Inline)
    listening.tick()
    assert len(procs) == 1 and VoiceState.load(files / "voice-state.json").error == "o microfone parou"
    listening.tick()
    assert len(procs) == 1
    clock.now += voice.RETRY_S[0]
    listening.tick()
    assert len(procs) == 2
    for wait in voice.RETRY_S[1:]:
        clock.now += wait
        listening.tick()
    assert len(procs) == 4
    clock.now += 1000
    listening.tick()
    assert len(procs) == 4
    voice.set_enabled(False, files / "voice.json")
    listening.tick()
    assert VoiceState.load(files / "voice-state.json").error == ""
    voice.set_enabled(True, files / "voice.json")
    listening.tick()
    assert len(procs) == 5


def test_not_prepared(files):
    voice.set_enabled(True, files / "voice.json")
    listening, _ = listener(files, [], spawn=lambda *a, **k: pytest.fail("abriu sem o ambiente"))
    listening.tick()
    assert "Preparar" in VoiceState.load(files / "voice-state.json").error
    info = voice.summary(files / "voice.json", files / "voice-state.json")
    assert not info["prepared"] and info["on"]
    make_ready(files)
    opened = []
    listening.spawn = lambda argv, **kw: opened.append(argv) or FakeProc([])
    listening.cuda = lambda: None
    listening._read = lambda p: None
    listening.tick()
    assert len(opened) == 1


def test_summary_when_the_service_is_not_running(files):
    voice.set_enabled(True, files / "voice.json")
    VoiceState(pid=999_999_999, listening=True, speaking=True, partial="PC").save(files / "voice-state.json")
    info = voice.summary(files / "voice.json", files / "voice-state.json")
    assert not info["listening"] and info["partial"] == "" and "serviço do MyLinux" in info["error"]


def test_settings_ignore_unknown_models_and_names(files):
    (files / "voice.json").write_text(json.dumps({"on": "sim", "model": "../../x", "name": "../x"}))
    assert VoiceSettings.load(files / "voice.json") == VoiceSettings(on=False, model="turbo", name="PC")
    (files / "voice.json").write_text("[]")
    assert VoiceSettings.load(files / "voice.json") == VoiceSettings()
    (files / "voice-state.json").write_text("[]")
    assert VoiceState.load(files / "voice-state.json") == VoiceState()


def fake_cuda(folder: Path, libs: tuple[str, ...] = voice.CUDA_LIBS) -> Path:
    folder.mkdir(parents=True)
    for lib in libs:
        (folder / lib).write_text("")
    return folder


def test_cuda_libraries_come_from_the_pip_wheels_in_the_voice_environment(files):
    assert voice.cuda_libs(system=set()) is None
    site = files / "venv" / "lib" / "python3.12" / "site-packages"
    cublas = fake_cuda(site / "nvidia" / "cublas" / "lib", ("libcublas.so.12", "libcublasLt.so.12"))
    assert voice.cuda_libs(system=set()) is None
    cudnn = fake_cuda(site / "nvidia" / "cudnn" / "lib", ("libcudnn.so.9", "libcudnn_ops.so.9"))
    assert voice.cuda_libs(system=set()) == [cublas, cudnn]


def test_cuda_libraries_on_the_system_path_need_no_extra_folder(files):
    assert voice.cuda_libs(system=set(voice.CUDA_LIBS)) == []
    assert voice.cuda_libs(system={"libcublas.so.12"}) is None


def test_gpu_listener_with_cuda_libraries_and_fallback(files):
    make_ready(files)
    voice.set_enabled(True, files / "voice.json")
    clock, spawned = Clock(), []
    libs = fake_cuda(files / "libs")

    def spawn(argv, **kw):
        spawned.append((argv, kw["env"]))
        return FakeProc([{"event": "loading"}], code=-6)

    listening, _ = listener(files, [], clock, spawn=spawn, cuda=lambda: [libs])
    listening._read = lambda p: None
    listening._open("turbo")
    argv, env = spawned[0]
    assert argv[argv.index("--device") + 1] == "cuda"
    assert env["LD_LIBRARY_PATH"].split(":")[0] == str(libs)
    Listener._read(listening, listening._proc)
    assert listening._cpu_only and listening._proc is None
    clock.now += voice.RETRY_S[0]
    listening.tick()
    argv, env = spawned[1]
    assert argv[argv.index("--device") + 1] == "cpu"
    assert str(libs) not in env.get("LD_LIBRARY_PATH", "")


def test_prepare_creates_the_environment_offline_first(files, monkeypatch):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if command[1] == "venv":
            make_ready(files)
        if "--offline" in command:
            raise voice.subprocess.CalledProcessError(1, command, "", "sem cache")

    monkeypatch.setattr(voice, "uv_binary", lambda: "/usr/bin/uv")
    monkeypatch.setattr(voice, "VOICE_DIR", files / "voice")
    monkeypatch.setattr(voice.subprocess, "run", run)
    said = []
    assert voice.prepare(said.append)
    assert [c[1] for c in calls] == ["venv", "pip", "pip"] and "--offline" in calls[1]
    assert said[0].startswith("criando o ambiente") and "(da internet)" in said[-1]


def test_prepare_adds_the_cuda_wheels_when_an_nvidia_driver_is_present(files, monkeypatch):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if command[1] == "venv":
            make_ready(files)

    driver = files / "nvidia-version"
    driver.write_text("NVRM")
    monkeypatch.setattr(voice, "NVIDIA_DRIVER", driver)
    monkeypatch.setattr(voice, "uv_binary", lambda: "/usr/bin/uv")
    monkeypatch.setattr(voice, "VOICE_DIR", files / "voice")
    monkeypatch.setattr(voice.subprocess, "run", run)
    said = []
    assert voice.prepare(said.append)
    assert calls[-1][-len(voice.CUDA_PACKAGES):] == list(voice.CUDA_PACKAGES)
    assert "CUDA" in said[-1]


def test_gpu_listener_through_the_system_libraries(files):
    make_ready(files)
    voice.set_enabled(True, files / "voice.json")
    spawned = []

    def spawn(argv, **kw):
        spawned.append((argv, kw["env"]))
        return FakeProc([])

    listening, _ = listener(files, [], spawn=spawn, cuda=lambda: [])
    listening._read = lambda p: None
    listening._open("small")
    argv, env = spawned[0]
    assert argv[argv.index("--device") + 1] == "cuda"
    assert env.get("LD_LIBRARY_PATH", "") == voice.os.environ.get("LD_LIBRARY_PATH", "")


def test_prepare_without_uv(monkeypatch):
    monkeypatch.setattr(voice, "uv_binary", lambda: None)
    said = []
    assert not voice.prepare(said.append) and "uv" in said[0]


def test_phone_turns_the_pc_microphone_on_and_off(files):
    api = Api()
    with pytest.raises(ApiError) as missing:
        api.voice_switch({})
    assert missing.value.status == 400
    with pytest.raises(ApiError) as not_ready:
        api.voice_switch({"on": True})
    assert not_ready.value.status == 409 and "Preparar" in str(not_ready.value)
    make_ready(files)
    assert api.voice_switch({"on": True})["on"]
    assert VoiceSettings.load().on
    assert not api.voice_switch({"on": False})["on"]
    assert api._voice()["prepared"]


def test_spoken_request_from_the_phone_is_marked(tmp_path):
    from mylinux.ask.store import Store
    from test_ask import make

    requests, _ = make(Store(folder=tmp_path / "ask"))
    api = Api(requests=requests)
    spoken = api.ask_pc({"text": "abre o steam", "voice": True})
    typed = api.ask_pc({"text": "steam"})
    assert spoken["voice"] and not typed["voice"]


def test_phrases_split_on_silence():
    np = pytest.importorskip("numpy")
    listener_script = import_listener_script()
    events = []
    phrases = listener_script.Phrases(lambda: events.append("start"), lambda frames: events.append("audio"),
                                      lambda audio: events.append(("end", len(audio))))
    quiet = np.full(listener_script.FRAME, 20, dtype=np.int16)
    t = np.arange(listener_script.FRAME) / listener_script.RATE
    loud = (np.sin(2 * np.pi * 220 * t) * 3000).astype(np.int16)
    for _ in range(30):
        phrases.feed(quiet)
    assert events == [] and 15 < phrases.floor < 25
    phrases.feed(loud)
    for _ in range(5):
        phrases.feed(quiet)
    assert events == []
    for _ in range(33):
        phrases.feed(loud)
    assert events[0] == "start"
    for _ in range(40):
        phrases.feed(quiet)
    ends = [e for e in events if isinstance(e, tuple)]
    assert len(ends) == 1
    seconds = ends[0][1] / listener_script.RATE
    assert 1.5 < seconds < 2.4


def test_listener_vocabulary_and_echo(tmp_path):
    pytest.importorskip("numpy")
    listener_script = import_listener_script()
    prompt = "Orion, pedidos de voz ao Orion: Esquerda, Ar condicionado da sala, AnyDesk, lâmpadas, luzes, volume."
    assert listener_script.echo(prompt, prompt)
    assert listener_script.echo("Esquerda, Ar-condicionado da sala, AnyDesk.", prompt)
    assert not listener_script.echo("Orion, liga a Esquerda.", prompt)
    assert not listener_script.echo("Orion.", prompt)
    vocab = listener_script.Vocabulary(str(tmp_path / "vocab.txt"))
    assert vocab.current() == listener_script.PROMPT
    (tmp_path / "vocab.txt").write_text(prompt)
    assert vocab.current() == prompt
    (tmp_path / "vocab.txt").write_text("Íris, pedidos de voz ao Íris: TV.")
    assert vocab.current().startswith("Íris")


def test_listener_events_are_json_lines(capsys):
    pytest.importorskip("numpy")
    listener_script = import_listener_script()
    listener_script.emit("phrase", text="Orion, abre o Steam", duration=1.2)
    assert json.loads(capsys.readouterr().out) == {"event": "phrase", "text": "Orion, abre o Steam", "duration": 1.2}
    args = listener_script.parse_args(["--model", "small", "--device", "cuda", "--vocabulary", "/v.txt"])
    assert (args.model, args.device, args.vocabulary, args.input) == ("small", "cuda", "/v.txt", None)


def test_pc_page_voice_row(files):
    gi = pytest.importorskip("gi")
    gi.require_version("Adw", "1")
    from gi.repository import Adw

    Adw.init()
    from mylinux.ask.page import AskPage, voice_text

    class Window:
        toasts = []

        def toast(self, text):
            self.toasts.append(text)

    window = Window()
    section = AskPage(window).voice
    assert section.prepare_button.get_visible() and not section.switch.get_sensitive()
    assert section.row.get_title() == "A voz do PC não está preparada"
    section.switch.set_active(True)
    assert not VoiceSettings.load().on

    make_ready(files)
    section.refresh()
    assert not section.prepare_button.get_visible() and section.switch.get_sensitive()
    section.switch.set_active(True)
    assert VoiceSettings.load().on
    voice.set_enabled(False)
    section.refresh()
    assert not section.switch.get_active() and not VoiceSettings.load().on

    section.name_row.set_text("Íris")
    section.name_row.emit("apply")
    assert VoiceSettings.load().name == "Íris" and window.toasts[-1] == 'Agora a chamada é "Íris"'
    assert '"Íris, volume em 30"' in section.group.get_description()
    section.name_row.set_text("R2")
    section.name_row.emit("apply")
    assert VoiceSettings.load().name == "Íris" and section.name_row.get_text() == "Íris"
    section.whisper_row.set_selected(1)
    assert VoiceSettings.load().model == "small"

    base = {"on": True, "prepared": True, "model": "turbo", "name": "Orion", "device": "cuda",
            "loading": False, "listening": True, "speaking": False, "partial": "", "waiting": False, "heard": "",
            "heardAt": 0, "request": False, "error": ""}
    assert voice_text({**base, "speaking": True, "partial": "Orion, abre a"})[:2] == ("Ouvindo…", "Orion, abre a")
    assert voice_text({**base, "waiting": True})[:2] == ("Pode falar o pedido",
                                                         'Ouvi "Orion": a próxima frase vira pedido.')
    assert voice_text(base)[0] == 'Ouvindo. Diga "Orion" e o pedido'
    assert voice_text({**base, "heard": "Abre o YouTube"})[1] == \
        'Ouvi: "Abre o YouTube" (sem "Orion" no começo, não é pedido)'
    assert voice_text({**base, "heard": "Orion, abre o Steam", "request": True})[1].endswith("(virou pedido)")
    assert voice_text({**base, "loading": True, "listening": False})[2] is True
    assert voice_text({**base, "error": "o microfone parou"})[:2] == ("Não está ouvindo", "o microfone parou")
    assert voice_text({**base, "on": False})[0] == "Escuta desligada"
