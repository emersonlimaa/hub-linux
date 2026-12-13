import pytest

from mylinux.remote.api import Api, ApiError, TimedValue
from mylinux.routines import launch, model
from mylinux.routines.model import Item, Routine
from mylinux.status import services
from mylinux.status.services import Service, Watched


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(model, "FILE", tmp_path / "routines.json")
    monkeypatch.setattr(launch, "ACTIVE", tmp_path / "routine-active.json")
    monkeypatch.setattr(services, "FILE", tmp_path / "status.json")
    model.save([Routine(id="gamer", name="Modo gamer", icon="input-gaming-symbolic", color="#c01c28",
                        items=[Item(kind="command", command="true")], dnd=True)])
    services.save([Watched("media-server.service"), Watched("docker.service", True), Watched("mylinux.service")])


@pytest.fixture
def systemd(monkeypatch):
    calls = []

    def read(watched):
        return [Service(w.unit, w.system,
                        description=f"{w.unit.split('.')[0].capitalize()}: algo (http://192.0.2.7:8096)",
                        load="loaded", active="active", since=0) for w in watched]

    def act(service, action):
        calls.append((service.unit, action))
        return True, ""

    monkeypatch.setattr(services, "read", read)
    monkeypatch.setattr(services, "act", act)
    return calls


@pytest.fixture
def shortcuts(monkeypatch, tmp_path):
    from mylinux.routines import shortcut

    monkeypatch.setattr(shortcut, "APPS_DIR", tmp_path / "applications")
    monkeypatch.setattr(shortcut, "ICONS_DIR", tmp_path / "icons" / "hicolor" / "256x256" / "apps")
    return shortcut


def quiet_pc(api, monkeypatch, installed=frozenset({"steam.desktop"})):
    monkeypatch.setattr(api, "_context", lambda: (set(installed), ["DP-1", "HDMI-1"]))
    return api


def test_timed_value_recomputes_after_its_time():
    now = [0.0]
    value = TimedValue(30, clock=lambda: now[0])
    computed = []
    assert value.get(lambda: computed.append(1) or len(computed)) == 1
    now[0] = 29
    assert value.get(lambda: computed.append(1) or len(computed)) == 1
    now[0] = 31
    assert value.get(lambda: computed.append(1) or len(computed)) == 2
    value.clear()
    assert value.get(lambda: 99) == 99


def test_routines_go_with_their_look_and_state(monkeypatch):
    started = []
    monkeypatch.setattr(launch, "start", lambda routine, system=None: started.append(routine.id) or [])
    api = quiet_pc(Api(), monkeypatch)
    listed = api.routines()
    assert listed["active"] is None
    assert listed["list"] == [{"id": "gamer", "name": "Modo gamer", "icon": "input-gaming-symbolic",
                               "color": "#c01c28", "summary": "comando · não perturbe"}]
    assert [m["id"] for m in listed["templates"]] == list(model.TEMPLATES)
    assert api.start_routine("gamer")["alerts"] == []
    assert started == ["gamer"]
    with pytest.raises(ApiError) as missing:
        api.start_routine("does-not-exist")
    assert missing.value.status == 404


def test_stop_returns_the_name(monkeypatch):
    launch.write_active({"routine": "gamer", "name": "Modo gamer", "started": 100, "restore": {}})
    api = quiet_pc(Api(), monkeypatch)
    assert api.routines()["active"] == {"id": "gamer", "name": "Modo gamer", "since": 100}
    monkeypatch.setattr(launch, "_restore_extras", lambda state, system, background=True: None)
    out = api.stop_routine()
    assert out["name"] == "Modo gamer" and out["routines"]["active"] is None


def test_services_say_what_the_phone_may_touch(systemd):
    listed = {s["unit"]: s for s in Api().services()}
    assert listed["media-server.service"]["canControl"] is True
    assert listed["media-server.service"]["url"] == "http://192.0.2.7:8096"
    assert listed["docker.service"]["canControl"] is False
    assert listed["mylinux.service"]["canControl"] is False


def test_only_user_services_in_the_list(systemd):
    api = Api()
    api.service_action("media-server.service", "restart")
    assert systemd == [("media-server.service", "restart")]
    for unit, status in (("docker.service", 403), ("mylinux.service", 403), ("sshd.service", 404)):
        with pytest.raises(ApiError) as refused:
            api.service_action(unit, "turn_off")
        assert refused.value.status == status, unit
    with pytest.raises(ApiError) as bad:
        api.service_action("media-server.service", "mask")
    assert bad.value.status == 400
    assert systemd == [("media-server.service", "restart")]


