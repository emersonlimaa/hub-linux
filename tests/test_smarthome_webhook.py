import pytest

from fake_http_server import FakeService, closed_port_url
from mylinux.smarthome.providers.base import BRIGHTNESS, PLUG, TOGGLE, TURN_OFF, TURN_ON, SmartHomeError
from mylinux.smarthome.providers.webhook import Webhook, reported_on


@pytest.fixture
def service():
    with FakeService() as fake:
        fake.reply("GET", "/on", {"ok": True})
        fake.reply("GET", "/off", {"ok": True})
        fake.reply("POST", "/switch", {"ok": True})
        yield fake


def values_for(service, **changes):
    return {
        "name": "Luz da varanda", "kind": "light", "on_url": f"{service.url}/on", "off_url": f"{service.url}/off",
        "method": "GET", **changes,
    }


def hits(service):
    return [(item.method, item.path) for item in service.received]


def test_create_without_a_state_address_contacts_nothing(service):
    provider = Webhook.create("hook", values_for(service, kind="plug"))
    device = provider.devices()[0]
    assert (device.id, device.name, device.kind, device.provider) == ("hook:main", "Luz da varanda", PLUG, "hook")
    assert (device.brightness, device.color, device.white, device.temperature) == (False, False, False, False)
    assert provider.states([device])["hook:main"].on is None
    assert service.received == []


def test_create_validates_the_form(service):
    with pytest.raises(SmartHomeError) as bad_url:
        Webhook.create("hook", values_for(service, on_url="aparelho.local/on"))
    with pytest.raises(SmartHomeError) as broken_url:
        Webhook.create("hook", values_for(service, off_url="http://[::1/off"))
    with pytest.raises(SmartHomeError) as bad_kind:
        Webhook.create("hook", values_for(service, kind="robot"))
    with pytest.raises(SmartHomeError) as body_on_get:
        Webhook.create("hook", values_for(service, body='{"on": true}'))
    assert {bad_url.value.status, broken_url.value.status, bad_kind.value.status, body_on_get.value.status} == {400}
    assert "Endereço para ligar" in bad_url.value.message
    assert "Endereço para desligar" in broken_url.value.message
    assert service.received == []


def test_the_last_command_is_the_state(service):
    provider = Webhook.create("hook", values_for(service))
    device = provider.devices()[0]
    provider.control(device, TURN_ON)
    assert provider.states([device])["hook:main"].on is True
    provider.control(device, TOGGLE)
    assert provider.states([device])["hook:main"].on is False
    provider.control(device, TOGGLE)
    assert hits(service) == [("GET", "/on"), ("GET", "/off"), ("GET", "/on")]


def test_post_sends_the_body_with_its_content_type(service):
    body = '{"on": true}'
    provider = Webhook.create("hook", values_for(
        service, method="POST", body=body, on_url=f"{service.url}/switch", off_url=f"{service.url}/switch"))
    provider.control(provider.devices()[0], TURN_OFF)
    sent = service.requests_to("POST", "/switch")[0]
    assert (sent.body.decode(), sent.headers["content-type"]) == (body, "application/json")


def test_state_comes_from_the_state_address(service):
    service.reply("GET", "/status", {"relay": "OFF"})
    provider = Webhook.create("hook", values_for(service, state_url=f"{service.url}/status", state_key="relay"))
    device = provider.devices()[0]
    assert provider.states([device])["hook:main"].on is False
    service.reply("GET", "/status", {"relay": True})
    assert provider.states([device], fresh=True)["hook:main"].on is True
    provider.control(device, TOGGLE)
    assert hits(service)[-1] == ("GET", "/off")


def test_an_unreachable_state_address_marks_the_device_offline(service):
    with pytest.raises(SmartHomeError):
        Webhook.create("hook", values_for(service, state_url=closed_port_url()))
    provider = Webhook.from_config({**Webhook.create("hook", values_for(service)).to_config(),
                                    "state_url": closed_port_url()})
    device = provider.devices()[0]
    state = provider.states([device])["hook:main"]
    assert (state.online, state.on) == (False, None)


def test_a_failed_command_keeps_the_last_state(service):
    service.reply("GET", "/on", {"message": "boom"}, status=500)
    provider = Webhook.create("hook", values_for(service))
    device = provider.devices()[0]
    with pytest.raises(SmartHomeError) as error:
        provider.control(device, TURN_ON)
    assert error.value.message == "Erro HTTP 500 de Luz da varanda."
    assert provider.states([device])["hook:main"].on is None


def test_only_power_actions_are_accepted(service):
    provider = Webhook.create("hook", values_for(service))
    with pytest.raises(SmartHomeError) as error:
        provider.control(provider.devices()[0], BRIGHTNESS, 50)
    assert error.value.message == "Luz da varanda não tem brilho."
    assert service.received == []


def test_config_round_trips(service):
    provider = Webhook.create("hook", values_for(service, state_url=f"{service.url}/on", state_key="ok"))
    copy = Webhook.from_config(provider.to_config())
    assert (copy.id, copy.name, copy.settings) == ("hook", "Luz da varanda", provider.settings)
    assert "kind" not in provider.to_config()


@pytest.mark.parametrize(("raw", "key", "on"), [
    (b"on", "", True),
    (b"OFF", "", False),
    (b"1", "", True),
    (b'{"on": 0}', "on", False),
    (b'{"power": "ON"}', "power", True),
    (b'{"power": "ON"}', "missing", None),
    (b'{"power": "ON"}', "", None),
])
def test_reported_on_reads_common_answers(raw, key, on):
    assert reported_on(raw, key) is on
