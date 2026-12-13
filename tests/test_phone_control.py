import base64
import json
import subprocess

import pytest

from mylinux.phone import control


def _reply(data: dict) -> str:
    encoded = base64.b64encode(json.dumps(data).encode()).decode()
    return f'Broadcasting: Intent\nBroadcast completed: result=1, data="{encoded}"\n'


class Phone:
    def __init__(self, replies):
        self.replies = list(replies)
        self.sent = []
        self.commands = []

    def run(self, cmd, **_kwargs):
        self.commands.append(cmd)
        if "--es b64 " in cmd[-1]:
            self.sent.append(json.loads(base64.b64decode(cmd[-1].split("--es b64 ")[1])))
            return subprocess.CompletedProcess(cmd, 0, _reply(self.replies.pop(0)), "")
        return subprocess.CompletedProcess(cmd, 0, "", "")


def hands(*replies) -> tuple[control.Hands, Phone]:
    phone = Phone(replies)
    return control.Hands("SERIAL", phone.run, sleep=lambda s: None), phone


def test_request_goes_in_base64_and_the_reply_comes_from_the_broadcast():
    h, phone = hands({"ok": True, "version": 1})
    assert h.call({"a": "hello"}) == {"ok": True, "version": 1}
    assert phone.commands[0][:3] == ["adb", "-s", "SERIAL"]
    assert f"-a io.github.emersonlimaa.mylinux.HANDS -p io.github.emersonlimaa.mylinux " in phone.commands[0][-1]
    assert phone.sent == [{"a": "hello"}]


def test_without_the_service_the_call_fails_with_a_hint():
    run = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "Broadcast completed: result=0\n", "")  # noqa: E731
    with pytest.raises(control.HandsError, match="acessibilidade"):
        control.Hands("SERIAL", run).call({"a": "hello"})


def test_screen_reads_nodes_with_readable_names():
    node = {"t": "Perfil", "d": "", "h": "", "id": "tab", "c": "TextView", "pkg": "app", "b": [0, 10, 100, 30],
            "k": True, "e": False, "s": False, "sel": False, "chk": False, "f": False, "on": True, "extra": 1}
    h, phone = hands({"ok": True, "packageName": "app", "nodes": [node]})
    package, nodes = h.screen()
    assert package == "app" and phone.sent == [{"a": "screen"}]
    assert nodes[0].text == "Perfil" and nodes[0].clickable and nodes[0].center == (50, 20)
    assert "t='Perfil'" in str(nodes[0])


def test_find_matches_text_description_and_flags():
    nodes = [control.Node(text="Publicar"), control.Node(description="Perfil"),
             control.Node(hint="Escreva", editable=True)]
    h, _ = hands()
    assert h.find(nodes, text="^pub") == [nodes[0]]
    assert h.find(nodes, any_text="perfil") == [nodes[1]]
    assert h.find(nodes, editable=True) == [nodes[2]]
    assert h.find(nodes, hint="escreva", editable=True) == [nodes[2]]
    assert h.find(nodes, resource_id="x") == []


def test_tap_and_type_send_the_target_in_wire_names():
    h, phone = hands({"ok": True}, {"ok": True}, {"ok": False, "error": "não achei"})
    h.tap(any_text="Perfil", index=1, long=True)
    h.type_text("olá", hint="Escreva", resource_id="caption")
    assert phone.sent[0] == {"a": "tap", "n": 1, "long": True, "gesture": False, "anyText": "Perfil"}
    assert phone.sent[1] == {"a": "type_text", "value": "olá", "hint": "Escreva", "id": "caption"}
    with pytest.raises(control.HandsError, match="não achei"):
        h.tap(text="Sumiu")


def test_tap_at_retries_once_and_back_and_swipe_use_their_actions():
    h, phone = hands({"ok": False}, {"ok": True}, {"ok": True}, {"ok": True})
    h.tap_at(10, 20)
    h.back()
    h.swipe(1, 2, 3, 4)
    assert [s["a"] for s in phone.sent] == ["tap", "tap", "global", "swipe"]
    assert phone.sent[2] == {"a": "global", "which": "back"}


