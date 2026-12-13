import json
import subprocess
import time
from pathlib import Path

import pytest

from mylinux.ask import agent
from mylinux.ask.agent import Action, AgentError, App, Context
from mylinux.ask.launcher import Requests, launch, short_url
from mylinux.ask.store import FAILED, NOTHING, OPENED, PC, PHONE, THINKING, RequestError, Store
from mylinux.remote.api import Api, ApiError

from test_remote import call, pair, running  # noqa: F401


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


CTX = Context(
    apps=[App("steam.desktop", "Steam"), App("org.gnome.Settings.desktop", "Configurações"),
          App("google-chrome.desktop", "Google Chrome"), App("spotify_spotify.desktop", "Spotify")],
    browsers=[App("google-chrome.desktop", "Google Chrome"), App("firefox_firefox.desktop", "Firefox")],
    default_browser="google-chrome.desktop",
    profiles={"google-chrome.desktop": [("Default", "Pessoal"), ("Profile 3", "Trabalho")]},
)


class FakeSystem:
    def __init__(self, windows=None, fail=()):
        self.calls = []
        self._windows = windows if windows is not None else []
        self._fail = set(fail)

    def windows(self):
        return self._windows

    def browser(self, desktop_id):
        chosen = desktop_id or "google-chrome.desktop"
        return chosen, ["/usr/bin/" + chosen.split(".")[0].split("_")[0]]

    def has_app(self, desktop_id):
        return desktop_id in CTX.app_ids()

    def arrange(self, spec):
        self.calls.append(("arrange", spec))
        return True

    def spawn(self, argv, app_id="x"):
        self.calls.append(("spawn", argv, app_id))
        return "spawn" not in self._fail

    def launch_app(self, desktop_id, uris=None):
        self.calls.append(("launch", desktop_id))
        return "launch" not in self._fail

    def flush(self):
        pass


@pytest.fixture()
def store(tmp_path):
    return Store(folder=tmp_path / "ask", clock=Clock())


def wait_until_done(read_state) -> None:
    for _ in range(50):
        if read_state() != THINKING:
            return
        time.sleep(0.02)


@pytest.mark.parametrize("text, expected", [
    ("youtube.com/@NASA", Action("site", url="https://youtube.com/@NASA")),
    ("abra youtube.com/@NASA", Action("site", url="https://youtube.com/@NASA")),
    ("Abre o site https://www.youtube.com/watch?v=Ab12", Action("site", url="https://www.youtube.com/watch?v=Ab12")),
    ("abra o Steam", Action("app", app="steam.desktop")),
    ("steam", Action("app", app="steam.desktop")),
    ("abrir configuracoes por favor", Action("app", app="org.gnome.Settings.desktop")),
    ("Google Chrome", Action("app", app="google-chrome.desktop")),
])
def test_address_or_exact_app_name_opens_without_the_agent(text, expected):
    assert agent.direct(text, CTX) == [expected]


@pytest.mark.parametrize("text", [
    "exatamente agora eu quero assistir no youtube, a live da NASA",
    "abra o youtube no chrome",
    "nasa",
    "abra a steam e o spotify",
    "",
])
def test_anything_else_goes_to_the_agent(text):
    assert agent.direct(text, CTX) is None


def fake_claude(tmp_path) -> Path:
    binary = tmp_path / ".local/bin/claude"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n")
    binary.chmod(0o755)
    return tmp_path


def test_the_agent_only_gets_web_tools_and_answers_in_json(tmp_path, monkeypatch):
    home = fake_claude(tmp_path)
    monkeypatch.setenv("CLAUDECODE", "1")
    seen = {}

    def runner(argv, **kwargs):
        seen["argv"], seen["kwargs"] = argv, kwargs
        out = {"type": "result", "is_error": False, "result": "",
               "structured_output": {"actions": [{"type": "site", "url": "https://youtube.com/@NASA",
                                                  "browser": "google-chrome.desktop"}],
                                     "reply": "Abrindo a live da NASA no YouTube no Chrome"}}
        return subprocess.CompletedProcess(argv, 0, json.dumps(out), "")

    raw, answer = agent.query("quero ver a live do canal na kick", CTX, runner=runner, home=home, folder=tmp_path / "ag")
    assert raw == [{"type": "site", "url": "https://youtube.com/@NASA", "browser": "google-chrome.desktop"}]
    assert answer == "Abrindo a live da NASA no YouTube no Chrome"
    argv = seen["argv"]
    assert argv[argv.index("--tools") + 1] == "WebSearch,WebFetch"
    assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
    assert "--no-session-persistence" in argv and "--strict-mcp-config" in argv
    assert json.loads(argv[argv.index("--json-schema") + 1])["required"] == ["actions", "reply"]
    assert "steam.desktop: Steam" in argv[-1] and "Profile 3 = Trabalho" in argv[-1]
    assert argv[-1].endswith("Pedido: quero ver a live do canal na kick")
    assert "CLAUDECODE" not in seen["kwargs"]["env"] and seen["kwargs"]["cwd"] == str(tmp_path / "ag")


