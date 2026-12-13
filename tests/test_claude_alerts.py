import io
import json
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from mylinux.claude import alerts, hook, indicator, settings
from mylinux.claude.reader import Reader
from mylinux.smarthome.providers.base import Device, State

S1 = "11111111-1111-4111-8111-111111111111"
S2 = "22222222-2222-4222-8222-222222222222"
S3 = "33333333-3333-4333-8333-333333333333"


def _transcript(tmp_path, *blocks):
    path = tmp_path / "t.jsonl"
    lines = [json.dumps({"type": "user", "message": {"role": "user", "content": "do it"}})]
    for block in blocks:
        lines.append(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": block}},
                                separators=(",", ":")))
    path.write_text("\n".join(lines) + "\n")
    return str(path)


@pytest.fixture()
def alert_hook(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_ENTRYPOINT", raising=False)
    inbox = tmp_path / "share" / "claude-inbox"
    inbox.mkdir(parents=True)
    folder = tmp_path / "share" / "claude-alerts"

    def fire(event, **fields):
        session = fields.pop("session", S1)
        return hook.alert({"hook_event_name": event, "session_id": session, "cwd": "/x", **fields}, str(inbox))

    def record(session=S1):
        path = folder / f"{session}.json"
        return json.loads(path.read_text()) if path.exists() else None

    return SimpleNamespace(fire=fire, record=record, inbox=inbox, folder=folder)


def test_permission_is_written_and_the_next_step_clears_it(alert_hook):
    tool_input = {"command": "rm -rf x", "description": "Apaga a pasta"}
    assert alert_hook.fire("PermissionRequest", tool_name="Bash", tool_input=tool_input) == hook.PERMISSION
    saved = alert_hook.record()
    assert saved["reason"] == "permission" and saved["text"] == "Quer usar Bash: Apaga a pasta"
    assert "rm -rf" not in json.dumps(saved)
    assert set(saved) == {"session", "cwd", "time", "event", "agent", "reason", "text"}
    assert oct((alert_hook.folder / f"{S1}.json").stat().st_mode & 0o777) == "0o600"
    alert_hook.fire("Notification", notification_type="permission_prompt", message="Claude needs your permission")
    assert alert_hook.record()["text"] == "Quer usar Bash: Apaga a pasta"
    assert alert_hook.fire("PostToolUse", agent_id="ag1") is None and alert_hook.record() is not None
    assert alert_hook.fire("PostToolUse") == hook.CLEARED and alert_hook.record() is None
    alert_hook.fire("PermissionRequest", tool_name="Edit")
    assert alert_hook.fire("PermissionDenied") == hook.CLEARED and alert_hook.record() is None


def test_question_at_the_end_of_the_turn(alert_hook, tmp_path):
    asked = _transcript(tmp_path, [{"type": "text", "text": "Fiz a parte 1.\n\n**Quer que eu suba agora?**"}])
    assert alert_hook.fire("Stop", transcript_path=asked) == hook.QUESTION
    assert alert_hook.record()["text"] == "Quer que eu suba agora?"
    assert alert_hook.fire("UserPromptSubmit") == hook.CLEARED and alert_hook.record() is None
    alert_hook.fire("Stop", transcript_path=asked)
    done = _transcript(tmp_path, [{"type": "text", "text": "Pronto, subi."}])
    assert alert_hook.fire("Stop", transcript_path=done) == hook.CLEARED and alert_hook.record() is None
    tool_last = _transcript(tmp_path, [{"type": "text", "text": "Posso?"}],
                            [{"type": "tool_use", "id": "1", "name": "Bash", "input": {}}])
    assert alert_hook.fire("Stop", transcript_path=tool_last) == hook.CLEARED


def test_headless_runs_and_blocked_stop_do_not_alert(alert_hook, tmp_path, monkeypatch):
    asked = _transcript(tmp_path, [{"type": "text", "text": "Sigo?"}])
    stop = {"hook_event_name": "Stop", "session_id": S1, "transcript_path": asked}
    assert hook.alert(stop, str(alert_hook.inbox), continues=True) == hook.CLEARED
    assert alert_hook.record() is None
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")
    assert alert_hook.fire("PermissionRequest", tool_name="Bash") is None and alert_hook.record() is None
    assert hook.alert({"hook_event_name": "Stop", "session_id": "../x"}, str(alert_hook.inbox)) is None


def test_question_strips_markdown():
    assert hook.question("Feito.\n\n- **Subo o PR?**") == "Subo o PR?"
    assert hook.question("Quer?\n\nFeito, subi.") == ""
    assert hook.question("Uma dúvida (posso apagar?)") == "Uma dúvida (posso apagar?)"
    assert hook.question("") == ""
    assert hook.question("Qual prefere?\n\n1. A capa azul\n2. A capa clara") == "Qual prefere?"


def test_main_delivers_and_alerts(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_ENTRYPOINT", raising=False)
    inbox = tmp_path / "claude-inbox"
    (inbox / S1).mkdir(parents=True)
    (inbox / S1 / "1-a.json").write_text(json.dumps({"text": "faça o teste"}))
    out = io.StringIO()
    permission = {"hook_event_name": "PermissionRequest", "session_id": S1, "tool_name": "Bash"}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(permission)))
    monkeypatch.setattr(sys, "stdout", out)
    assert hook.main([str(inbox)]) == 0 and out.getvalue() == ""
    assert (tmp_path / "claude-alerts" / f"{S1}.json").exists()
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"hook_event_name": "PostToolUse", "session_id": S1})))
    assert hook.main([str(inbox)]) == 0 and "teste" in out.getvalue()
    assert not (tmp_path / "claude-alerts" / f"{S1}.json").exists()


