import subprocess

import pytest

from fake_http_server import FakeService
from mylinux.smarthome.providers import hue
from mylinux.smarthome.providers.base import BRIGHTNESS, COLOR, LIGHT, PLUG, TOGGLE, TURN_ON, WHITE, SmartHomeError
from mylinux.smarthome.providers.color_space import kelvin_of, mired_of, rgb_of_xy, xy_of
from mylinux.smarthome.providers.hue import Hue

KEY = "app-key-1234"
LIGHTS = {
    "1": {"name": "Sala", "type": "Extended color light", "state": {
        "on": True, "bri": 254, "xy": [0.6915, 0.3083], "ct": 366, "colormode": "xy", "reachable": True},
        "capabilities": {"control": {"ct": {"min": 153, "max": 454}}}},
    "2": {"name": "Quarto", "type": "Color temperature light", "state": {
        "on": True, "bri": 127, "ct": 370, "colormode": "ct", "reachable": True}},
    "3": {"name": "Abajur", "type": "On/Off plug-in unit", "state": {"on": False, "reachable": False}},
}


@pytest.fixture
def service():
    with FakeService() as fake:
        fake.reply("POST", "/api", [{"success": {"username": KEY}}])
        fake.reply("GET", f"/api/{KEY}/lights", LIGHTS)
        yield fake


@pytest.fixture
def provider(service):
    return Hue.create("hue", {"host": service.url + "/"})


def by_id(devices):
    return {device.id: device for device in devices}


def light_commands(service):
    return [(item.path, item.json()) for item in service.received if item.method == "PUT"]


def test_create_registers_an_app_key_and_round_trips(service, provider):
    registration = service.requests_to("POST", "/api")[0].json()
    assert registration["devicetype"].startswith("mylinux#")
    assert len(registration["devicetype"]) <= len("mylinux#") + hue.DEVICE_NAME_LIMIT
    assert (provider.host, provider.key) == (service.host, KEY)
    copy = Hue.from_config(provider.to_config())
    assert (copy.id, copy.host, copy.key) == ("hue", service.host, KEY)


def test_create_asks_to_press_the_link_button(service):
    service.reply("POST", "/api", [{"error": {"type": 101, "description": "link button not pressed"}}])
    with pytest.raises(SmartHomeError) as error:
        Hue.create("hue", {"host": service.host})
    assert (error.value.message, error.value.status) == ("Aperte o botão da ponte Hue e tente de novo.", 409)


def test_create_rejects_an_invalid_host(service):
    with pytest.raises(SmartHomeError) as error:
        Hue.create("hue", {"host": "ponte da sala"})
    assert error.value.status == 400
    assert service.received == []


def test_a_forgotten_app_key_asks_to_add_the_bridge_again(service, provider):
    service.reply("GET", f"/api/{KEY}/lights", [{"error": {"type": 1, "description": "unauthorized user"}}])
    with pytest.raises(SmartHomeError) as error:
        provider.devices(fresh=True)
    assert error.value.status == 409
    assert "Remova a ponte" in error.value.message


def test_devices_follow_the_light_state_keys(provider):
    devices = by_id(provider.devices())
    color = devices["hue:1"]
    assert (color.name, color.kind, color.provider) == ("Sala", LIGHT, "hue")
    assert (color.brightness, color.color, color.white) == (True, True, True)
    ambiance = devices["hue:2"]
    assert (ambiance.brightness, ambiance.color, ambiance.white) == (True, False, True)
    plug = devices["hue:3"]
    assert (plug.kind, plug.brightness) == (PLUG, False)


def test_states_convert_bridge_values(provider):
    states = provider.states(provider.devices())
    color = states["hue:1"]
    assert (color.on, color.brightness, color.white) == (True, 100, None)
    assert color.color.startswith("#ff")
    ambiance = states["hue:2"]
    assert (ambiance.brightness, ambiance.color, ambiance.white) == (50, None, 2703)
    plug = states["hue:3"]
    assert (plug.on, plug.online) == (False, False)