def test_agent_errors_become_messages(tmp_path):
    home = fake_claude(tmp_path)

    def broken(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 1, "", "Not logged in")

    with pytest.raises(AgentError, match="Not logged in"):
        agent.query("x", CTX, runner=broken, home=home, folder=tmp_path / "ag")

    def slow(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 1)

    with pytest.raises(AgentError, match="demorou"):
        agent.query("x", CTX, runner=slow, home=home, folder=tmp_path / "ag")
    with pytest.raises(AgentError, match="Claude Code"):
        agent.query("x", CTX, home=tmp_path / "empty")
    assert agent.parse_output(json.dumps({"result": '{"actions": [], "reply": "Qual canal?"}'})) == ([], "Qual canal?")
    with pytest.raises(AgentError):
        agent.parse_output(json.dumps({"is_error": True, "result": "limite de uso"}))


def test_only_safe_actions_pass():
    raw = [
        {"type": "site", "url": "https://youtube.com/@NASA", "browser": "google-chrome.desktop", "profile": "Profile 3"},
        {"type": "app", "app": "Spotify"},
        {"type": "app", "app": "rm -rf"},
        {"type": "app", "app": "steam.desktop"},
    ]
    actions, problems = agent.validate(raw, CTX)
    assert actions == [
        Action("site", url="https://youtube.com/@NASA", browser="google-chrome.desktop", profile="Profile 3"),
        Action("app", app="spotify_spotify.desktop"),
    ]
    assert problems == ["app não instalado: rm -rf"]
    bad = [{"type": "site", "url": u} for u in ("file:///etc/passwd", "javascript:alert(1)", "https://a b.com")]
    actions, problems = agent.validate(bad, CTX)
    assert actions == [] and len(problems) == 3
    actions, _ = agent.validate([{"type": "site", "url": "https://x.com", "browser": "sh", "profile": "../.."}], CTX)
    assert actions == [Action("site", url="https://x.com")]


def test_site_opens_in_a_new_window_brought_to_the_front():
    system = FakeSystem()
    opened, problems = launch([Action("site", url="https://youtube.com/@NASA", profile="Profile 3")], system, CTX)
    assert opened == ["Google Chrome: youtube.com/@NASA"] and problems == []
    arrange, spawn = system.calls
    assert arrange[0] == "arrange" and arrange[1]["windows"] == [
        {"app": "google-chrome.desktop", "new": True, "rect": [0, 0, 1, 1], "focus": True}]
    assert spawn[1] == ["/usr/bin/google-chrome", "--profile-directory=Profile 3", "--new-window",
                        "https://youtube.com/@NASA"]


def test_running_app_is_only_launched():
    system = FakeSystem(windows=[{"app": "steam.desktop"}])
    opened, _ = launch([Action("app", app="steam.desktop"), Action("app", app="spotify_spotify.desktop")], system, CTX)
    assert opened == ["Steam", "Spotify"]
    assert system.calls[0] == ("arrange", {"wait": 30, "hold": 3, "windows": [
        {"app": "spotify_spotify.desktop", "rect": [0, 0, 1, 1], "focus": True}]})
    assert [c[1] for c in system.calls[1:]] == ["steam.desktop", "spotify_spotify.desktop"]


def test_short_url():
    assert short_url("https://www.youtube.com/@NASA/") == "youtube.com/@NASA"
    assert short_url("https://youtube.com/watch?v=1") == "youtube.com/watch?v=1"
    assert len(short_url("https://example.com/" + "x" * 100)) == 60


def make(store, answer=None, system=None):
    asked = []

    def ask(text, ctx):
        asked.append(text)
        if isinstance(answer, Exception):
            raise answer
        return answer

    return Requests(store=store, system=system or FakeSystem(), context=lambda: CTX, ask=ask), asked


def test_direct_request_skips_the_agent(store):
    requests, asked = make(store)
    item = requests.ask("youtube.com/@NASA", PHONE, background=False)
    assert asked == [] and item.state == OPENED and item.agent is False
    assert item.opened == ["Google Chrome: youtube.com/@NASA"] and item.reply == "Abrindo Google Chrome: youtube.com/@NASA"
    assert item.source == PHONE and item.finished


def test_alexa_opens_a_known_app_without_deciding(store):
    requests, asked = make(store)
    item = requests.run_actions("Alexa: Steam", [Action("app", app="steam.desktop")])
    assert asked == [] and item.state == OPENED and item.voice is True and item.source == PC
    assert item.opened == ["Steam"]
    failed = make(store, system=FakeSystem(fail={"launch"}))[0].run_actions("Alexa: Steam",
                                                                           [Action("app", app="steam.desktop")])
    assert failed.state == FAILED and "Não abriu" in failed.reply


def test_agent_request(store):
    answer = ([{"type": "site", "url": "https://youtube.com/@NASA"}], "Abrindo a live da NASA no YouTube")
    requests, asked = make(store, answer)
    item = requests.ask("exatamente agora eu quero assistir no youtube, a live da NASA", PHONE, background=False)
    assert asked and item.state == OPENED and item.agent is True
    assert item.reply == "Abrindo a live da NASA no YouTube" and item.ai == "claude"


