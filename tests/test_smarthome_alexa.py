import base64
import hashlib
import json
import urllib.error
import urllib.parse

import pytest

from mylinux.smarthome.command import run
from mylinux.smarthome.items import summary
from mylinux.smarthome.providers import alexa, alexa_account
from mylinux.smarthome.providers.alexa import Alexa, control_body, parse_devices, parse_states
from mylinux.smarthome.providers.alexa_account import Account, AccountError, Amazon, Response, start_sign_in
from mylinux.smarthome.providers.base import SmartHomeError
from mylinux.smarthome.registry import SmartHome

ENDPOINTS = [
    {"endpointId": "e1", "friendlyName": "Luz do quarto", "legacyAppliance": {
        "applianceId": "SKILL_abc==_lamp1", "entityId": "ent-lamp-1", "friendlyName": "Luz do quarto",
        "applianceTypes": ["LIGHT"], "manufacturerName": "Marca", "isEnabled": True,
        "actions": [],
        "capabilities": [
            {"interfaceName": "Alexa.PowerController"}, {"interfaceName": "Alexa.BrightnessController"},
            {"interfaceName": "Alexa.ColorController"}, {"interfaceName": "Alexa.ColorTemperatureController"},
            {"interfaceName": "Alexa.EndpointHealth"},
        ]}},
    {"endpointId": "e2", "legacyAppliance": {
        "applianceId": "SKILL_abc==_plug", "entityId": "ent-plug", "friendlyName": "Abajur",
        "applianceTypes": ["SMARTPLUG"], "manufacturerName": "Marca", "isEnabled": True,
        "actions": ["turnOn", "turnOff"], "capabilities": []}},
    {"endpointId": "e3", "legacyAppliance": {
        "applianceId": "AAA_echo", "entityId": "ent-echo", "friendlyName": "Echo da sala",
        "applianceTypes": ["ALEXA_VOICE_ENABLED"], "isEnabled": True,
        "capabilities": [{"interfaceName": "Alexa.PowerController"}]}},
    {"endpointId": "e4", "legacyAppliance": {
        "applianceId": "SKILL_scene", "entityId": "ent-scene", "friendlyName": "Modo cinema",
        "applianceTypes": ["SCENE_TRIGGER"], "isEnabled": True, "actions": ["turnOn"], "capabilities": []}},
]


def state_of(entity, *caps):
    return {"entity": {"entityId": entity}, "capabilityStates": [json.dumps(c) for c in caps]}


LAMP_STATE = state_of(
    "ent-lamp-1",
    {"namespace": "Alexa.PowerController", "name": "powerState", "value": "ON"},
    {"namespace": "Alexa.BrightnessController", "name": "brightness", "value": 80},
    {"namespace": "Alexa.ColorController", "name": "color", "value": {"hue": 240, "saturation": 1, "brightness": 1}},
    {"namespace": "Alexa.EndpointHealth", "name": "connectivity", "value": {"value": "OK"}},
)
PLUG_STATE = state_of("ent-plug", {"namespace": "Alexa.PowerController", "name": "powerState", "value": "OFF"})


def mode_capability(instance, *values):
    return {"interfaceName": "Alexa.ModeController", "instance": instance,
            "properties": {"supported": [{"name": "mode"}], "readOnly": False},
            "resources": {"friendlyNames": [{"value": {"text": "Mode", "locale": "en-US"}, "@type": "text"}]},
            "configuration": {"ordered": False, "supportedModes": [
                {"value": v, "modeResources": {"friendlyNames": [
                    {"value": {"text": v.split(".")[1].title(), "locale": "en-US"}, "@type": "text"}]}}
                for v in values]}}


AIR = {"endpointId": "e5", "legacyAppliance": {
    "applianceId": "SKILL_st==_ar", "entityId": "ent-ar", "friendlyName": "Ar condicionado da sala",
    "applianceTypes": ["AIR_CONDITIONER"], "manufacturerName": "Marca", "isEnabled": True, "actions": [],
    "capabilities": [json.dumps(c) for c in (
        {"interfaceName": "Alexa.PowerController"},
        mode_capability("AC.ACMode", "ACMode.cool", "ACMode.dry", "ACMode.wind"),
        mode_capability("AC.FanMode", "FanMode.auto", "FanMode.low", "FanMode.medium", "FanMode.high",
                        "FanMode.turbo", "FanMode.windFree"),
        {"interfaceName": "Alexa.TemperatureSensor"},
        {"interfaceName": "Alexa.ThermostatController",
         "configuration": {"supportedModes": [{"value": "OFF"}, {"value": "COOL"}]}},
    )]}}