def test_turn_on_adds_the_service_without_removing_others():
    class Settings(Phone):
        def run(self, cmd, **kwargs):
            if cmd[-1] == "settings get secure enabled_accessibility_services":
                self.commands.append(cmd)
                return subprocess.CompletedProcess(cmd, 0, "other/.Service\n", "")
            return super().run(cmd, **kwargs)

    phone = Settings([{"ok": True}])
    control.Hands("SERIAL", phone.run, sleep=lambda s: None).turn_on()
    written = [c[-1] for c in phone.commands if "settings put secure enabled_accessibility_services" in c[-1]]
    service = "io.github.emersonlimaa.mylinux/io.github.emersonlimaa.mylinux.automation.HandsService"
    assert written == [f"settings put secure enabled_accessibility_services other/.Service:{service}"]


def test_the_debug_build_gets_its_own_service_and_broadcast_target():
    phone = Phone([{"ok": True}])
    debug = "io.github.emersonlimaa.mylinux.debug"
    h = control.Hands("SERIAL", phone.run, sleep=lambda s: None, package=debug)
    h.call({"a": "hello"})
    assert f"-a io.github.emersonlimaa.mylinux.HANDS -p {debug} " in phone.commands[0][-1]
    assert h.service == f"{debug}/io.github.emersonlimaa.mylinux.automation.HandsService"


def test_wait_for_gives_up_with_the_target(monkeypatch):
    h, _ = hands()
    monkeypatch.setattr(h, "screen", lambda: ("app", []))
    with pytest.raises(control.HandsError, match="any_text='Publicar'"):
        h.wait_for(seconds=0, any_text="Publicar")


def test_command_line_rejects_unknown_commands(capsys):
    assert control.main(["dance"]) == 2
    assert "turn-on" in capsys.readouterr().err


def test_home_and_refused_buttons_and_swipes():
    h, phone = hands({"ok": True}, {"ok": False}, {"ok": False})
    h.home()
    assert phone.sent[0] == {"a": "global", "which": "home"}
    with pytest.raises(control.HandsError, match="botão Voltar"):
        h.back()
    with pytest.raises(control.HandsError, match="deslize"):
        h.swipe(1, 2, 3, 4)


def test_screen_size_comes_from_the_widest_nodes():
    nodes = [{"b": [0, 0, 1080, 120]}, {"b": [0, 120, 1080, 2400]}, {"b": [40, 300, 500, 400]}]
    h, _ = hands({"ok": True, "packageName": "app", "nodes": nodes}, {"ok": True, "nodes": []})
    assert h.screen_size() == (1080, 2400)
    with pytest.raises(control.HandsError, match="desbloqueada"):
        h.screen_size()


class Launcher(Phone):
    def __init__(self, resolved: str, started: str = "Starting: Intent"):
        super().__init__([])
        self.resolved = resolved
        self.started = started

    def run(self, cmd, **_kwargs):
        self.commands.append(cmd)
        output = self.resolved if "resolve-activity" in cmd[-1] else self.started
        return subprocess.CompletedProcess(cmd, 0, output, "")


def test_open_app_starts_the_launcher_activity():
    phone = Launcher("priority=0\ncom.android.camera/.Camera\n")
    control.Hands("SERIAL", phone.run).open_app("com.android.camera")
    assert phone.commands[-1][-1].startswith("am start -n com.android.camera/.Camera ")


def test_open_app_refuses_missing_apps_and_odd_names_without_touching_the_screen():
    phone = Launcher("No activity found\n")
    h = control.Hands("SERIAL", phone.run)
    with pytest.raises(control.HandsError, match="não está instalado"):
        h.open_app("com.example.missing")
    with pytest.raises(control.HandsError, match="pacote inválido"):
        h.open_app("x; reboot")
    assert all("monkey" not in c[-1] and "am start" not in c[-1] for c in phone.commands)
    with pytest.raises(control.HandsError, match="não abriu"):
        control.Hands("SERIAL", Launcher("a.b/.Main", "Error: Activity class does not exist.").run).open_app("a.b")
