import pytest

from fake_http_server import FakeService, closed_port_url
from mylinux.smarthome.providers.base import (
    AIR_CONDITIONER,
    BRIGHTNESS,
    COLOR,
    FAN,
    LIGHT,
    MODE,
    PLUG,
    SWITCH,
    TEMPERATURE,
    THERMOSTAT,
    TOGGLE,
    TURN_ON,
    WHITE,
    SmartHomeError,
)
from mylinux.smarthome.providers.home_assistant import HomeAssistant

TOKEN = "long-lived-token"

ENTITIES = [
    {"entity_id": "light.living_room", "state": "on", "attributes": {
        "friendly_name": "Sala", "supported_color_modes": ["color_temp", "hs"], "color_mode": "hs",
        "brightness": 128, "rgb_color": [255, 0, 0], "min_color_temp_kelvin": 2000,
        "max_color_temp_kelvin": 6500}},
    {"entity_id": "light.desk", "state": "on", "attributes": {
        "friendly_name": "Mesa", "supported_color_modes": ["color_temp"], "color_mode": "color_temp",
        "brightness": 255, "color_temp_kelvin": 2700}},
    {"entity_id": "light.porch", "state": "off", "attributes": {
        "friendly_name": "Varanda", "supported_color_modes": ["onoff"]}},
    {"entity_id": "switch.heater", "state": "off", "attributes": {
        "friendly_name": "Aquecedor", "device_class": "outlet"}},
    {"entity_id": "switch.garden", "state": "unavailable", "attributes": {"friendly_name": "Jardim"}},
    {"entity_id": "fan.bedroom", "state": "on", "attributes": {"friendly_name": "Ventilador"}},
    {"entity_id": "input_boolean.guests", "state": "on", "attributes": {}},
    {"entity_id": "climate.bedroom_ac", "state": "cool", "attributes": {
        "friendly_name": "Ar do quarto", "hvac_modes": ["off", "cool", "dry", "fan_only"],
        "min_temp": 16, "max_temp": 30, "temperature": 23, "current_temperature": 26.5}},
    {"entity_id": "climate.hall", "state": "off", "attributes": {
        "friendly_name": "Termostato", "hvac_modes": ["off", "heat"], "temperature": 20}},
    {"entity_id": "sensor.outside", "state": "21", "attributes": {"friendly_name": "Lá fora"}},
]


@pytest.fixture
def service():
    with FakeService() as fake:
        fake.reply("GET", "/api/", {"message": "API running."})
        fake.reply("GET", "/api/states", ENTITIES)
        yield fake


@pytest.fixture
def provider(service):
    return HomeAssistant.create("ha", {"url": service.url + "/", "token": TOKEN})


def by_id(devices):
    return {device.id: device for device in devices}


def service_calls(service):
    return [(item.path, item.json()) for item in service.received if item.path.startswith("/api/services/")]


def test_create_checks_the_api_with_the_token_and_round_trips(service, provider):
    check = service.requests_to("GET", "/api/")[0]
    assert check.headers["authorization"] == f"Bearer {TOKEN}"
    assert provider.url == service.url
    copy = HomeAssistant.from_config(provider.to_config())
    assert (copy.id, copy.url, copy.token) == ("ha", service.url, TOKEN)


def test_create_reports_a_refused_token(service):
    service.reply("GET", "/api/", {"message": "Unauthorized"}, status=401)
    with pytest.raises(SmartHomeError) as error:
        HomeAssistant.create("ha", {"url": service.url, "token": "bad"})
    assert "token" in error.value.message


def test_create_rejects_missing_or_invalid_values_without_contacting_anything(service):
    with pytest.raises(SmartHomeError) as missing:
        HomeAssistant.create("ha", {"url": service.url})
    with pytest.raises(SmartHomeError) as invalid:
        HomeAssistant.create("ha", {"url": "homeassistant.local:8123", "token": TOKEN})
    assert missing.value.status == invalid.value.status == 400
    assert service.received == []


def test_create_reports_an_unreachable_server():
    with pytest.raises(SmartHomeError) as error:
        HomeAssistant.create("ha", {"url": closed_port_url(), "token": TOKEN})
    assert "Sem resposta do Home Assistant" in error.value.message