AIR_STATE = state_of(
    "ent-ar",
    {"namespace": "Alexa.ModeController", "name": "mode", "instance": "AC.ACMode", "value": "ACMode.cool"},
    {"namespace": "Alexa.ThermostatController", "name": "thermostatMode", "value": "COOL"},
    {"namespace": "Alexa.ModeController", "name": "mode", "instance": "AC.FanMode", "value": "FanMode.auto"},
    {"namespace": "Alexa.TemperatureSensor", "name": "temperature", "value": {"value": 79, "scale": "FAHRENHEIT"}},
    {"namespace": "Alexa.ThermostatController", "name": "targetSetpoint", "value": {"value": 26, "scale": "CELSIUS"}},
    {"namespace": "Alexa.PowerController", "name": "powerState", "value": "ON"},
)


class FakeAmazon:
    def __init__(self, endpoints=None, states=None):
        self.calls = []
        self.endpoints = list(ENDPOINTS if endpoints is None else endpoints)
        self.states = states or {"deviceStates": [LAMP_STATE, PLUG_STATE], "errors": []}
        self.refused_exchange = False
        self.unauthorized_once = False
        self.control_errors = []
        self.offline = set()
        self.csrf_page = "/api/language"
        self.market = "www.amazon.com.br"

    def __call__(self, method, url, headers, body=None):
        self.calls.append((method, url, headers, body))
        path = urllib.parse.urlparse(url).path
        if path in self.offline:
            raise AccountError("Sem conexão com a Amazon. O PC está na internet?")
        if path == self.csrf_page:
            return Response(200, [("Set-Cookie", f"csrf={'-123456' if path == '/api/language' else '-777'}; Path=/")],
                            b"{}")
        answers = {
            "/auth/register": self._register,
            "/api/users/me": lambda: Response(200, [], json.dumps({"marketPlaceDomainName": self.market}).encode()),
            "/ap/exchangetoken/cookies": self._exchange,
            "/api/endpoints": lambda: Response(200, [], b'{"websiteApiUrl": "https://alexa.amazon.com.br"}'),
        }
        if path in answers:
            return answers[path]()
        if path.startswith(("/nexus", "/api/phoenix")) and self.unauthorized_once:
            self.unauthorized_once = False
            return Response(401, [], b"")
        if path == "/nexus/v1/graphql":
            return Response(200, [], json.dumps({"data": {"endpoints": {"items": self.endpoints}}}).encode())
        if path == "/api/phoenix/state" and method == "POST":
            return Response(200, [], json.dumps(self.states).encode())
        if path == "/api/phoenix/state" and method == "PUT":
            return Response(200, [], json.dumps({"controlResponses": [], "errors": self.control_errors}).encode())
        return Response(404, [], b"")

    def _register(self):
        return Response(200, [], json.dumps({"response": {"success": {
            "tokens": {"bearer": {"refresh_token": "Atnr|refresh", "access_token": "Atna|acc", "expires_in": 3600},
                       "website_cookies": [{"Name": "session-id", "Value": "\"123\""}]},
            "extensions": {"customer_info": {"given_name": "Maria"}, "device_info": {"device_name": "Maria's MyLinux"}},
        }}}).encode())

    def _exchange(self):
        if self.refused_exchange:
            return Response(400, [], b'{"response": {"error": {"code": "InvalidToken"}}}')
        return Response(200, [], json.dumps({"response": {"tokens": {"cookies": {".amazon.com.br": [
            {"Name": "at-acbbr", "Value": "\"tok\""}, {"Name": "sess-at-acbbr", "Value": "s"}]}}}}).encode())

    def bodies(self, path):
        return [json.loads(b) if b and b[:1] == b"{" else b for m, u, h, b in self.calls
                if urllib.parse.urlparse(u).path == path]

    def sent(self):
        return self.bodies("/api/phoenix/state")[-1]["controlRequests"][0]["parameters"]


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


