import json
import subprocess
import threading

import pytest

from mylinux import cli
from mylinux.phone import script_runner, scripts
from mylinux.phone.control import NOT_ANSWERING, HandsError, NoReply
from mylinux.phone.device import PhoneError
from mylinux.phone.script_runner import Outcome, Runner
from mylinux.phone.scripts import Script, ScriptError

CAMERA = [
    {"type": "open_app", "package": "com.android.camera"},
    {"type": "wait_for", "text": "Foto", "timeout": 10},
    {"type": "tap", "description": "Tirar foto"},
]


class FakeHands:
    def __init__(self, missing: int = 0, failing_taps: int = 0, on_tap=None):
        self.calls = []
        self.missing = missing
        self.failing_taps = failing_taps
        self.on_tap = on_tap

    def open_app(self, package):
        self.calls.append(("open_app", package))

    def tap(self, index=0, **target):
        self.calls.append(("tap", index, target))
        if self.on_tap is not None:
            self.on_tap()
        if self.failing_taps:
            self.failing_taps -= 1
            raise HandsError("não achei na tela")

    def type_text(self, value):
        self.calls.append(("type_text", value))

    def has(self, **target):
        self.calls.append(("has", target))
        self.missing -= 1
        return self.missing < 0

    def screen_size(self):
        return 1000, 2000

    def swipe(self, *points):
        self.calls.append(("swipe", points))

    def back(self):
        self.calls.append(("back",))

    def home(self):
        self.calls.append(("home",))


class Clock:
    def __init__(self):
        self.now = 0.0
        self.pauses = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.pauses.append(seconds)
        self.now += seconds


def runner(hands, clock=None, on_step=None) -> tuple[Runner, Clock]:
    clock = clock or Clock()
    return Runner(connect=lambda: hands, on_step=on_step, sleep=clock.sleep, clock=clock), clock


@pytest.fixture(autouse=True)
def scripts_file(tmp_path, monkeypatch):
    monkeypatch.setattr(scripts, "FILE", tmp_path / "phone" / "scripts.json")
    monkeypatch.setattr(script_runner, "LOCK_FILE", tmp_path / "script.lock")
    return scripts.FILE


def test_valid_steps_are_normalized():
    assert scripts.check_step({"type": "tap", "text": " Foto ", "index": 0, "extra": 1}) == {"type": "tap",
                                                                                            "text": "Foto"}
    assert scripts.check_step({"type": "tap", "resource_id": "shutter", "index": 2}) == {
        "type": "tap", "resource_id": "shutter", "index": 2}
    assert scripts.check_step({"type": "wait", "seconds": 2.0}) == {"type": "wait", "seconds": 2}
    assert scripts.check_step({"type": "wait", "seconds": 0.5}) == {"type": "wait", "seconds": 0.5}
    assert scripts.check_step({"type": "wait_for", "text": "Pronto"}) == {"type": "wait_for", "text": "Pronto",
                                                                         "timeout": 15}
    assert scripts.check_step({"type": "back", "text": "ignorado"}) == {"type": "back"}


@pytest.mark.parametrize("step, message", [
    ({"type": "dance"}, "tipo de passo desconhecido"),
    ("back", "objeto JSON"),
    ({"type": "tap"}, "diga em que tocar"),
    ({"type": "tap", "text": "a", "description": "b"}, "só um deles"),
    ({"type": "tap", "text": "a", "index": -1}, "posição"),
    ({"type": "tap", "text": "a", "index": True}, "posição"),
    ({"type": "open_app", "package": "camera; reboot"}, "pacote"),
    ({"type": "type_text", "text": "  "}, "texto para digitar"),
    ({"type": "type_text", "text": "x" * 2001}, "2000 letras"),
    ({"type": "wait", "seconds": 61}, "0,1 s a 60 s"),
    ({"type": "wait", "seconds": "2"}, "a espera"),
    ({"type": "wait_for", "text": "Ok", "timeout": 0}, "tempo máximo"),
    ({"type": "swipe", "direction": "diagonal"}, "up, down, left, right"),
])
def test_invalid_steps_explain_in_portuguese(step, message):
    with pytest.raises(ScriptError, match=message):
        scripts.check_step(step)


def test_script_validation_names_the_step_and_the_limits():
    with pytest.raises(ScriptError, match="passo 2: falta o texto para digitar"):
        scripts.parse({"name": "Teste", "steps": [{"type": "back"}, {"type": "type_text"}]})
    with pytest.raises(ScriptError, match="nome"):
        scripts.parse({"name": " ", "steps": [{"type": "back"}]})
    with pytest.raises(ScriptError, match="pelo menos um passo"):
        scripts.parse({"name": "Vazio", "steps": []})
    with pytest.raises(ScriptError, match="no máximo 100 passos"):
        scripts.parse({"name": "Longo", "steps": [{"type": "back"}] * 101})
    assert len(scripts.parse({"name": "Cheio", "steps": [{"type": "back"}] * 100}).steps) == 100