def test_install_turns_on_every_alert_event(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"hooks": {e: [settings.entry("python3 /x/claude-hook.py /c")] for e in hook.DELIVERY_EVENTS}}))
    assert not settings.installed(path)
    settings.install(path, tmp_path / "claude-hook.py", tmp_path / "inbox")
    assert settings.installed(path)
    data = json.loads(path.read_text())
    assert all(sum(1 for x in data["hooks"][e] if not settings.is_watcher(x)) == 1 for e in settings.HOOK_EVENTS)
    assert [settings.is_watcher(x) for x in data["hooks"]["Stop"]] == [False, True]
    assert set(settings.without(data).get("hooks") or {}) == set()


def test_installed_anywhere_looks_at_every_config_dir(tmp_path):
    main, work = tmp_path / ".claude", tmp_path / "work-claude"
    main.mkdir()
    work.mkdir()
    (main / "settings.json").write_text("{}")
    assert not settings.installed_anywhere([main, work])
    settings.install(work / "settings.json", tmp_path / "claude-hook.py", tmp_path / "inbox")
    assert settings.installed_anywhere([main, work])


def _proc(proc, pid, start="555"):
    folder = proc / str(pid)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "stat").write_text(f"{pid} (claude) " + " ".join(["S"] + ["0"] * 18 + [start] + ["0"] * 10) + "\n")


@pytest.fixture()
def center(tmp_path):
    home = tmp_path / "home"
    proc = tmp_path / "proc"
    sessions = home / ".claude" / "sessions"
    sessions.mkdir(parents=True)
    projects = home / "code"
    root = tmp_path / "claude-alerts"
    root.mkdir()
    clock = [10_000.0]

    def window(pid, session, cwd, status="idle", at=9_000.0, name="session"):
        (sessions / f"{pid}.json").write_text(json.dumps({
            "pid": pid, "sessionId": session, "cwd": str(cwd), "procStart": "555", "status": status,
            "statusUpdatedAt": int(at * 1000), "updatedAt": int(at * 1000), "name": name}))
        _proc(proc, pid)

    def alert(session, reason="permission", when=9_990.0, text="Quer usar Bash"):
        (root / f"{session}.json").write_text(json.dumps({"session": session, "reason": reason, "time": when,
                                                          "text": text, "cwd": "/x"}))

    reader = Reader(configs=[home / ".claude"], proc=proc, home=home)
    hidden_words = ["surpresa"]

    def is_secret(project, *texts):
        return any(word in text for word in hidden_words for text in (project, *texts))

    found = alerts.Alerts(root=root, reader=reader, clock=lambda: clock[0], is_secret=is_secret)
    return SimpleNamespace(window=window, alert=alert, alerts=found, root=root, clock=clock, projects=projects,
                           home=home)