@pytest.fixture(autouse=True)
def no_bridge_commands(monkeypatch):
    monkeypatch.setattr(alexa, "bridge_device_names", lambda: set())


@pytest.fixture()
def amazon():
    return FakeAmazon()


@pytest.fixture()
def clock():
    return Clock()


def alexa_kind(fake, clock):
    class TestAlexa(Alexa):
        amazon = Amazon(send=fake, clock=clock)

    return TestAlexa


def registry_for(fake, clock, path):
    return SmartHome(path=path, kinds={"alexa": alexa_kind(fake, clock)})


def signed_in(fake, clock, path):
    registry = registry_for(fake, clock, path)
    registry.signed_in(registry.amazon.register(start_sign_in(), "code", {"frc": "f"}))
    fake.calls.clear()
    return registry


@pytest.fixture()
def path(tmp_path):
    return tmp_path / "smarthome" / "providers.json"


@pytest.fixture()
def home(amazon, clock, path):
    return signed_in(amazon, clock, path)


def device_id(registry, native):
    return f"{registry.providers()[0].id}:{native}"


def test_sign_in_address_uses_pkce_and_a_device_id_of_the_alexa_app():
    start = start_sign_in(device_id=None, verifier="v" * 43)
    query = urllib.parse.parse_qs(urllib.parse.urlparse(start.url).query)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(b"v" * 43).digest()).decode().rstrip("=")
    assert query["openid.oa2.code_challenge"] == [challenge]
    assert query["openid.oa2.client_id"] == [f"device:{start.device_id}"]
    assert start.device_id.endswith("23413249564c5635564d32573831") and len(start.device_id) == 64 + 28
    assert query["openid.return_to"] == ["https://www.amazon.com/ap/maplanding"]
    assert query["language"] == ["pt_BR"]


def test_code_comes_only_from_the_landing_page():
    good = "https://www.amazon.com/ap/maplanding?openid.oa2.authorization_code=ANabc&openid.mode=id_res"
    assert alexa_account.code_from_url(good) == "ANabc"
    assert alexa_account.code_from_url("https://www.amazon.com/ap/signin?openid.oa2.authorization_code=x") is None
    assert alexa_account.code_from_url("https://www.amazon.com/ap/maplanding?x=1") is None


def test_register_exchanges_cookies_finds_csrf_and_the_country(amazon, clock):
    start = start_sign_in()
    account = Amazon(send=amazon, clock=clock).register(start, "code", {"frc": "abc", "session-id": "1"})
    register = amazon.bodies("/auth/register")[0]
    assert register["auth_data"] == {"client_id": start.device_id, "authorization_code": "code",
                                     "code_verifier": start.verifier, "code_algorithm": "SHA-256",
                                     "client_domain": "DeviceLegacy"}
    assert register["user_context_map"] == {"frc": "abc"}
    assert {"Name": "session-id", "Value": "1"} in register["cookies"]["website_cookies"]
    assert register["registration_data"]["app_name"] == "MyLinux"
    exchange = urllib.parse.parse_qs(amazon.bodies("/ap/exchangetoken/cookies")[0].decode())
    assert exchange["source_token"] == ["Atnr|refresh"] and exchange["domain"] == [".amazon.com.br"]
    assert account.domain == "amazon.com.br" and account.host == "alexa.amazon.com.br"
    assert account.csrf == "-123456" and account.cookies["csrf"] == "-123456"
    assert account.cookies["at-acbbr"] == "tok"
    assert account.name == "Maria" and account.is_linked
    assert Account.from_dict(account.to_dict()) == account


def test_the_account_is_saved_only_for_the_user(home, path):
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    [entry] = json.loads(path.read_text())["providers"]
    assert entry["kind"] == "alexa" and entry["config"]["account"]["refresh_token"] == "Atnr|refresh"