def test_storage_round_trip_with_unique_ids(scripts_file):
    first = scripts.put(Script("", "Câmera rápida", CAMERA))
    second = scripts.put(Script("", "Câmera rápida", [{"type": "home"}]))
    assert (first.id, second.id) == ("camera-rapida", "camera-rapida-2")
    assert json.loads(scripts_file.read_text(encoding="utf-8")) == {"scripts": [first.to_dict(), second.to_dict()]}
    assert scripts_file.stat().st_mode & 0o777 == 0o600
    assert scripts.load() == [first, second]

    first.name = "Câmera"
    scripts.put(first)
    assert [s.name for s in scripts.load()] == ["Câmera", "Câmera rápida"]
    assert scripts.delete("camera-rapida-2") == second
    assert scripts.delete("sumiu") is None
    assert [s.id for s in scripts.load()] == ["camera-rapida"]


def test_long_names_get_short_ids_that_survive_a_reload():
    name = "Um roteiro com um nome bem comprido para testar"
    first = scripts.put(Script("", name, [{"type": "back"}]))
    second = scripts.put(Script("", name, [{"type": "home"}]))
    assert len(first.id) <= scripts.SLUG_LENGTH and second.id == first.id + "-2"
    assert [s.id for s in scripts.load()] == [first.id, second.id]


def test_load_skips_broken_entries(scripts_file):
    scripts_file.parent.mkdir(parents=True)
    good = {"id": "ok", "name": "Ok", "steps": [{"type": "back"}]}
    scripts_file.write_text(json.dumps({"scripts": [good, {"name": "Sem passos", "steps": []}, good]}),
                            encoding="utf-8")
    assert [s.id for s in scripts.load()] == ["ok", "ok-2"]
    scripts_file.write_text("{", encoding="utf-8")
    assert scripts.load() == []


def test_export_and_import_one_script(tmp_path):
    saved = scripts.put(Script("", "Foto", CAMERA))
    target = tmp_path / "foto.json"
    scripts.export_file("foto", target)
    assert json.loads(target.read_text(encoding="utf-8")) == saved.to_dict()

    copy = scripts.import_file(target)
    assert copy.id == "foto-2" and copy.steps == saved.steps
    with pytest.raises(ScriptError, match="não é um JSON válido"):
        bad = tmp_path / "bad.json"
        bad.write_text("nope", encoding="utf-8")
        scripts.import_file(bad)
    with pytest.raises(ScriptError, match="não existe"):
        scripts.export_file("sumiu", target)


def test_summaries_are_readable():
    texts = [scripts.summary(scripts.check_step(step)) for step in [
        *CAMERA,
        {"type": "tap", "text": "Curtir", "index": 1},
        {"type": "type_text", "text": "olá"},
        {"type": "wait", "seconds": 1.5},
        {"type": "swipe", "direction": "left"},
        {"type": "back"},
        {"type": "home"},
    ]]
    assert texts == [
        "Abrir o app com.android.camera",
        "Esperar “Foto” aparecer (até 10 s)",
        "Tocar na descrição “Tirar foto”",
        "Tocar em “Curtir” (o 2º)",
        "Digitar “olá”",
        "Esperar 1,5 s",
        "Deslizar para a esquerda",
        "Voltar",
        "Ir para a tela inicial",
    ]


def test_runner_drives_every_step_through_the_hands():
    steps = [*CAMERA, {"type": "type_text", "text": "a.b (1)"}, {"type": "wait", "seconds": 3},
             {"type": "swipe", "direction": "up"}, {"type": "back"}, {"type": "home"}]
    hands = FakeHands(missing=1)
    seen = []
    run, clock = runner(hands, on_step=lambda number, total, step: seen.append((number, total, step["type"])))
    outcome = run.run(Script("foto", "Foto", steps))

    assert outcome == Outcome(8, 8) and outcome.ok and outcome.message("Foto") == "“Foto” terminou: 8 passos"
    assert hands.calls == [
        ("open_app", "com.android.camera"),
        ("has", {"any_text": "Foto"}),
        ("has", {"any_text": "Foto"}),
        ("tap", 0, {"desc": "Tirar\\ foto"}),
        ("type_text", "a.b (1)"),
        ("swipe", (500, 1500, 500, 500)),
        ("back",),
        ("home",),
    ]
    assert [number for number, _total, _kind in seen] == list(range(1, 9))
    assert 3 in clock.pauses and clock.pauses.count(script_runner.SETTLE_S) == 5