def test_only_open_windows_count_and_after_the_delay(center):
    center.window(101, S1, center.projects / "mylinux", name="Bar")
    center.window(102, S3, center.home / "Writer")
    center.alert(S1, when=9_997.0)
    center.alert(S2)
    center.alert(S3, reason="question", text="Qual capa?")
    found = center.alerts.read()
    assert [(a["session"], a["folder"], a["open"]) for a in found] == [(S3, "~/Writer", True)]
    center.clock[0] = 10_003.0
    found = center.alerts.read()
    assert [a["session"] for a in found] == [S3, S1] and found[1]["folder"] == "~/code/mylinux"
    assert found[1]["title"] == "O Claude pede permissão" and found[1]["name"] == "Bar"
    assert set(found[1]) == {"session", "reason", "title", "text", "folder", "name", "since", "time", "open"}
    assert (center.root / f"{S2}.json").exists()
    center.clock[0] = 9_990.0 + alerts.GONE_S + 1
    center.alerts.read()
    assert not (center.root / f"{S2}.json").exists()
    center.clock[0] = 9_997.0 + alerts.STALE_S + 1
    assert center.alerts.read() == [] and not list(center.root.glob("*.json"))


def test_the_window_state_double_checks_the_hook(center):
    center.window(101, S1, center.projects, status="busy", at=10_000.0)
    center.alert(S1, reason="question")
    center.window(102, S3, center.projects, status="idle", at=10_000.0)
    center.alert(S3, reason="permission")
    assert center.alerts.read() == [] and not list(center.root.glob("*.json"))
    center.window(102, S3, center.projects, status="busy", at=10_000.0)
    center.alert(S3, reason="permission")
    assert [a["session"] for a in center.alerts.read()] == [S3]


def test_hidden_words_turn_into_an_alert_without_details(center):
    center.window(101, S1, center.projects / "surpresa-x", name="tela nova")
    center.alert(S1, text="Quer usar Edit")
    center.window(102, S3, center.projects, name="ajuste")
    center.alert(S3, reason="question", text="Posso mudar a surpresa?")
    center.window(103, S2, center.projects, name="outra")
    center.alert(S2, text="Quer usar Bash")
    found = {a["session"]: a for a in center.alerts.read()}
    assert all(found[s]["title"] == alerts.HIDDEN_TITLE and found[s]["text"] == found[s]["folder"] == found[s]["name"] == ""
               and not found[s]["open"] for s in (S1, S3))
    assert found[S2]["title"] == "O Claude pede permissão" and found[S2]["open"]


def test_version_and_wait(center):
    calls = []
    center.alerts.subscribe(calls.append)
    first = center.alerts.current()["version"]
    center.alerts.refresh()
    assert center.alerts.current()["version"] == first and calls == []
    center.window(101, S1, center.projects)
    center.alert(S1)
    center.alerts.refresh()
    snapshot = center.alerts.current()
    assert snapshot["version"] == first + 1 and len(snapshot["alerts"]) == 1 and len(calls) == 1
    assert center.alerts.wait(first, 5)["version"] == first + 1
    started = time.monotonic()
    assert center.alerts.wait(snapshot["version"], 0.2)["version"] == snapshot["version"]
    assert time.monotonic() - started >= 0.19
    got = {}
    waiter = threading.Thread(target=lambda: got.update(center.alerts.wait(snapshot["version"], 5)))
    waiter.start()
    time.sleep(0.1)
    (center.root / f"{S1}.json").unlink()
    center.alerts.refresh()
    waiter.join(2)
    assert got["version"] == first + 2 and got["alerts"] == []


def test_phone_route(center, monkeypatch):
    from mylinux.remote.api import Api

    monkeypatch.setattr(alerts, "_shared", center.alerts)
    center.window(101, S1, center.projects)
    center.alert(S1)
    center.alerts.refresh()
    data = Api.claude_alerts(SimpleNamespace(), "", "")
    assert data["alerts"][0]["session"] == S1 and "time" not in data["alerts"][0]
    assert "time" in center.alerts.current()["alerts"][0]
    started = time.monotonic()
    Api.claude_alerts(SimpleNamespace(), str(data["version"]), "1")
    assert 0.9 <= time.monotonic() - started < 3