def test_sign_in_is_kept_when_the_cookie_exchange_drops_and_the_list_finishes_it(amazon, clock, path):
    amazon.offline = {"/ap/exchangetoken/cookies"}
    registry = registry_for(amazon, clock, path)
    account = registry.amazon.register(start_sign_in(), "code", {"frc": "f"})
    assert account.refresh_token == "Atnr|refresh" and account.is_linked and not account.csrf
    registry.signed_in(account)
    amazon.offline = set()
    other = registry_for(amazon, clock, path)
    data = other.list(fresh=True)
    assert data["error"] is None and len(data["devices"]) == 2
    assert json.loads(path.read_text())["providers"][0]["config"]["account"]["csrf"] == "-123456"


def test_a_csrf_page_that_drops_does_not_stop_the_others(amazon, clock):
    amazon.offline = {"/api/language", "/spa/index.html"}
    amazon.csrf_page = "/api/strings"
    account = Amazon(send=amazon, clock=clock).register(start_sign_in(), "code", {"frc": "f"})
    assert account.csrf == "-777"
    assert not [u for m, u, h, b in amazon.calls if "devices-v2" in u]


def test_without_network_on_every_csrf_page_the_message_is_the_network(amazon, clock):
    account = Account(refresh_token="r")
    amazon.offline = {p.split("?")[0] for p in alexa_account.CSRF_PAGES}
    amazon.csrf_page = None
    with pytest.raises(AccountError, match="Sem conexão"):
        Amazon(send=amazon, clock=clock).renew(account)
    assert not account.needs_sign_in


def test_refused_refresh_token_asks_to_sign_in_again(amazon, clock):
    account = Account(refresh_token="velho")
    amazon.refused_exchange = True
    with pytest.raises(AccountError, match="entrar de novo"):
        Amazon(send=amazon, clock=clock).renew(account)
    assert account.needs_sign_in and not account.is_linked


def test_http_says_slow_apart_from_offline_and_retries_only_reads(monkeypatch, caplog):
    attempts = []

    def slow(request, timeout):
        attempts.append(request.get_method())
        raise urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr(alexa_account._opener, "open", slow)
    with pytest.raises(AccountError, match="demorou"):
        alexa_account.http("GET", "https://alexa.amazon.com.br/api/language?x=secret", {})
    assert attempts == ["GET", "GET"]
    assert "alexa.amazon.com.br/api/language" in caplog.text and "secret" not in caplog.text
    attempts.clear()

    def offline(request, timeout):
        attempts.append(1)
        raise urllib.error.URLError(OSError("Network is unreachable"))

    monkeypatch.setattr(alexa_account._opener, "open", offline)
    with pytest.raises(AccountError, match="Sem conexão"):
        alexa_account.http("POST", "https://api.amazon.com/auth/register", {}, b"{}")
    assert attempts == [1]


def test_country_comes_as_a_bare_domain_however_amazon_sends_it():
    for value in ("https://www.amazon.com.br", "www.amazon.com.br", "amazon.com.br", "https://www.amazon.com.br/",
                  " HTTPS://WWW.AMAZON.COM.BR ", "www.amazon.com.br:443"):
        assert alexa_account.account_domain(value) == "amazon.com.br", value
    assert alexa_account.account_domain("https://www.amazon.com") == "amazon.com"
    for bad in ("", None, 42, "https://evil.example/amazon.com.br", "amazon", "www.https://www.amazon.com.br.x/"):
        assert alexa_account.account_domain(bad) is None, bad


def test_sign_in_with_the_country_as_a_full_address_talks_to_the_right_site(amazon, clock):
    amazon.market = "https://www.amazon.com.br"
    account = Amazon(send=amazon, clock=clock).register(start_sign_in(), "code", {"frc": "f"})
    assert account.domain == "amazon.com.br" and account.csrf == "-123456"
    hosts = {urllib.parse.urlparse(u).netloc for m, u, h, b in amazon.calls}
    assert "www.amazon.com.br" in hosts and not [h for h in hosts if "https" in h]