def test_agent_question_or_error(store):
    requests, _ = make(store, ([], "Qual canal da Kick?"))
    item = requests.ask("abra a live dele", PC, background=False)
    assert item.state == NOTHING and item.reply == "Qual canal da Kick?"
    requests, _ = make(store, AgentError("O Claude deu erro: limite"))
    item = requests.ask("abra a live dele", PC, background=False)
    assert item.state == FAILED and "limite" in item.reply
    requests, _ = make(store, ([{"type": "site", "url": "https://x.com"}], ""), FakeSystem(fail={"spawn"}))
    item = requests.ask("abra o x", PC, background=False)
    assert item.state == FAILED and item.reply.startswith("Não abriu")


def test_store_limits_and_stuck_requests(store):
    with pytest.raises(RequestError):
        store.add("   ", PC)
    with pytest.raises(RequestError):
        store.add("x" * 501, PC)
    item = store.add("  abra \n o  steam ", "anything")
    assert item.text == "abra o steam" and item.source == PC and item.state == THINKING
    store.clock.now += 300
    assert store.items()[0].state == FAILED
    for n in range(40):
        store.add(f"pedido {n}", PC)
    assert len(store.items()) == 30 and store.items()[0].text == "pedido 39"
    assert store.clear() == 30 and store.items() == []


def test_store_keeps_items_on_disk(store):
    item = store.add("steam", PHONE, voice=True)
    store.update(item.id, state=OPENED, reply="Abrindo Steam", opened=["Steam"])
    saved = json.loads(store.index.read_text())["items"][0]
    assert saved["text"] == "steam" and saved["source"] == PHONE and saved["voice"] is True
    assert saved["state"] == OPENED and saved["finished"] > 0
    assert store.update("missing", state=OPENED) is None


def test_api_and_state(store):
    requests, _ = make(store)
    api = Api(requests=requests)
    with pytest.raises(ApiError):
        api.ask_pc({})
    with pytest.raises(ApiError):
        api.ask_pc({"text": ""})
    first = api.ask_pc({"text": "steam"})
    assert first["state"] == THINKING and first["source"] == PHONE
    wait_until_done(lambda: api.requests()["items"][0]["state"])
    listing = api.requests()["items"]
    assert listing[0]["state"] == OPENED and listing[0]["opened"] == ["Steam"]
    assert api._recent_requests() == listing[:3]


def test_routes_over_https(running, store):  # noqa: F811
    remote, notes = running
    requests, _ = make(store)
    remote.api = Api(requests=requests)
    token = pair(remote, notes)
    status, _, _ = call(remote, "POST", "/requests", {"text": "steam"})
    assert status == 401
    status, item, _ = call(remote, "POST", "/requests", {"text": "steam"}, token=token)
    assert status == 200 and item["text"] == "steam"
    status, _, _ = call(remote, "POST", "/requests", {"text": ""}, token=token)
    assert status == 400
    status, listing, _ = call(remote, "GET", "/requests", token=token)
    assert status == 200 and listing["items"][0]["id"] == item["id"]


def test_profile_names_go_without_email_or_pasted_image():
    assert agent.profile_name("Trabalho (ana@exemplo.com)") == "Trabalho"
    assert agent.profile_name("Anadata:image/png;base64,iVBORw0KGgo+/AAA= (a@exemplo.com)") == "Ana"
    assert agent.profile_name("Pessoal") == "Pessoal"


def test_pc_page_lists_and_sends(store, monkeypatch, tmp_path):
    from mylinux.ask import voice

    for name in ("SETTINGS_FILE", "STATE_FILE"):
        monkeypatch.setattr(voice, name, tmp_path / name)
    gi = pytest.importorskip("gi")
    gi.require_version("Adw", "1")
    from gi.repository import Adw

    Adw.init()
    from mylinux.ask import launcher
    from mylinux.ask.page import AskPage, status_line

    requests, _ = make(store)
    monkeypatch.setattr(launcher, "_shared", requests)

    class Window:
        toasts = []

        def toast(self, text):
            self.toasts.append(text)

    window = Window()
    page = AskPage(window)
    page.send("   ")
    assert window.toasts == ["Escreva o que abrir"]
    page.entry.set_text("steam")
    page.send()
    assert page.entry.get_text() == ""
    wait_until_done(lambda: store.items()[0].state)
    page.history.refresh()
    assert len(page.history.rows) == 1
    assert status_line(store.items()[0]).endswith("Abrindo Steam")
    page.history.clear()
    assert store.items() == [] and len(page.history.rows) == 1


def test_model_note_says_what_is_wrong_with_the_local_ollama():
    from mylinux.ask.page import models_note

    url = "http://127.0.0.1:11434"
    assert "não está instalado" in models_note(url, installed=lambda: False, startable=lambda: True)
    assert "liga sozinho" in models_note(url, installed=lambda: True, startable=lambda: True)
    assert "sudo systemctl start ollama" in models_note(url, installed=lambda: True, startable=lambda: False)
    assert models_note("http://192.0.2.10:11434", installed=lambda: False) == "O Ollama em http://192.0.2.10:11434 não respondeu."