def test_tap_waits_for_the_target_then_gives_up_with_the_step():
    hands = FakeHands(failing_taps=100)
    run, clock = runner(hands)
    outcome = run.run(Script("foto", "Foto", [{"type": "back"}, {"type": "tap", "text": "Foto"}, {"type": "home"}]))

    assert not outcome.ok and outcome.done == 1
    assert outcome.message("Foto") == ("“Foto” parou no passo 2 (Tocar em “Foto”): não consegui tocar em “Foto” "
                                       "(está na tela?)")
    assert ("home",) not in hands.calls
    assert clock.now >= script_runner.TAP_PATIENCE_S and len([c for c in hands.calls if c[0] == "tap"]) > 1


def test_a_silent_service_fails_at_once_with_its_reason():
    class Silent(FakeHands):
        def tap(self, index=0, **target):
            self.calls.append(("tap", index, target))
            raise NoReply(NOT_ANSWERING)

    hands = Silent()
    run, _clock = runner(hands)
    outcome = run.run(Script("x", "X", [{"type": "tap", "text": "Ok"}]))
    assert outcome.error == NOT_ANSWERING and len(hands.calls) == 1


def test_tap_succeeds_when_the_target_shows_up_late():
    hands = FakeHands(failing_taps=2)
    run, _clock = runner(hands)
    assert run.run(Script("foto", "Foto", [{"type": "tap", "text": "Foto"}])).ok
    assert len(hands.calls) == 3


def test_wait_for_reports_the_timeout():
    hands = FakeHands(missing=1000)
    run, clock = runner(hands)
    outcome = run.run(Script("x", "X", [{"type": "wait_for", "text": "Pronto", "timeout": 3}]))
    assert outcome.error == "“Pronto” não apareceu na tela em 3 s" and clock.now >= 3


def test_phone_errors_and_timeouts_become_the_failure_reason():
    class Silent(FakeHands):
        def back(self):
            raise subprocess.TimeoutExpired(["adb"], 30)

    run, _clock = runner(Silent())
    outcome = run.run(Script("x", "X", [{"type": "back"}]))
    assert outcome.error == "o celular demorou demais para responder" and outcome.step == "Voltar"


def test_cancel_stops_before_the_next_step():
    hands = FakeHands()
    run, _clock = runner(hands)
    hands.on_tap = run.cancel
    outcome = run.run(Script("x", "X", [{"type": "tap", "text": "A"}, {"type": "back"}, {"type": "home"}]))
    assert outcome.cancelled and outcome.done == 1 and not outcome.ok
    assert outcome.message("X") == "“X” parado no passo 2 de 3"
    assert [c[0] for c in hands.calls] == ["tap"]


def test_cancel_interrupts_a_wait():
    hands = FakeHands()
    run = Runner(connect=lambda: hands)
    threading.Timer(0.05, run.cancel).start()
    outcome = run.run(Script("x", "X", [{"type": "wait", "seconds": 30}, {"type": "back"}]))
    assert outcome.cancelled and outcome.done == 0 and hands.calls == []


def test_two_scripts_never_run_at_once():
    hands = FakeHands()
    run, _clock = runner(hands)
    with script_runner.exclusive():
        with pytest.raises(ScriptError, match="já tem um roteiro rodando"):
            run.run(Script("x", "X", [{"type": "back"}]))
    assert hands.calls == []
    assert run.run(Script("x", "X", [{"type": "back"}])).ok


def test_invalid_scripts_do_not_run():
    hands = FakeHands()
    run, _clock = runner(hands)
    with pytest.raises(ScriptError, match="pacote"):
        run.run(Script("x", "X", [{"type": "open_app", "package": "x;reboot"}]))
    assert hands.calls == []


class Adb:
    def __init__(self, devices="", packages="", hello=True):
        self.devices = devices
        self.packages = packages
        self.hello = hello

    def __call__(self, cmd, **_kwargs):
        if cmd[:2] == ["adb", "devices"]:
            return subprocess.CompletedProcess(cmd, 0, "List of devices attached\n" + self.devices, "")
        if "pm" in cmd:
            return subprocess.CompletedProcess(cmd, 0, self.packages, "")
        reply = 'Broadcast completed: result=1, data="eyJvayI6IHRydWV9"' if self.hello else "result=0"
        return subprocess.CompletedProcess(cmd, 0, reply, "")


PHONE = "SERIAL1 device usb:1-1 model:Phone\n"
APP = "package:io.github.emersonlimaa.mylinux\n"