def test_the_form_path_creates_the_account_from_the_window_result(amazon, clock, path):
    registry = registry_for(amazon, clock, path)
    start = start_sign_in()
    provider = registry.add_provider("alexa", {"device_id": start.device_id, "verifier": start.verifier,
                                               "code": "code", "cookies": {"frc": "f"}})
    assert provider.account.is_linked and registry.account_summary()["name"] == "Maria"
    assert amazon.bodies("/auth/register")[0]["auth_data"]["client_id"] == start.device_id
    with pytest.raises(SmartHomeError, match="janela da Amazon"):
        registry.add_provider("alexa", {})


def test_only_devices_that_switch_stay_in_the_list():
    devices = parse_devices(ENDPOINTS, "alexa-1")
    assert [d.name for d in devices] == ["Luz do quarto", "Abajur"]
    lamp, plug = devices
    assert (lamp.id, lamp.native_id, lamp.entity_type, lamp.kind, lamp.provider) == (
        "alexa-1:ent-lamp-1", "ent-lamp-1", "ENTITY", "LIGHT", "alexa-1")
    assert lamp.brightness and lamp.color and lamp.white and lamp.manufacturer == "Marca"
    assert (plug.kind, plug.brightness, plug.color) == ("SMARTPLUG", False, False)


def test_states_read_power_brightness_color_and_reachability():
    white = state_of(
        "ent-w",
        {"namespace": "Alexa.PowerController", "name": "powerState", "value": "ON"},
        {"namespace": "Alexa.ColorController", "name": "color", "value": {"hue": 0, "saturation": 0, "brightness": 1}},
        {"namespace": "Alexa.ColorTemperatureController", "name": "colorTemperatureInKelvin", "value": 2700},
    )
    data = {"deviceStates": [LAMP_STATE, PLUG_STATE, white],
            "errors": [{"code": "ENDPOINT_UNREACHABLE", "entity": {"entityId": "ent-off"}}]}
    states = parse_states(data)
    lamp = states["ent-lamp-1"]
    assert (lamp.on, lamp.brightness, lamp.color, lamp.online) == (True, 80, "#0000ff", True)
    assert states["ent-plug"].on is False
    assert states["ent-w"].color is None and states["ent-w"].white == 2700
    assert states["ent-off"].online is False


def test_list_has_account_devices_with_state_and_choices(home, amazon):
    data = home.list()
    assert data["account"] == {"linked": True, "needsSignIn": False, "name": "Maria", "domain": "amazon.com.br"}
    lamp, plug = data["devices"]
    assert lamp["on"] and lamp["brightness"] == 80 and lamp["color"] == "#1e88e5" and lamp["colorName"] == "blue"
    assert lamp["manufacturer"] == "Marca" and lamp["typeName"] == "Lâmpada"
    assert summary(lamp) == "Lâmpada · Acesa · 80% · Azul"
    assert summary(plug) == "Tomada · Desligado"
    assert {"id": "red", "name": "Vermelho", "hex": "#e53935"} in data["colors"]
    method, url, headers, _ = next(c for c in amazon.calls if c[1].endswith("/api/phoenix/state"))
    assert url == "https://alexa.amazon.com.br/api/phoenix/state"
    assert headers["csrf"] == "-123456" and "csrf=-123456" in headers["Cookie"]
    assert amazon.bodies("/api/phoenix/state")[0]["stateRequests"] == [
        {"entityId": "ent-lamp-1", "entityType": "ENTITY"}, {"entityId": "ent-plug", "entityType": "ENTITY"}]
    home.list()
    assert len(amazon.bodies("/nexus/v1/graphql")) == 1 and len(amazon.bodies("/api/phoenix/state")) == 1


def test_without_account_the_list_is_empty_and_commands_point_to_the_pc(amazon, clock, path):
    registry = registry_for(amazon, clock, path)
    assert registry.list()["devices"] == [] and registry.list()["account"]["linked"] is False
    with pytest.raises(SmartHomeError) as caught:
        registry.control("Luz", "turn_on")
    assert caught.value.status == 409 and amazon.calls == []


