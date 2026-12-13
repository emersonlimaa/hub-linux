import os
import subprocess
import sys
from pathlib import Path

import pytest

from mylinux.remote.api import Api, ApiError
from mylinux.remote.servers import Refused, Servers, Unavailable, phone_url
from mylinux.servers import peer
from mylinux.servers.health import Container, ServerStatus, Usage, down
from mylinux.servers.registry import HttpServer, MyLinuxServer, Registry, SshServer

PC = MyLinuxServer("pc1", "Escritório", "10.0.0.5", 47380, "ab" * 32, "token")
STORAGE = SshServer("nas1", "NAS", "nas.lan", 22, "admin")
WIKI = HttpServer("web1", "Wiki", "http://localhost:8080/wiki")

STATUSES = {
    "pc1": ServerStatus("on", "Ligado há 2 h", cpu=12, memory=Usage(4, 10), disk=Usage(5, 20), uptime=7200,
                        actions=("lock", "turn_off")),
    "nas1": ServerStatus("on", "carga 0,42", load=0.42, containers=(Container("pihole", "pihole/pihole", "Up"),)),
    "web1": down("Conexão recusada"),
}


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def registry(tmp_path):
    registry = Registry(tmp_path / "servers.json")
    for server in (WIKI, STORAGE, PC):
        registry.add(server)
    return registry


def counting_checker(calls: list):
    def check_all(servers):
        calls.append([s.id for s in servers])
        return {s.id: STATUSES[s.id] for s in servers}

    return check_all


def test_the_snapshot_groups_servers_by_kind_with_english_keys(registry):
    snapshot = Servers(registry, counting_checker([])).snapshot("192.168.1.20")
    assert [(g["type"], g["title"]) for g in snapshot["groups"]] == [
        ("mylinux", "PCs com MyLinux"), ("ssh", "Servidores SSH"), ("http", "Sites e serviços web")]
    pc, storage, wiki = (g["items"][0] for g in snapshot["groups"])
    assert pc == {
        "key": "pc1", "name": "Escritório", "type": "mylinux", "state": "on", "text": "Ligado há 2 h",
        "detail": "10.0.0.5:47380", "url": None, "canControl": True, "actions": ["lock", "turn_off"], "cpu": 12,
        "memory": {"used": 4, "total": 10}, "disk": {"used": 5, "total": 20}, "uptime": 7200, "load": None,
        "responseMs": None, "httpStatus": None, "containers": [],
    }
    assert storage["detail"] == "admin@nas.lan" and storage["canControl"] is False and storage["load"] == 0.42
    assert storage["containers"] == [{"name": "pihole", "image": "pihole/pihole", "status": "Up"}]
    assert wiki["state"] == "failed" and wiki["text"] == "Conexão recusada"
    assert wiki["url"] == "http://192.168.1.20:8080/wiki"


def test_no_servers_means_no_groups(tmp_path):
    assert Servers(Registry(tmp_path / "servers.json"), counting_checker([])).snapshot() == {"groups": []}


def test_the_snapshot_is_reused_for_a_few_seconds_and_redone_when_the_list_changes(registry):
    calls, clock = [], Clock()
    servers = Servers(registry, counting_checker(calls), clock=clock, max_age=10)
    servers.snapshot()
    clock.now += 5
    servers.snapshot()
    assert len(calls) == 1
    clock.now += 6
    servers.snapshot()
    assert len(calls) == 2
    registry.remove("web1")
    servers.snapshot()
    assert calls[-1] == ["nas1", "pc1"]


def test_a_corrupt_registry_is_unavailable(tmp_path):
    path = tmp_path / "servers.json"
    path.write_text("[")
    servers = Servers(Registry(path), counting_checker([]))
    with pytest.raises(Unavailable):
        servers.snapshot()
    with pytest.raises(Unavailable):
        servers.act("pc1", "lock", False)


def test_power_actions_ask_first_and_then_reach_the_other_pc(registry, monkeypatch):
    done = []
    monkeypatch.setattr(peer, "run_action", lambda server, action: done.append((server.id, action)) or "feito")
    servers = Servers(registry, counting_checker([]))
    assert servers.act("pc1", "turn_off", False) == {"question": {"text": "Desligar Escritório?", "button": "Desligar"}}
    assert done == []
    assert servers.act("pc1", "turn_off", True) == {"message": "feito"}
    assert servers.act("pc1", "lock", False) == {"message": "feito"}
    assert done == [("pc1", "turn_off"), ("pc1", "lock")]


def test_actions_that_cannot_run(registry, monkeypatch):
    def unreachable(server, action):
        raise peer.PeerError("Conexão recusada")

    monkeypatch.setattr(peer, "run_action", unreachable)
    servers = Servers(registry, counting_checker([]))
    for key, action, status in (("nope", "lock", 404), ("nas1", "lock", 400), ("pc1", "format", 400),
                                ("pc1", "restart", 502)):
        with pytest.raises(Refused) as refused:
            servers.act(key, action, True)
        assert refused.value.status == status


def test_phone_url_points_local_addresses_at_the_pc():
    assert phone_url("http://localhost:8096", "192.168.1.20") == "http://192.168.1.20:8096"
    assert phone_url("https://127.0.0.1/ui", "pc.lan") == "https://pc.lan/ui"
    assert phone_url("http://localhost.example.com:1", "pc.lan") == "http://localhost.example.com:1"
    assert phone_url("http://localhost:1", None) == "http://localhost:1"
    assert phone_url(None, "pc.lan") is None


def test_the_api_serves_the_list_and_the_actions(registry, monkeypatch):
    monkeypatch.setattr(peer, "run_action", lambda server, action: "feito")
    api = Api(servers=Servers(registry, counting_checker([])))
    assert [g["type"] for g in api.servers("192.168.1.20")["groups"]] == ["mylinux", "ssh", "http"]
    assert api.server_action({"key": "pc1", "action": "turn_off", "confirmed": True}) == {"message": "feito"}
    with pytest.raises(ApiError) as refused:
        api.server_action({"key": "nas1", "action": "lock"})
    assert refused.value.status == 400
    with pytest.raises(ApiError) as missing:
        api.server_action({"action": "lock"})
    assert missing.value.status == 400


def test_host_header_without_port():
    class Request:
        def __init__(self, value):
            self.headers = {"Host": value}

    from mylinux.remote.server import _Handler

    assert _Handler.host(Request("192.168.1.20:47380")) == "192.168.1.20"
    assert _Handler.host(Request("pc.local")) == "pc.local"
    assert _Handler.host(Request("[fe80::1]:47380")) == "[fe80::1]"


CODE = """
import sys
from pathlib import Path
from mylinux.remote.servers import Servers
from mylinux.servers.registry import HttpServer, Registry
registry = Registry(Path(sys.argv[1]))
registry.add(HttpServer("w", "W", "http://127.0.0.1:9/"))
assert Servers(registry).snapshot()["groups"][0]["items"][0]["state"] == "failed"
assert "gi.repository.Gtk" not in sys.modules, "servers loaded GTK"
"""


def test_the_snapshot_does_not_load_gtk(tmp_path):
    src = Path(__file__).resolve().parents[1] / "src"
    env = {
        **os.environ,
        "HOME": str(tmp_path),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "PYTHONPATH": str(src) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    }
    result = subprocess.run([sys.executable, "-c", CODE, str(tmp_path / "servers.json")], env=env,
                            capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-2000:]

