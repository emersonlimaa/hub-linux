import json
from types import SimpleNamespace

from mylinux.design import data


def _device(ident, name, kind="LIGHT", **extra):
    base = {"id": ident, "name": name, "type": kind, "on": True, "reachable": True, "brightness": None, "color": None,
            "colorLabel": None, "kelvin": None, "capabilities": {"brightness": True, "color": True, "white": True},
            "modes": []}
    base.update(extra)
    return base


def _listing():
    return {"account": {"linked": True}, "error": None, "devices": [
        _device("t1", "Tomada", "SMARTPLUG", capabilities={}),
        _device("l1", "Sala", brightness=80, kelvin=2200),
        _device("l2", "PC", brightness=40, color="#1e88e5", colorLabel="Azul"),
        _device("l3", "Esquerda", on=False),
        _device("l4", "Direita", reachable=False),
        _device("ac", "Ar do quarto", "AIR_CONDITIONER", on=False,
                temperature={"target": 23, "ambient": 26.5, "min": 16, "max": 30},
                modes=[{"id": "AC.FanMode", "name": "Ventilação", "current": "auto",
                        "options": [{"id": "auto", "name": "Auto"}]},
                       {"id": "AC.ACMode", "name": "Modo", "current": "ACMode.cool",
                        "options": [{"id": "ACMode.cool", "name": "Frio"}]}]),
    ]}


def test_lights_and_ac_from_the_smarthome_list():
    home = data.smarthome_from(_listing())
    assert home.has_account and home.error is None
    assert [light.name for light in home.lights] == ["Sala", "PC", "Esquerda", "Direita", "Tomada"]
    room, pc, left, right, plug = home.lights
    assert room.text == "80% · branco quente" and room.color == "#ffb46b"
    assert pc.text == "40% · azul" and pc.color == "#1e88e5"
    assert left.text == "Apagada" and right.text == "Não respondeu"
    assert plug.text == "Ligado" and not plug.is_bulb
    ac = home.ac
    assert (ac.name, ac.target, ac.mode, ac.on, ac.minimum, ac.maximum) == ("Ar do quarto", 23, "Frio", False, 16, 30)
    assert [m.instance for m in ac.modes] == ["AC.ACMode", "AC.FanMode"]
    assert ac.mode_for("AC.FanMode").current_name == "Auto"


def test_account_that_needs_signing_in_again():
    home = data.smarthome_from({"account": {"linked": True, "needsSignIn": True}, "devices": []})
    assert "entrar de novo" in home.error


def test_device_icons():
    assert data.device_icon("LIGHT") == "light"
    assert data.device_icon("TV") == "tv"
    assert data.device_icon("FAN") == "fan"
    assert data.device_icon("SMARTPLUG") == "plug"
    assert data.device_icon("ANYTHING") == "plug"


def test_read_and_control_through_the_registry(monkeypatch):
    sent = []

    class Registry:
        linked = True
        connections: list = []

        def is_linked(self):
            return self.linked

        def providers(self):
            return self.connections

        def list(self, fresh=False):
            return _listing()

        def control(self, ident, action, value=None):
            if ident == "broken":
                raise RuntimeError("A lâmpada não respondeu")
            sent.append((ident, action, value))

    registry = Registry()
    monkeypatch.setattr(data, "_registry", lambda: registry)
    assert len(data.read_smarthome().lights) == 5
    assert data.send_to_smarthome("l1", "brightness", 30) is None
    assert data.send_to_smarthome("broken", "turn_on") == "A lâmpada não respondeu"
    assert sent == [("l1", "brightness", 30)]
    assert data.read_smarthome().has_connections
    registry.linked = False
    unlinked = data.read_smarthome()
    assert unlinked.has_account is False and unlinked.has_connections is False
    registry.connections = ["alexa"]
    assert data.read_smarthome().has_connections

    def missing():
        raise ImportError("no registry")

    monkeypatch.setattr(data, "_registry", missing)
    assert data.read_smarthome().error == "no registry"