def test_commands_go_to_alexa_by_name_and_state_follows(home, amazon):
    item = home.control("quarto", "turn_off")
    assert amazon.bodies("/api/phoenix/state")[-1] == {"controlRequests": [
        {"entityId": "ent-lamp-1", "entityType": "ENTITY", "parameters": {"action": "turnOff"}}]}
    assert item["on"] is False
    item = home.control(device_id(home, "ent-lamp-1"), "brightness", 35)
    assert amazon.sent() == {"action": "setBrightness", "brightness": "35"}
    assert item["brightness"] == 35 and item["on"] is True
    item = home.control("Luz do quarto", "color", "Vermelho")
    assert amazon.sent() == {"action": "setColor", "colorName": "red"}
    assert item["color"] == "#e53935"
    item = home.control("luz do quarto", "white", "quente")
    assert amazon.sent() == {"action": "setColorTemperature", "colorTemperatureName": "warm_white"}
    assert item["color"] is None and item["kelvin"] == 2200
    home.control("quarto", "color", "cyan")
    assert amazon.sent() == {"action": "setColor", "colorName": "cyan"}


def test_toggle_reads_the_state_first(home, amazon):
    home.control("Abajur", "toggle")
    assert amazon.sent() == {"action": "turnOn"}


def test_bad_commands_never_reach_alexa(home, amazon):
    home.devices()
    before = len(amazon.calls)
    for args, message in ((("Abajur", "brightness", 50), "não tem brilho"), (("Luz", "brightness", 0), "1 a 100"),
                          (("Luz", "color", "bege"), "cor desconhecida"), (("Lu", "voar"), "desconhecida"),
                          (("Geladeira", "turn_on"), "Nenhum aparelho")):
        with pytest.raises(SmartHomeError, match=message):
            home.control(*args)
    assert len(amazon.calls) == before


def test_unreachable_lamp_says_so(home, amazon):
    amazon.control_errors = [{"code": "ENDPOINT_UNREACHABLE", "entity": {"entityId": "ent-lamp-1"}}]
    with pytest.raises(SmartHomeError, match="não respondeu"):
        home.control("Luz", "turn_on")
    assert home.item(home.find("Luz"))["reachable"] is False


def test_expired_cookies_are_renewed_once_and_the_request_repeats(home, amazon):
    amazon.unauthorized_once = True
    assert len(home.list()["devices"]) == 2
    paths = [urllib.parse.urlparse(c[1]).path for c in amazon.calls]
    assert paths[:4] == ["/nexus/v1/graphql", "/ap/exchangetoken/cookies", "/api/language", "/api/endpoints"]
    assert paths.count("/nexus/v1/graphql") == 2


def test_old_cookies_are_renewed_before_asking(home, amazon, clock):
    clock.now += 4 * 24 * 3600
    home.list()
    assert urllib.parse.urlparse(amazon.calls[0][1]).path == "/ap/exchangetoken/cookies"


def test_refused_renewal_is_saved_for_the_phone_and_the_pc(home, amazon, clock, path):
    amazon.unauthorized_once = True
    amazon.refused_exchange = True
    data = home.list()
    assert "entrar de novo" in data["error"] and data["account"]["needsSignIn"] is True
    other = registry_for(amazon, clock, path)
    assert other.account_summary()["needsSignIn"] is True and not other.is_linked()
    with pytest.raises(SmartHomeError, match="entrar de novo") as caught:
        other.control("Luz", "turn_on")
    assert caught.value.status == 409


def test_sign_in_in_one_process_shows_in_the_other(amazon, clock, path):
    service = registry_for(amazon, clock, path)
    assert not service.is_linked()
    window = signed_in(amazon, clock, path)
    assert service.is_linked() and service.account_summary()["name"] == "Maria"
    provider_id = service.providers()[0].id
    window.signed_in(window.amazon.register(start_sign_in(), "code"))
    assert [p.id for p in service.providers()] == [provider_id]
    window.sign_out()
    assert not service.is_linked() and json.loads(path.read_text()) == {"providers": []}


def test_air_conditioner_has_temperature_modes_and_fan_in_portuguese():
    [air] = parse_devices([AIR], "alexa-1")
    assert air.kind == "AIR_CONDITIONER" and air.temperature and air.temperature_range == (16, 30)
    assert [(m.instance, m.label, [label for _v, label in m.options]) for m in air.modes] == [
        ("AC.ACMode", "Modo", ["Frio", "Seco", "Purificar"]),
        ("AC.FanMode", "Ventilação", ["Auto", "Baixa", "Média", "Alta", "Turbo", "Wind-Free"])]
    state = parse_states({"deviceStates": [AIR_STATE]})["ent-ar"]
    assert state.target == 26 and state.temperature == 26.1 and state.on
    assert state.modes == {"AC.ACMode": "ACMode.cool", "AC.FanMode": "FanMode.auto"}