def test_create_from_a_template_with_what_this_pc_has(monkeypatch, shortcuts, tmp_path):
    api = quiet_pc(Api(), monkeypatch)
    out = api.create_routine("gamer")
    assert out["created"] == "modo-gamer"
    created = model.find(model.load(), "modo-gamer")
    assert [(i.app, i.monitor) for i in created.items] == [("steam.desktop", "DP-1")]
    assert (tmp_path / "applications" / "mylinux-routine-modo-gamer.desktop").exists()
    assert "modo-gamer" in [r["id"] for r in out["routines"]["list"]]
    assert api.create_routine("gamer")["created"] == "modo-gamer-2"
    with pytest.raises(ApiError) as missing:
        api.create_routine("rocket")
    assert missing.value.status == 404


def test_edit_a_routine_from_the_phone(shortcuts):
    api = Api()
    detail = api.routine_detail("gamer")
    assert detail["name"] == "Modo gamer" and detail["items"][0]["type"] == "command"
    detail.update(name="Jogar", icon="applications-games-symbolic", color="#2ec27e", power="performance")
    detail["items"].append({"type": "sites", "sites": ["twitch.tv"], "browser": "", "monitor": "DP-2", "place": "right"})
    detail["items"].append({"type": "app", "app": "steam.desktop", "monitor": "DP-1", "place": "full"})
    out = api.save_routine(detail)
    saved = model.find(model.load(), "gamer")
    assert saved.name == "Jogar" and saved.id == "gamer" and saved.power == "performance"
    assert [(i.kind, i.urls, i.monitor, i.place) for i in saved.items[1:2]] == [
        ("sites", ["https://twitch.tv"], "DP-2", "right")]
    assert out["routine"]["items"][2] == {"type": "app", "app": "steam.desktop", "open": "", "then": "", "sites": [],
                                          "browser": "", "profile": "", "as_app": False, "command": "",
                                          "monitor": "DP-1", "place": "full"}
    entry = (shortcuts.APPS_DIR / "mylinux-routine-gamer.desktop").read_text()
    assert "Name=Jogar" in entry and shortcuts.icon_path("gamer").exists()


def test_new_routine_and_what_is_refused(shortcuts):
    api = Api()
    out = api.save_routine({"name": "Cinema", "items": [{"type": "command", "command": "true", "place": "full"}]})
    assert out["routine"]["id"] == "cinema"
    assert out["routine"]["items"][0]["place"] == ""
    assert out["routine"]["icon"] in model.ICONS
    for body, message in (
        ({"name": ""}, "dê um nome"),
        ({"name": "X", "items": [{"type": "rocket"}]}, "inválido"),
        ({"name": "X", "items": [{"type": "app", "app": ""}]}, "escolha o app"),
        ({"name": "X", "items": [{"type": "sites", "sites": ["isso não é site"]}]}, "endereço inválido"),
        ({"name": "X", "items": [{"type": "command", "command": " "}]}, "escreva o comando"),
    ):
        with pytest.raises(ApiError) as refused:
            api.save_routine(body)
        assert refused.value.status == 400 and message in str(refused.value), body
    assert [r.id for r in model.load()] == ["gamer", "cinema"]


def test_delete_stops_it_first(shortcuts, monkeypatch):
    stopped = []
    monkeypatch.setattr(launch, "stop", lambda system=None: stopped.append(True) or "Modo gamer")
    launch.write_active({"routine": "gamer", "name": "Modo gamer", "started": 1, "restore": {}})
    shortcuts.write(model.load()[0])
    api = quiet_pc(Api(), monkeypatch)
    assert api.delete_routine("gamer")["routines"]["list"] == []
    assert stopped == [True] and not (shortcuts.APPS_DIR / "mylinux-routine-gamer.desktop").exists()
    with pytest.raises(ApiError) as missing:
        api.delete_routine("gamer")
    assert missing.value.status == 404


def test_editor_options():
    options = Api().routine_options()
    assert [p["id"] for p in options["places"]] == list(model.PLACES)
    assert options["browsers"][0]["id"] == ""
    assert options["icons"] == list(model.ICONS) and options["colors"] == list(model.COLORS)
    assert {"id", "name"} <= set(options["power"][0])


def test_folder_claude_and_profile_go_and_come_back(shortcuts):
    api = Api()
    out = api.save_routine({"name": "Trabalho", "items": [
        {"type": "app", "app": "cursor.desktop", "open": " /p/work ", "then": "cursor://anthropic.claude-code/open",
         "monitor": "DP-1", "place": "full"},
        {"type": "sites", "browser": "google-chrome.desktop", "profile": "Profile 3", "sites": [], "as_app": True,
         "monitor": "DP-2", "place": "full"},
    ]})
    editor, browser = out["routine"]["items"]
    assert (editor["open"], editor["then"]) == ("/p/work", "cursor://anthropic.claude-code/open")
    assert (browser["profile"], browser["sites"], browser["as_app"]) == ("Profile 3", [], False)
    saved = model.find(model.load(), "trabalho")
    assert saved.items[0].open == "/p/work" and saved.items[1].profile == "Profile 3"


def test_browsers_carry_their_profiles():
    for browser in Api().routine_options()["browsers"]:
        assert isinstance(browser["profiles"], list)
