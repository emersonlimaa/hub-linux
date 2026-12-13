import json

import pytest

from mylinux.ask.launcher import Requests
from mylinux.ask.store import NOTHING, OPENED, PC, PHONE
from mylinux.remote.api import Api
from mylinux.smarthome.registry import SmartHome

from test_ask import CTX, FakeSystem, store  # noqa: F401
from test_remote import call, pair, running  # noqa: F401
from test_smarthome import kinds  # noqa: F401
from test_smarthome_alexa import FakeAmazon, alexa_kind, no_bridge_commands, signed_in  # noqa: F401
from test_smarthome_alexa import Clock


@pytest.fixture()
def amazon():
    return FakeAmazon()


@pytest.fixture()
def home(amazon, tmp_path):
    return signed_in(amazon, Clock(), tmp_path / "smarthome" / "providers.json")


def lamp_id(home):
    return f"{home.providers()[0].id}:ent-lamp-1"


def test_phone_routes(running, home, amazon):  # noqa: F811
    remote, notes = running
    remote.api = Api(smarthome=home)
    token = pair(remote, notes)
    status, _, _ = call(remote, "GET", "/smarthome")
    assert status == 401
    status, data, _ = call(remote, "GET", "/smarthome", token=token)
    assert status == 200 and [d["name"] for d in data["devices"]] == ["Luz do quarto", "Abajur"]
    status, item, _ = call(remote, "POST", "/smarthome/action", {"id": lamp_id(home), "action": "turn_off"},
                           token=token)
    assert status == 200 and item["on"] is False
    plug = f"{home.providers()[0].id}:ent-plug"
    status, error, _ = call(remote, "POST", "/smarthome/action", {"id": plug, "action": "brightness", "value": 3},
                            token=token)
    assert status == 400 and "brilho" in error["error"]
    status, _, _ = call(remote, "POST", "/smarthome/action", {"id": plug, "action": "explode"}, token=token)
    assert status == 400
    before = len(amazon.bodies("/nexus/v1/graphql"))
    call(remote, "GET", "/smarthome?fresh=1", token=token)
    assert len(amazon.bodies("/nexus/v1/graphql")) == before + 1


def asking(store, smarthome):  # noqa: F811
    asked = []

    def ask(text, ctx):
        asked.append(text)
        return [], "não entendi"

    return Requests(store=store, system=FakeSystem(), context=lambda: CTX, ask=ask, smarthome=smarthome), asked


def test_ask_pc_turns_lights_on_and_off_without_the_agent(store, home, amazon):  # noqa: F811
    requests, asked = asking(store, home)
    item = requests.ask("apaga a luz do quarto", PHONE, background=False, voice=True)
    assert (item.state, item.reply) == (OPENED, "Luz do quarto apagada")
    assert amazon.sent() == {"action": "turnOff"}
    item = requests.ask("deixa o quarto em 30%", PC, background=False)
    assert item.reply == "Luz do quarto em 30%"
    item = requests.ask("acende as luzes", PC, background=False)
    assert item.state == OPENED and item.opened == ["Luz do quarto"]
    assert asked == []


def test_a_name_that_is_not_a_device_goes_the_usual_way(store, home, amazon):  # noqa: F811
    requests, _asked = asking(store, home)
    item = requests.ask("liga o Steam", PC, background=False)
    assert item.state != OPENED or item.opened == ["Steam"]
    assert all(m != "PUT" for m, *_ in amazon.calls)


def test_without_providers_light_phrases_go_the_usual_way(store, tmp_path, amazon):  # noqa: F811
    nobody = SmartHome(path=tmp_path / "none.json", kinds={"alexa": alexa_kind(amazon, Clock())})
    requests, asked = asking(store, nobody)
    item = requests.ask("apaga a luz da sala", PC, background=False)
    assert asked == ["apaga a luz da sala"] and item.state == NOTHING
    assert amazon.calls == []


@pytest.fixture()
def connections(tmp_path, amazon, kinds):  # noqa: F811
    return SmartHome(path=tmp_path / "connections.json", kinds=kinds(alexa=alexa_kind(amazon, Clock())))


def phone(running, smarthome):  # noqa: F811
    remote, notes = running
    remote.api = Api(smarthome=smarthome)
    return remote, pair(remote, notes)