def test_air_conditioner_commands_go_as_alexa_accepts_them():
    [air] = parse_devices([AIR], "alexa-1")

    def params(action, value):
        return control_body(air, action, value)["controlRequests"][0]["parameters"]

    assert params("temperature", 23.0) == {"action": "setTargetTemperature", "targetTemperature.value": "23",
                                           "targetTemperature.scale": "celsius"}
    assert params("temperature", 22.6)["targetTemperature.value"] == "23"
    assert params("mode", "FanMode.low") == {"action": "setModeValue", "instance": "AC.FanMode", "mode": "FanMode.low"}
    assert params("mode", "ACMode.dry") == {"action": "setModeValue", "instance": "AC.ACMode", "mode": "ACMode.dry"}


def test_air_conditioner_in_the_list_summary_and_after_a_command(clock, path):
    fake = FakeAmazon(endpoints=[AIR], states={"deviceStates": [AIR_STATE], "errors": []})
    registry = signed_in(fake, clock, path)
    [item] = registry.list(fresh=True)["devices"]
    assert item["capabilities"]["temperature"] and item["capabilities"]["modes"]
    assert item["temperature"] == {"target": 26.0, "ambient": 26.1, "min": 16, "max": 30}
    assert summary(item) == "Ar-condicionado · Ligado · 26 °C · Frio · Auto · sala 26,1 °C"
    after = registry.control(item["id"], "temperature", 23)
    assert after["temperature"]["target"] == 23
    after = registry.control(item["id"], "mode", "turbo")
    assert {m["id"]: m["current"] for m in after["modes"]}["AC.FanMode"] == "FanMode.turbo"
    registry.control(item["id"], "mode", "Seco")
    for wrong in (15, 31, None):
        with pytest.raises(SmartHomeError):
            registry.control(item["id"], "temperature", wrong)
    sent = [json.loads(b)["controlRequests"][0]["parameters"] for m, u, h, b in fake.calls if m == "PUT"]
    assert sent == [{"action": "setTargetTemperature", "targetTemperature.value": "23",
                     "targetTemperature.scale": "celsius"},
                    {"action": "setModeValue", "instance": "AC.FanMode", "mode": "FanMode.turbo"},
                    {"action": "setModeValue", "instance": "AC.ACMode", "mode": "ACMode.dry"}]


def test_air_conditioner_phrases(clock, path):
    smart_lamp = json.loads(json.dumps(ENDPOINTS[0]))
    smart_lamp["legacyAppliance"].update(entityId="ent-smart", friendlyName="Smart Lâmpada Wi Fi")
    fake = FakeAmazon(endpoints=[AIR, smart_lamp], states={"deviceStates": [AIR_STATE], "errors": []})
    registry = signed_in(fake, clock, path)
    assert run(registry, "liga o ar")["reply"] == "Ar condicionado da sala ligado"
    assert run(registry, "deixa o ar em 22")["reply"] == "Ar condicionado da sala em 22 °C"
    assert run(registry, "coloca o ar no seco")["reply"] == "Ar condicionado da sala: Seco"
    assert run(registry, "deixa o ar no turbo")["reply"] == "Ar condicionado da sala: Turbo"
    assert run(registry, "coloca o ar no youtube") is None
    sent = [json.loads(b)["controlRequests"][0]["parameters"]["action"] for m, u, h, b in fake.calls if m == "PUT"]
    assert sent == ["turnOn", "setTargetTemperature", "setModeValue", "setModeValue"]


