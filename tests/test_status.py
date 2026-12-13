import json

import pytest
from gi.repository import Gio

from mylinux.status import machine, services
from mylinux.status.services import Service, Watched

SHOW = """Id=jellyfin.service
Description=Jellyfin: servidor de músicas (http://localhost:8096)
LoadState=loaded
ActiveState=active
SubState=running
ActiveEnterTimestamp=@1792929870
UnitFileState=enabled

Id=syncthing.service
Description=Syncthing - Open Source Continuous File Synchronization
LoadState=loaded
ActiveState=inactive
SubState=dead
ActiveEnterTimestamp=
UnitFileState=disabled

Id=missing.service
Description=missing.service
LoadState=not-found
ActiveState=inactive
SubState=dead
ActiveEnterTimestamp=
UnitFileState=
"""


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(services, "FILE", tmp_path / "status.json")


def test_reads_systemctl_show_blocks():
    jellyfin, syncthing, missing = services.parse_show(SHOW, system=False)
    assert (jellyfin.unit, jellyfin.state, jellyfin.since) == ("jellyfin.service", "on", 1792929870.0)
    assert (syncthing.state, syncthing.since) == ("stopped", None)
    assert missing.state == "missing" and not missing.exists


def test_name_detail_and_address_come_from_the_description():
    jellyfin, syncthing, _ = services.parse_show(SHOW, system=False)
    assert jellyfin.name == "Jellyfin"
    assert jellyfin.detail == "servidor de músicas"
    assert jellyfin.url == "http://localhost:8096"
    assert syncthing.name == "Syncthing" and syncthing.url is None
    assert Service("mylinux.service", False, "MyLinux — refaz o papel de parede").name == "MyLinux"
    assert Service("x.service", True, "Example background agent (USB HID)").detail == "USB HID"
    assert Service("empty.service", False, "").name == "empty"


@pytest.mark.parametrize(("active", "state", "up"), [("failed", "failed", False), ("activating", "starting", True),
                                                     ("deactivating", "stopping", False), ("reloading", "on", True),
                                                     ("inactive", "stopped", False)])
def test_states(active, state, up):
    service = Service("a.service", False, load="loaded", active=active)
    assert service.state == state
    assert service.is_up is up
    assert state in services.STATE_LABELS


def test_every_state_has_a_label():
    assert set(services.STATE_LABELS) == {services.ON, services.STOPPED, services.FAILED, services.STARTING,
                                          services.STOPPING, services.MISSING}


def test_defaults_are_the_known_ones_in_use(monkeypatch):
    def fake_read(watched):
        in_use = {("jellyfin.service", False), ("jellyfin.service", True), ("docker.service", True)}
        installed_only = {("syncthing.service", False)}
        out = []
        for w in watched:
            key = (w.unit, w.system)
            if key in in_use:
                out.append(Service(w.unit, w.system, load="loaded", active="active"))
            elif key in installed_only:
                out.append(Service(w.unit, w.system, load="loaded", active="inactive", enabled="disabled"))
            else:
                out.append(Service(w.unit, w.system, load="not-found"))
        return out

    monkeypatch.setattr(services, "read", fake_read)
    assert services.defaults() == [Watched("jellyfin.service", False), Watched("docker.service", True)]


def test_choice_is_saved(monkeypatch):
    monkeypatch.setattr(services, "defaults", lambda: [Watched("default.service")])
    assert services.load() == [Watched("default.service")]
    services.save([Watched("a.service"), Watched("b.service", True)])
    assert services.load() == [Watched("a.service"), Watched("b.service", True)]
    assert json.loads(services.FILE.read_text())["services"][1] == {"unit": "b.service", "system": True}


def test_since_text():
    assert services.since_text(None) == ""
    assert services.since_text(1000, now=1030) == "agora"
    assert services.since_text(0, now=5 * 60) == "há 5 min"
    assert services.since_text(0, now=2 * 3600 + 15 * 60) == "há 2 h 15 min"
    assert services.since_text(0, now=9 * 3600 + 15 * 60) == "há 9 h"
    assert services.since_text(0, now=86400) == "há 1 dia"
    assert services.since_text(0, now=3 * 86400) == "há 3 dias"


def test_only_real_actions():
    with pytest.raises(ValueError):
        services.act(Service("a.service", False), "mask")


def test_addresses_without_docker_bridges():
    text = json.dumps([
        {"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}]},
        {"ifname": "enp5s0", "addr_info": [{"local": "192.168.1.20"}, {"local": "192.168.1.21"}]},
        {"ifname": "tailscale0", "addr_info": [{"local": "100.101.102.103"}]},
        {"ifname": "docker0", "addr_info": [{"local": "172.17.0.1"}]},
        {"ifname": "br-1234abcd5678", "addr_info": [{"local": "172.18.0.1"}]},
        {"ifname": "lxcbr0", "addr_info": [{"local": "10.0.3.1"}]},
        {"ifname": "wlp2s0", "addr_info": [{"local": "10.0.0.5"}]},
    ])
    assert machine.parse_addresses(text) == (["192.168.1.20", "192.168.1.21", "10.0.0.5"], ["100.101.102.103"])
    assert machine.parse_addresses("not json") == ([], [])


def test_apt_check_output():
    assert machine.parse_apt_check("51;0") == (51, 0)
    assert machine.parse_apt_check("some warning\n3;2\n") == (3, 2)
    assert machine.parse_apt_check("") is None
    assert machine.parse_apt_check("error") is None


def test_internet_states_have_labels():
    assert machine.internet_state(Gio.NetworkConnectivity.FULL) == machine.CONNECTED
    assert machine.internet_state(Gio.NetworkConnectivity.PORTAL) == machine.LIMITED
    assert machine.internet_state(Gio.NetworkConnectivity.LIMITED) == machine.LIMITED
    assert machine.internet_state(Gio.NetworkConnectivity.LOCAL) == machine.OFFLINE
    assert machine.INTERNET_LABELS[machine.OFFLINE] == "Sem internet"


def test_updates_are_read_once_per_interval(monkeypatch):
    calls = []

    class Done:
        stderr = "4;1"

    def fake_run(command, **_kwargs):
        calls.append(command)
        return Done()

    class FakeCpu:
        def sample(self):
            return None

    monkeypatch.setattr(machine.subprocess, "run", fake_run)
    monkeypatch.setattr(machine.sysinfo, "CpuMonitor", FakeCpu)
    later = 1000.0 + machine.UPDATES_EVERY_SECONDS + 1
    clock = iter([1000.0, 1100.0, later, later])
    monkeypatch.setattr(machine.time, "monotonic", lambda: next(clock))
    reader = machine.Reader()
    assert reader.updates() == (4, 1)
    assert reader.updates() == (4, 1)
    assert reader.updates() == (4, 1)
    assert len(calls) == 2