class FakeSmartHome:
    def __init__(self, states):
        self.devices = {
            "l1": Device("l1", "Sala", "LIGHT", "fake", brightness=True, color=True, white=True),
            "l2": Device("l2", "Quarto", "LIGHT", "fake", brightness=True, color=True, white=True),
        }
        self.states_by_id = {k: State(**v) for k, v in states.items()}
        self.calls = []
        self.fail = None

    def find(self, ident):
        return self.devices[ident]

    def states(self, devices, fresh=False):
        return self.states_by_id

    def control(self, ident, action, value=None):
        if self.fail:
            raise RuntimeError(self.fail)
        self.calls.append((ident, action, value))


def _light(tmp_path, home, on=True, devices=("l1", "l2")):
    config = tmp_path / "claude-alerts.json"
    indicator.save_settings(on, list(devices), config)
    clock = [1000.0]
    light = indicator.Light(smarthome=home, config=config, saved=tmp_path / "before.json", clock=lambda: clock[0])
    return light, clock


def test_light_turns_amber_and_back(tmp_path):
    home = FakeSmartHome({"l1": {"on": True, "brightness": 40, "white": 2700},
                          "l2": {"on": False, "brightness": 80, "color": "#1e88e5"}})
    light, _ = _light(tmp_path, home)
    light.want(True, wait=True)
    amber = indicator.AMBER
    assert home.calls == [("l1", "color", amber), ("l2", "turn_on", None), ("l2", "color", amber)] and light.is_lit()
    home.calls.clear()
    light.want(True, wait=True)
    assert home.calls == []
    light.want(False, wait=True)
    assert home.calls == [("l1", "white", 2700), ("l1", "brightness", 40),
                          ("l2", "color", "#1e88e5"), ("l2", "brightness", 80), ("l2", "turn_off", None)]
    assert not light.is_lit()


def test_light_switched_off_only_restores_and_failure_waits(tmp_path):
    home = FakeSmartHome({"l1": {"on": True, "brightness": 50, "white": 4000}, "l2": {"on": True}})
    light, clock = _light(tmp_path, home, on=False)
    config = tmp_path / "claude-alerts.json"
    light.want(True, wait=True)
    assert home.calls == [] and not light.is_lit()
    indicator.save_settings(True, ["l1"], config)
    light.want(True, wait=True)
    assert light.is_lit()
    indicator.save_settings(False, ["l1"], config)
    home.calls.clear()
    light.want(True, wait=True)
    assert ("l1", "white", 4000) in home.calls and not light.is_lit()
    indicator.save_settings(True, ["l1"], config)
    home.fail = "A casa recusou o pedido."
    light.want(True, wait=True)
    assert light.error == "A casa recusou o pedido." and light.is_lit()
    assert indicator.last_error(tmp_path / "error.json") == "A casa recusou o pedido."
    home.fail = None
    home.calls.clear()
    light.want(False, wait=True)
    assert home.calls == []
    clock[0] += indicator.RETRY_S + 1
    light.want(False, wait=True)
    assert home.calls and not light.is_lit() and light.error is None
    assert light.state() == {"on": True, "requested": True, "devices": ["l1"], "lit": False, "error": None}


def test_test_does_not_touch_a_lit_alert(tmp_path, monkeypatch):
    home = FakeSmartHome({"l1": {"on": True, "brightness": 50, "color": "#e53935"}, "l2": {"on": True}})
    light, _ = _light(tmp_path, home, devices=("l1",))
    monkeypatch.setattr(indicator.time, "sleep", lambda s: None)
    light.test()
    assert home.calls[0] == ("l1", "color", indicator.AMBER)
    assert home.calls[-2:] == [("l1", "color", "#e53935"), ("l1", "brightness", 50)]
    light.want(True, wait=True)
    with pytest.raises(RuntimeError):
        light.test()


def test_light_settings_need_a_device(tmp_path):
    config = tmp_path / "claude-alerts.json"
    assert indicator.save_settings(True, [], config) == {"on": False, "requested": True, "devices": []}
    assert json.loads(config.read_text()) == {"light": {"on": True, "devices": []}}