def test_the_pc_commands_on_alexa_stay_out_of_the_list(amazon, clock, path, monkeypatch):
    def bridge(ident, name, manufacturer):
        return {"endpointId": ident, "legacyAppliance": {
            "applianceId": f"AAA_{ident}", "entityId": f"ent-{ident}", "friendlyName": name,
            "applianceTypes": ["SMARTPLUG"], "manufacturerName": manufacturer, "isEnabled": True,
            "actions": ["turnOn", "turnOff"], "capabilities": []}}

    amazon.endpoints += [bridge("gamer", "Modo gamer", "TestVendor"), bridge("old", "Comando apagado", "TestVendor"),
                         bridge("proj", "Projetos", "Outro")]
    monkeypatch.setattr(alexa, "bridge_device_names", lambda: {"projetos"})
    registry = signed_in(amazon, clock, path)
    assert [d["name"] for d in registry.list(fresh=True)["devices"]] == ["Luz do quarto", "Abajur"]
    assert registry.find("Modo gamer").name == "Modo gamer"
    assert "ent-gamer" not in json.dumps(amazon.bodies("/api/phoenix/state"))


def test_hyphen_written_by_the_voice_finds_the_device(home):
    assert home.find("luz-do-quarto").name == "Luz do quarto"


def test_any_color_alexa_knows_goes_by_its_name(home, amazon):
    home.control("quarto", "color", "Turquesa")
    assert amazon.sent() == {"action": "setColor", "colorName": "turquoise"}
    item = home.control("quarto", "color", "#41dfd1")
    assert amazon.sent()["colorName"] == "turquoise" and item["colorName"] == "turquoise"
    assert item["colorLabel"] == "Turquesa"
    home.control("quarto", "color", "deep sky blue")
    assert amazon.sent()["colorName"] == "deep_sky_blue"
    home.control("quarto", "color", "verde limão")
    assert amazon.sent()["colorName"] == "chartreuse"
    before = len(amazon.calls)
    for bad in ("preto", "black", "grey", "cor-de-burro-quando-foge"):
        with pytest.raises(SmartHomeError, match="cor desconhecida"):
            home.control("quarto", "color", bad)
    assert len(amazon.calls) == before


def test_state_names_the_real_color_and_the_list_has_the_palette(home, amazon):
    turquoise = state_of(
        "ent-lamp-1",
        {"namespace": "Alexa.PowerController", "name": "powerState", "value": "ON"},
        {"namespace": "Alexa.ColorController", "name": "color", "value": {"hue": 174, "saturation": 0.71, "brightness": 1}},
    )
    amazon.states = {"deviceStates": [turquoise, PLUG_STATE], "errors": []}
    data = home.list()
    lamp = data["devices"][0]
    assert (lamp["colorName"], lamp["colorLabel"], lamp["color"]) == ("turquoise", "Turquesa", "#40e0d0")
    assert summary(lamp) == "Lâmpada · Acesa · Turquesa"
    assert [c["id"] for c in data["colors"]][:3] == ["red", "orange", "yellow"]
    assert {"id": "turquoise", "name": "Turquesa", "hex": "#40e0d0"} in data["palette"]


def test_snapshot_keeps_how_each_device_is_now(home, amazon):
    white = state_of(
        "ent-lamp-1",
        {"namespace": "Alexa.PowerController", "name": "powerState", "value": "ON"},
        {"namespace": "Alexa.BrightnessController", "name": "brightness", "value": 70},
        {"namespace": "Alexa.ColorController", "name": "color", "value": {"hue": 0, "saturation": 0, "brightness": 1}},
        {"namespace": "Alexa.ColorTemperatureController", "name": "colorTemperatureInKelvin", "value": 2650},
    )
    amazon.states = {"deviceStates": [white],
                     "errors": [{"code": "ENDPOINT_UNREACHABLE", "entity": {"entityId": "ent-plug"}}]}
    shot = home.snapshot([("id-velho", "Luz do quarto"), (device_id(home, "ent-plug"), "Abajur")])
    assert shot == {device_id(home, "ent-lamp-1"): {"name": "Luz do quarto", "type": "LIGHT", "on": True,
                                                    "brightness": 70, "color": None, "white": 2650,
                                                    "temperature": None, "modes": {}}}
    home.control(device_id(home, "ent-lamp-1"), "white", shot[device_id(home, "ent-lamp-1")]["white"])
    assert amazon.sent() == {"action": "setColorTemperature", "colorTemperatureName": "soft_white"}