@pytest.mark.parametrize("adb, message", [
    (Adb(), "nenhum celular no cabo USB"),
    (Adb(PHONE), "o app MyLinux não está instalado"),
    (Adb(PHONE, APP, hello=False), "Mãos do MyLinux não responderam"),
])
def test_ready_hands_explains_what_is_missing(adb, message):
    with pytest.raises(PhoneError, match=message):
        script_runner.ready_hands(adb)


def test_ready_hands_without_adb():
    def missing(cmd, **_kwargs):
        raise FileNotFoundError(cmd[0])

    with pytest.raises(ScriptError, match="adb não está instalado"):
        script_runner.ready_hands(missing)


def test_ready_hands_returns_hands_for_the_installed_app():
    hands = script_runner.ready_hands(Adb(PHONE, APP))
    assert hands.serial == "SERIAL1" and hands.package == "io.github.emersonlimaa.mylinux"


def test_swipe_points_follow_the_direction():
    assert script_runner.swipe_points("down", 1000, 2000) == (500, 500, 500, 1500)
    assert script_runner.swipe_points("right", 1000, 2000) == (200, 1000, 800, 1000)


@pytest.mark.parametrize("argv", [
    ["phone", "scripts"], ["phone", "scripts", "show", "x"], ["phone", "scripts", "run", "x"],
    ["phone", "scripts", "delete", "x"], ["phone", "scripts", "import", "a.json"],
    ["phone", "scripts", "export", "x", "a.json"],
])
def test_cli_scripts_commands_parse(argv):
    args = cli._parser().parse_args(argv)
    assert args.command == "phone" and args.action == "scripts"


def test_cli_import_list_show_export_and_delete(tmp_path, capsys):
    source = tmp_path / "in.json"
    source.write_text(json.dumps({"name": "Foto", "steps": CAMERA}), encoding="utf-8")
    assert cli.main(["phone", "scripts", "list"]) == 0
    assert "Nenhum roteiro ainda" in capsys.readouterr().out

    assert cli.main(["phone", "scripts", "import", str(source)]) == 0
    assert "importado: Foto (id foto, 3 passos)" in capsys.readouterr().out
    assert cli.main(["phone", "scripts"]) == 0
    assert "Foto — 3 passos" in capsys.readouterr().out
    assert cli.main(["phone", "scripts", "show", "foto"]) == 0
    assert "  3. Tocar na descrição “Tirar foto”" in capsys.readouterr().out

    target = tmp_path / "out.json"
    assert cli.main(["phone", "scripts", "export", "foto", str(target)]) == 0
    assert json.loads(target.read_text(encoding="utf-8"))["steps"] == CAMERA
    assert cli.main(["phone", "scripts", "delete", "foto"]) == 0
    assert cli.main(["phone", "scripts", "show", "foto"]) == 1
    assert "não existe" in capsys.readouterr().err


def test_cli_import_refuses_an_invalid_file(tmp_path, capsys):
    source = tmp_path / "in.json"
    source.write_text(json.dumps({"name": "X", "steps": [{"type": "swipe"}]}), encoding="utf-8")
    assert cli.main(["phone", "scripts", "import", str(source)]) == 1
    assert "passo 1: a direção do deslize" in capsys.readouterr().err


def test_cli_run_prints_progress_and_the_result(monkeypatch, capsys):
    hands = FakeHands()
    monkeypatch.setattr(script_runner, "ready_hands", lambda: hands)
    scripts.put(Script("", "Voltar", [{"type": "back"}]))
    assert cli.main(["phone", "scripts", "run", "voltar"]) == 0
    out = capsys.readouterr().out
    assert "1/1 Voltar" in out and "“Voltar” terminou: 1 passo" in out and hands.calls == [("back",)]


def test_cli_run_without_a_phone(monkeypatch, capsys):
    def no_phone():
        raise PhoneError("nenhum celular no cabo USB (com a depuração USB ligada)")

    monkeypatch.setattr(script_runner, "ready_hands", no_phone)
    scripts.put(Script("", "Voltar", [{"type": "back"}]))
    assert cli.main(["phone", "scripts", "run", "voltar"]) == 1
    assert "nenhum celular no cabo USB" in capsys.readouterr().err


def test_cli_run_reports_the_failed_step(monkeypatch, capsys):
    monkeypatch.setattr(script_runner, "ready_hands", lambda: FakeHands(failing_taps=1000))
    monkeypatch.setattr(script_runner, "TAP_PATIENCE_S", 0)
    scripts.put(Script("", "Tocar", [{"type": "tap", "text": "Ok"}]))
    assert cli.main(["phone", "scripts", "run", "tocar"]) == 1
    assert "parou no passo 1 (Tocar em “Ok”)" in capsys.readouterr().err