def test_devices_cover_lights_switches_fans_and_climate(provider):
    devices = by_id(provider.devices())
    assert "ha:sensor.outside" not in devices
    living = devices["ha:light.living_room"]
    assert (living.name, living.kind, living.provider) == ("Sala", LIGHT, "ha")
    assert (living.brightness, living.color, living.white) == (True, True, True)
    desk = devices["ha:light.desk"]
    assert (desk.brightness, desk.color, desk.white) == (True, False, True)
    porch = devices["ha:light.porch"]
    assert (porch.brightness, porch.color, porch.white) == (False, False, False)
    assert devices["ha:switch.heater"].kind == PLUG
    assert devices["ha:switch.garden"].kind == SWITCH
    assert devices["ha:fan.bedroom"].kind == FAN
    assert devices["ha:input_boolean.guests"].kind == SWITCH
    assert devices["ha:input_boolean.guests"].name == "input_boolean.guests"
    air = devices["ha:climate.bedroom_ac"]
    assert (air.kind, air.temperature, air.temperature_range) == (AIR_CONDITIONER, True, (16, 30))
    assert [(mode.instance, mode.options) for mode in air.modes] == [
        ("hvac_mode", [("cool", "Frio"), ("dry", "Seco"), ("fan_only", "Ventilar")])]
    assert devices["ha:climate.hall"].kind == THERMOSTAT


def test_states_translate_entity_attributes(provider):
    devices = provider.devices()
    states = provider.states(devices)
    living = states["ha:light.living_room"]
    assert (living.on, living.brightness, living.color, living.white) == (True, 50, "#ff0000", None)
    desk = states["ha:light.desk"]
    assert (desk.brightness, desk.color, desk.white) == (100, None, 2700)
    assert states["ha:light.porch"].on is False
    assert states["ha:switch.garden"].online is False
    air = states["ha:climate.bedroom_ac"]
    assert (air.on, air.target, air.temperature, air.modes) == (True, 23.0, 26.5, {"hvac_mode": "cool"})
    hall = states["ha:climate.hall"]
    assert (hall.on, hall.modes) == (False, {})


def test_states_ignore_devices_of_other_providers(provider):
    devices = provider.devices()
    foreign = type(devices[0])(id="hue:1", name="Outra", kind=LIGHT, provider="hue")
    assert "hue:1" not in provider.states([*devices, foreign])


def test_states_reuse_a_recent_read_unless_fresh(service, provider):
    devices = provider.devices()
    provider.states(devices)
    provider.states(devices)
    reads = len(service.requests_to("GET", "/api/states"))
    provider.states(devices, fresh=True)
    assert len(service.requests_to("GET", "/api/states")) == reads + 1


@pytest.mark.parametrize(("entity", "action", "value", "path", "data"), [
    ("light.living_room", BRIGHTNESS, 40, "/api/services/light/turn_on", {"brightness_pct": 40}),
    ("light.living_room", COLOR, "#00FF80", "/api/services/light/turn_on", {"rgb_color": [0, 255, 128]}),
    ("light.living_room", WHITE, 2700, "/api/services/light/turn_on", {"color_temp_kelvin": 2700}),
    ("switch.heater", TURN_ON, None, "/api/services/switch/turn_on", {}),
    ("climate.bedroom_ac", TEMPERATURE, "22,5", "/api/services/climate/set_temperature", {"temperature": 22.5}),
    ("climate.bedroom_ac", MODE, "seco", "/api/services/climate/set_hvac_mode", {"hvac_mode": "dry"}),
])
def test_control_calls_the_matching_service(service, provider, entity, action, value, path, data):
    service.answer_with("POST", path, lambda received: (200, []))
    provider.control(by_id(provider.devices())[f"ha:{entity}"], action, value)
    assert service_calls(service) == [(path, {"entity_id": entity, **data})]


def test_toggle_reads_the_current_state_first(service, provider):
    service.reply("POST", "/api/services/fan/turn_off", [])
    provider.control(by_id(provider.devices())["ha:fan.bedroom"], TOGGLE)
    assert service_calls(service) == [("/api/services/fan/turn_off", {"entity_id": "fan.bedroom"})]


def test_control_refuses_values_the_device_does_not_take(service, provider):
    devices = by_id(provider.devices())
    with pytest.raises(SmartHomeError) as too_bright:
        provider.control(devices["ha:light.living_room"], BRIGHTNESS, 150)
    with pytest.raises(SmartHomeError) as no_color:
        provider.control(devices["ha:switch.heater"], COLOR, "#ff0000")
    with pytest.raises(SmartHomeError) as too_cold:
        provider.control(devices["ha:climate.bedroom_ac"], TEMPERATURE, 12)
    with pytest.raises(SmartHomeError) as unknown_mode:
        provider.control(devices["ha:climate.bedroom_ac"], MODE, "turbo")
    assert {too_bright.value.status, no_color.value.status, too_cold.value.status} == {400}
    assert "não muda de cor" in no_color.value.message
    assert "16 a 30" in too_cold.value.message
    assert "frio, seco, ventilar" in unknown_mode.value.message
    assert service_calls(service) == []


def test_control_reports_a_failed_service_call(service, provider):
    service.reply("POST", "/api/services/switch/turn_on", {"message": "boom"}, status=500)
    with pytest.raises(SmartHomeError) as error:
        provider.control(by_id(provider.devices())["ha:switch.heater"], TURN_ON)
    assert error.value.message == "O Home Assistant não conseguiu mudar Aquecedor."