@pytest.mark.parametrize(("light", "action", "value", "body"), [
    ("1", TURN_ON, None, {"on": True}),
    ("1", BRIGHTNESS, 50, {"on": True, "bri": 127}),
    ("1", BRIGHTNESS, 0, {"on": False}),
    ("1", COLOR, "#ff0000", {"on": True, "xy": list(xy_of((255, 0, 0)))}),
    ("1", WHITE, 2700, {"on": True, "ct": 370}),
    ("1", WHITE, 2200, {"on": True, "ct": 454}),
    ("2", WHITE, 6500, {"on": True, "ct": 154}),
])
def test_control_sends_the_light_state(service, provider, light, action, value, body):
    service.reply("PUT", f"/api/{KEY}/lights/{light}/state", [{"success": {}}])
    provider.control(by_id(provider.devices())[f"hue:{light}"], action, value)
    assert light_commands(service) == [(f"/api/{KEY}/lights/{light}/state", body)]


def test_toggle_turns_a_lit_light_off(service, provider):
    service.reply("PUT", f"/api/{KEY}/lights/1/state", [{"success": {}}])
    provider.control(by_id(provider.devices())["hue:1"], TOGGLE)
    assert light_commands(service) == [(f"/api/{KEY}/lights/1/state", {"on": False})]


def test_control_reports_a_refused_change(service, provider):
    service.reply("PUT", f"/api/{KEY}/lights/3/state", [{"error": {"type": 201, "description": "device is off"}}])
    with pytest.raises(SmartHomeError) as error:
        provider.control(by_id(provider.devices())["hue:3"], TURN_ON)
    assert error.value.message == "A ponte Hue não conseguiu mudar Abajur."


def test_control_refuses_color_on_a_plug(service, provider):
    with pytest.raises(SmartHomeError) as error:
        provider.control(by_id(provider.devices())["hue:3"], COLOR, "#ff0000")
    assert error.value.status == 400
    assert light_commands(service) == []


AVAHI_OUTPUT = "\n".join([
    "+;eth0;IPv4;Philips Hue - 1A2B3C;_hue._tcp;local",
    '=;eth0;IPv6;Philips Hue - 1A2B3C;_hue._tcp;local;hue.local;fe80::1;443;"bridgeid=001788fffe1a2b3c"',
    '=;eth0;IPv4;Philips Hue - 1A2B3C;_hue._tcp;local;hue.local;192.0.2.7;443;"bridgeid=001788fffe1a2b3c"',
    '=;wlan0;IPv4;Philips Hue - 1A2B3C;_hue._tcp;local;hue.local;192.0.2.7;443;"bridgeid=001788fffe1a2b3c"',
])


def fake_avahi(monkeypatch, output):
    monkeypatch.setattr(hue.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(hue.subprocess, "run",
                        lambda command, **_options: subprocess.CompletedProcess(command, 0, output, ""))


def refuse_cloud(monkeypatch):
    def refuse(*_args, **_kwargs):
        raise AssertionError("descoberta pela internet não devia ser usada")

    monkeypatch.setattr(hue, "request_json", refuse)


def test_discover_reads_mdns_first(monkeypatch):
    fake_avahi(monkeypatch, AVAHI_OUTPUT)
    refuse_cloud(monkeypatch)
    assert Hue.discover() == ["192.0.2.7"]


def test_discover_falls_back_to_the_cloud_service(monkeypatch):
    monkeypatch.setattr(hue.shutil, "which", lambda _name: None)
    asked = []

    def cloud(method, url, **_options):
        asked.append((method, url))
        return [{"id": "001788fffe1a2b3c", "internalipaddress": "192.0.2.8", "port": 443}, {"id": "x"}]

    monkeypatch.setattr(hue, "request_json", cloud)
    assert Hue.discover() == ["192.0.2.8"]
    assert asked == [("GET", hue.DISCOVERY_URL)]


def test_discover_finds_nothing_when_both_fail(monkeypatch):
    fake_avahi(monkeypatch, "")

    def offline(*_args, **_kwargs):
        raise SmartHomeError("sem rede")

    monkeypatch.setattr(hue, "request_json", offline)
    assert Hue.discover() == []


def test_color_conversions_round_trip():
    for rgb in ((255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)):
        back = rgb_of_xy(*xy_of(rgb))
        assert all(abs(a - b) <= 3 for a, b in zip(back, rgb)), (rgb, back)
    assert xy_of((0, 0, 0)) == (0.3127, 0.329)
    assert (mired_of(2700), kelvin_of(370)) == (370, 2703)