def test_kinds_describe_the_form_and_alexa_is_added_on_the_pc(running, connections):  # noqa: F811
    remote, token = phone(running, connections)
    assert call(remote, "GET", "/smarthome/kinds")[0] == 401
    status, data, _ = call(remote, "GET", "/smarthome/kinds", token=token)
    assert status == 200
    kinds = {kind["kind"]: kind for kind in data["kinds"]}
    assert kinds["alexa"]["signIn"] is True and kinds["alexa"]["fields"] == []
    fake = kinds["fake"]
    assert fake["title"] == "Conexão de teste" and fake["signIn"] is False
    assert fake["fields"][1] == {"name": "token", "label": "Token", "kind": "text", "required": True, "choices": [],
                                 "placeholder": "", "secret": True}
    assert fake["fields"][2]["required"] is False
    status, error, _ = call(remote, "POST", "/smarthome/providers/add", {"kind": "alexa", "values": {}}, token=token)
    assert status == 400 and error["error"] == "Entre na conta Alexa pelo MyLinux no PC."


def test_choices_go_out_as_value_and_label():
    from mylinux.remote.smarthome_wire import field_out
    from mylinux.smarthome.providers.base import Field

    field = Field("version", "Versão", kind="choice", choices=(("3.3", "3.3"), ("3.4", "3.4 (nova)")))
    assert field_out(field)["choices"] == [{"value": "3.3", "label": "3.3"}, {"value": "3.4", "label": "3.4 (nova)"}]


def test_the_phone_adds_lists_and_removes_connections_without_secrets(running, connections):  # noqa: F811
    remote, token = phone(running, connections)
    assert call(remote, "GET", "/smarthome/providers", token=token)[1] == {"providers": []}
    body = {"kind": "fake", "values": {"name": " Sala ", "token": "segredo-do-token", "room": 3}}
    status, data, _ = call(remote, "POST", "/smarthome/providers/add", body, token=token)
    assert status == 200 and data["added"]["name"] == "Sala"
    assert data["added"] == data["providers"][0]
    assert set(data["added"]) == {"id", "kind", "name", "title", "signIn", "needsSignIn"}
    assert data["added"]["signIn"] is False
    added = connections.providers()[0]
    assert added.token == "segredo-do-token"
    status, listed, _ = call(remote, "GET", "/smarthome/providers", token=token)
    assert listed == {"providers": [data["added"]]} and "segredo" not in json.dumps(listed)
    status, devices, _ = call(remote, "GET", "/smarthome", token=token)
    assert [d["name"] for d in devices["devices"]][:2] == ["Luz do quarto", "Abajur"]
    status, data, _ = call(remote, "POST", "/smarthome/providers/remove", {"id": added.id}, token=token)
    assert status == 200 and data == {"providers": []} and connections.providers() == []
    status, error, _ = call(remote, "POST", "/smarthome/providers/remove", {"id": added.id}, token=token)
    assert status == 404 and error["error"] == "Essa conexão não está mais na lista."


def test_form_errors_keep_the_status_and_message_of_the_provider(running, connections):  # noqa: F811
    remote, token = phone(running, connections)
    refused = {"kind": "fake", "values": {"name": "Sala", "token": "recusado"}}
    status, error, _ = call(remote, "POST", "/smarthome/providers/add", refused, token=token)
    assert status == 409 and error["error"] == "O serviço recusou o token."
    unknown = {"kind": "zigbee", "values": {}}
    status, error, _ = call(remote, "POST", "/smarthome/providers/add", unknown, token=token)
    assert status == 400 and "não está disponível" in error["error"]
    for broken in ({"values": {}}, {"kind": "fake"}, {"kind": "fake", "values": ["a"]}):
        assert call(remote, "POST", "/smarthome/providers/add", broken, token=token)[0] == 400
    assert call(remote, "POST", "/smarthome/providers/remove", {}, token=token)[0] == 400
    assert connections.providers() == []


def test_alexa_leaves_the_kinds_once_signed_in(running, home):  # noqa: F811
    remote, token = phone(running, home)
    status, data, _ = call(remote, "GET", "/smarthome/kinds", token=token)
    assert "alexa" not in [kind["kind"] for kind in data["kinds"]]
    status, data, _ = call(remote, "GET", "/smarthome/providers", token=token)
    assert [(p["kind"], p["title"], p["signIn"], p["needsSignIn"]) for p in data["providers"]] == [
        ("alexa", "Conta Alexa", True, False)]