def test_color_options_send_hex_and_kelvin():
    light = data.Light("l1", "Sala", "LIGHT", True, has_color=True, has_white=True)
    quick, whites = data.color_options(light)
    assert quick[0].action == "color" and quick[0].value == "#ff0000" and quick[0].label == "Vermelho"
    assert [w.value for w in whites] == [2200, 4000, 7000]
    assert all(w.action == "white" and w.label.startswith("Branco ") for w in whites)
    assert data.color_options(data.Light("t1", "Tomada", "SMARTPLUG", True)) == ([], [])


def _snapshot(*items):
    return {"groups": [{"type": "mylinux", "title": "PCs com MyLinux", "items": list(items)},
                       {"type": "http", "title": "Sites e serviços web", "items": [
                           {"key": "site", "name": "Wiki", "state": "on", "text": "200 em 40 ms"}]}]}


def test_servers_and_the_one_that_is_down():
    servers = data.servers_from(_snapshot(
        {"key": "desk", "name": "Desktop", "state": "on", "text": "Ligado há 2 h", "canControl": True},
        {"key": "nas", "name": "NAS", "state": "failed", "text": "Sem resposta", "canControl": True},
    ))
    assert (servers.running_count, len(servers.items)) == (2, 3)
    assert [s.name for s in servers.stopped] == ["NAS"]
    assert servers.groups == [("mylinux", "PCs com MyLinux"), ("http", "Sites e serviços web")]
    assert servers.items[0].can_control and servers.items[2].type == "http"
    assert data.servers_from({}).stopped == []


def test_read_servers_reports_errors(monkeypatch):
    class Broken:
        def snapshot(self):
            raise RuntimeError("servers.json ilegível")

    monkeypatch.setattr(data, "_servers", Broken())
    servers = data.read_servers()
    assert servers.error == "servers.json ilegível" and servers.items == []


def test_today_items_for_today_first(tmp_path, monkeypatch):
    from mylinux.today import watch

    cache = tmp_path / "today.json"
    cache.write_text(json.dumps({"todo": [
        {"text": "Testar no celular", "project": "app", "type": "task", "today": True},
        {"text": "Antiga", "project": "site", "type": "task", "today": False},
        {"text": "Qual das telas?", "project": "app", "type": "reply", "today": True},
    ], "unpushed": [{"project": "app", "commits": 2}], "total": 3}))
    monkeypatch.setattr(watch, "cache", lambda: cache)
    items, total = data.read_today()
    assert [i["text"] for i in items] == ["Testar no celular", "Qual das telas?"]
    assert items[1]["type"] == "reply" and total == 2
    monkeypatch.setattr(watch, "cache", lambda: tmp_path / "missing.json")
    assert data.read_today() == ([], 0)


def test_today_problem_comes_from_the_ollama_check(tmp_path, monkeypatch):
    from mylinux.today import availability, settings

    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "today.json")
    monkeypatch.setattr(availability, "checker", availability.Checker(check=lambda url: "sem resposta"))
    assert data.read_today_problem() == ""
    settings.TodaySettings(folders=[str(tmp_path)]).save()
    assert data.read_today_problem() == "sem resposta"


def test_downloading_sums_what_runs():
    def item(title, speed, fraction):
        return SimpleNamespace(title=title, speed=speed, fraction=fraction)

    reader = SimpleNamespace(read=lambda: SimpleNamespace(running=[item("a.iso", 100, 0.5), item("b.mkv", 300, None)]))
    downloading = data.read_downloading(reader)
    assert (downloading.name, downloading.fraction, downloading.speed, downloading.others) == ("b.mkv", None, 400, 1)
    idle = SimpleNamespace(read=lambda: SimpleNamespace(running=[]))
    assert data.read_downloading(idle) is None
