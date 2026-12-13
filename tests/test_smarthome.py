import json
import sys

import pytest

from mylinux.ask.store import NOTHING, OPENED
from mylinux.smarthome import colors
from mylinux.smarthome.command import parse, run
from mylinux.smarthome.items import summary
from mylinux.smarthome.providers.base import (
    AIR_CONDITIONER,
    LIGHT,
    PLUG,
    Device,
    DeviceUnreachable,
    Field,
    Mode,
    SmartHomeError,
    State,
)
from mylinux.smarthome.registry import SmartHome


def lamp(provider_id, name="Luz do quarto", native="lamp"):
    return Device(f"{provider_id}:{native}", name, LIGHT, provider_id, brightness=True, color=True, white=True)


def plug(provider_id, name="Abajur", native="plug"):
    return Device(f"{provider_id}:{native}", name, PLUG, provider_id)


def air(provider_id, name="Ar condicionado da sala", native="air"):
    modes = [Mode("ac.mode", "Modo", [("cool", "Frio"), ("dry", "Seco")]),
             Mode("ac.fan", "Ventilação", [("auto", "Auto"), ("turbo", "Turbo")])]
    return Device(f"{provider_id}:{native}", name, AIR_CONDITIONER, provider_id, temperature=True, modes=modes,
                  temperature_range=(16, 30))


class FakeProvider:
    kind = "fake"
    title = "Conexão de teste"
    fields = (Field("name", "Nome"), Field("token", "Token", secret=True), Field("room", "Cômodo", required=False))

    def __init__(self, provider_id, name, token="t1", devices=None):
        self.id = provider_id
        self.name = name
        self.token = token
        self.calls = []
        self.fail = None
        self.unreachable = set()
        self.rotate_token_on_call = False
        self._devices = devices if devices is not None else [lamp(provider_id), plug(provider_id), air(provider_id)]
        self.state = {d.id: State(on=False) for d in self._devices}

    @classmethod
    def create(cls, provider_id, values):
        if values.get("token") == "recusado":
            raise SmartHomeError("O serviço recusou o token.", 409)
        return cls(provider_id, values["name"], values["token"])

    @classmethod
    def from_config(cls, data):
        return cls(data["id"], data["name"], data["token"])

    def to_config(self):
        return {"id": self.id, "name": self.name, "token": self.token}

    def _touch(self, what):
        self.calls.append(what)
        if self.rotate_token_on_call:
            self.token = f"{self.token}+"
        if self.fail:
            raise self.fail

    def devices(self, fresh=False):
        self._touch(("devices", fresh))
        return list(self._devices)

    def states(self, devices, fresh=False):
        self._touch(("states", tuple(d.id for d in devices), fresh))
        return {d.id: self.state[d.id] for d in devices if d.id in self.state}

    def control(self, device, action, value=None):
        self._touch(("control", device.id, action, value))
        if device.id in self.unreachable:
            raise DeviceUnreachable(device.name)


class Kinds:
    def __init__(self):
        self.made = []

    def __call__(self, **extra):
        made = self.made

        class Tracked(FakeProvider):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                made.append(self)

        return {"fake": Tracked, **extra}


@pytest.fixture()
def kinds():
    return Kinds()


@pytest.fixture()
def path(tmp_path):
    return tmp_path / "smarthome" / "providers.json"


@pytest.fixture()
def home(path, kinds):
    registry = SmartHome(path=path, kinds=kinds())
    registry.add_provider("fake", {"name": "Casa", "token": "segredo"})
    return registry


def provider_of(registry, kind="fake"):
    return next(p for p in registry.providers() if p.kind == kind)


def test_added_provider_is_saved_only_for_the_user_with_its_kind(path, kinds):
    registry = SmartHome(path=path, kinds=kinds())
    provider = registry.add_provider("fake", {"name": "Casa", "token": "segredo"})
    assert provider.id.startswith("fake-")
    assert oct(path.stat().st_mode & 0o777) == "0o600" and oct(path.parent.stat().st_mode & 0o777) == "0o700"
    saved = json.loads(path.read_text())
    assert saved == {"providers": [{"kind": "fake", "config": {"id": provider.id, "name": "Casa", "token": "segredo"}}]}
    again = SmartHome(path=path, kinds=kinds())
    assert [(p.id, p.name, p.token) for p in again.providers()] == [(provider.id, "Casa", "segredo")]


def test_create_errors_reach_the_form_and_nothing_is_saved(path, kinds):
    registry = SmartHome(path=path, kinds=kinds())
    with pytest.raises(SmartHomeError, match="recusou o token") as caught:
        registry.add_provider("fake", {"name": "Casa", "token": "recusado"})
    assert caught.value.status == 409 and not path.exists()
    with pytest.raises(SmartHomeError, match="não está disponível") as caught:
        registry.add_provider("nada", {})
    assert caught.value.status == 400


def test_kinds_load_lazily_and_a_missing_module_is_just_unavailable(path, tmp_path, monkeypatch, kinds):
    package = tmp_path / "lazy_kinds"
    package.mkdir()
    (package / "optional_kind.py").write_text(
        "from mylinux.smarthome.providers.base import Field\n"
        "class Optional:\n"
        "    kind = 'optional'\n"
        "    title = 'Opcional'\n"
        "    fields = (Field('host', 'Endereço'),)\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    registry = SmartHome(path=path, kinds=kinds(optional="lazy_kinds.optional_kind:Optional",
                                                 missing="lazy_kinds.not_written:Missing"))
    registry.add_provider("fake", {"name": "Casa", "token": "t"})
    registry.list()
    assert "lazy_kinds.optional_kind" not in sys.modules
    found = registry.provider_kinds()
    assert [(k.kind, k.title) for k in found] == [("fake", "Conexão de teste"), ("optional", "Opcional")]
    assert found[1].fields == (Field("host", "Endereço"),)
    assert "lazy_kinds.optional_kind" in sys.modules


def test_default_kinds_point_to_each_provider_module():
    from mylinux.smarthome.providers import KINDS

    assert KINDS == {
        "alexa": "mylinux.smarthome.providers.alexa:Alexa",
        "home_assistant": "mylinux.smarthome.providers.home_assistant:HomeAssistant",
        "hue": "mylinux.smarthome.providers.hue:Hue",
        "tuya": "mylinux.smarthome.providers.tuya:Tuya",
        "webhook": "mylinux.smarthome.providers.webhook:Webhook",
    }
    assert SmartHome(kinds={"alexa": KINDS["alexa"]}).provider_kinds()[0].title == "Conta Alexa"


def test_devices_of_every_provider_merge_lights_first(home):
    home.add_provider("fake", {"name": "Escritório", "token": "t"})
    names = [d.name for d in home.devices()]
    assert names == ["Luz do quarto", "Luz do quarto", "Abajur", "Abajur", "Ar condicionado da sala",
                     "Ar condicionado da sala"]
    data = home.list()
    assert len(data["devices"]) == 6 and data["error"] is None and data["account"]["linked"] is True


def test_find_by_id_whole_word_or_piece_of_the_name(path, kinds):
    registry = SmartHome(path=path, kinds=kinds())
    provider = registry.add_provider("fake", {"name": "Casa", "token": "t"})
    provider._devices.append(lamp(provider.id, "Smart Lâmpada Wi Fi", "smart"))
    assert registry.find(f"{provider.id}:plug").name == "Abajur"
    assert registry.find("ar").name == "Ar condicionado da sala"
    assert registry.find("ar-condicionado").name == "Ar condicionado da sala"
    assert registry.find("lampada").name == "Smart Lâmpada Wi Fi"
    assert registry.find("LUZ").name == "Luz do quarto"
    provider._devices.append(lamp(provider.id, "Luz da sala", "room"))
    with pytest.raises(SmartHomeError, match="Mais de um aparelho") as caught:
        registry.find("luz")
    assert caught.value.status == 400
    with pytest.raises(SmartHomeError, match="Nenhum aparelho chamado") as caught:
        registry.find("Geladeira")
    assert caught.value.status == 404


def test_without_providers_nothing_is_linked_and_commands_say_so(path, kinds):
    registry = SmartHome(path=path, kinds=kinds())
    data = registry.list()
    assert data["devices"] == [] and data["account"] == {"linked": False, "needsSignIn": False, "name": "",
                                                         "domain": ""}
    with pytest.raises(SmartHomeError, match="Adicione um") as caught:
        registry.control("Luz", "turn_on")
    assert caught.value.status == 409


def test_values_reach_providers_as_hex_kelvin_and_option_ids(home):
    provider = provider_of(home)
    sent = lambda: provider.calls[-1][2:]  # noqa: E731
    home.control("quarto", "color", "Vermelho")
    assert sent() == ("color", "#ff0000")
    home.control("quarto", "color", "#41DFD1")
    assert sent() == ("color", "#41dfd1")
    home.control("quarto", "color", "deep sky blue")
    assert sent() == ("color", "#00bfff")
    home.control("quarto", "white", "quente")
    assert sent() == ("white", 2200)
    home.control("quarto", "white", "4000")
    assert sent() == ("white", 4000)
    home.control("quarto", "brightness", "35")
    assert sent() == ("brightness", 35)
    home.control("ar", "temperature", "22,5")
    assert sent() == ("temperature", 22.5)
    home.control("ar", "mode", "seco")
    assert sent() == ("mode", "dry")
    home.control("ar", "mode", "turbo")
    assert sent() == ("mode", "turbo")


def test_control_answers_with_the_state_as_it_became(home):
    item = home.control("quarto", "color", "Turquesa")
    assert (item["on"], item["color"], item["colorName"], item["colorLabel"]) == (True, "#40e0d0", "turquoise", "Turquesa")
    item = home.control("quarto", "white", "suave")
    assert (item["color"], item["kelvin"]) == (None, 2700)
    item = home.control("quarto", "brightness", 40)
    assert item["brightness"] == 40 and summary(item) == "Lâmpada · Acesa · 40% · Branco 2700 K"
    item = home.control("ar", "temperature", 23)
    assert item["temperature"] == {"target": 23.0, "ambient": None, "min": 16, "max": 30}
    item = home.control("ar", "mode", "Frio")
    assert {m["id"]: m["current"] for m in item["modes"]} == {"ac.mode": "cool", "ac.fan": None}
    assert home.control("Abajur", "turn_off")["on"] is False


def test_toggle_reads_the_state_first(home):
    provider = provider_of(home)
    provider.state[f"{provider.id}:plug"] = State(on=True)
    home.control("Abajur", "toggle")
    assert provider.calls[-1] == ("control", f"{provider.id}:plug", "turn_off", None)


def test_bad_commands_never_reach_the_provider(home):
    provider = provider_of(home)
    for args, message in ((("Abajur", "brightness", 50), "não tem brilho"), (("quarto", "brightness", 0), "1 a 100"),
                          (("quarto", "color", "bege-escuro"), "cor desconhecida"), (("quarto", "color", "preto"), "cor desconhecida"),
                          (("quarto", "white", "lilás"), "tom de branco"), (("ar", "temperature", 31), "16 a 30"),
                          (("ar", "mode", "quente"), "modo desconhecido"), (("Abajur", "mode", "x"), "não tem modos"),
                          (("quarto", "voar"), "desconhecida"), (("Geladeira", "turn_on"), "Nenhum aparelho")):
        with pytest.raises(SmartHomeError, match=message) as caught:
            home.control(*args)
        assert caught.value.status in (400, 404)
    assert [c for c in provider.calls if c[0] in ("control", "states")] == []


def test_unreachable_device_is_marked(home):
    provider = provider_of(home)
    provider.unreachable.add(f"{provider.id}:lamp")
    with pytest.raises(SmartHomeError, match="não respondeu"):
        home.control("quarto", "turn_on")
    item = home.item(home.find("quarto"))
    assert item["reachable"] is False and summary(item) == "Lâmpada · Não responde"


def test_one_broken_provider_never_hides_the_others(home, kinds):
    other = home.add_provider("fake", {"name": "Escritório", "token": "t"})
    assert len(home.list()["devices"]) == 6
    other.fail = SmartHomeError("O Escritório não respondeu.")
    data = home.list()
    assert data["error"] == "O Escritório não respondeu."
    assert len(data["devices"]) == 6
    other.fail = RuntimeError("bug")
    data = home.list(fresh=True)
    assert data["error"] == "Escritório não respondeu como esperado." and len(data["devices"]) == 6
    assert home.control(f"{provider_of(home).id}:plug", "turn_on")["on"] is True


def test_hidden_devices_stay_out_of_the_list_but_are_found_by_name(home):
    provider = provider_of(home)
    provider._devices.append(Device(f"{provider.id}:pc", "Modo gamer", PLUG, provider.id, hidden=True))
    assert "Modo gamer" not in [d["name"] for d in home.list(fresh=True)["devices"]]
    assert home.find("modo gamer").hidden


def test_snapshot_keeps_what_each_provider_reports(home):
    provider = provider_of(home)
    provider.state[f"{provider.id}:lamp"] = State(on=True, brightness=70, white=2650)
    provider.state[f"{provider.id}:plug"] = State(on=True, online=False)
    provider.state[f"{provider.id}:air"] = State(on=True, target=24.0, modes={"ac.mode": "cool"})
    shot = home.snapshot([("id-velho", "Luz do quarto"), (f"{provider.id}:plug", "Abajur"), ("x", "ar")])
    assert shot == {
        f"{provider.id}:lamp": {"name": "Luz do quarto", "type": LIGHT, "on": True, "brightness": 70, "color": None,
                                "white": 2650, "temperature": None, "modes": {}},
        f"{provider.id}:air": {"name": "Ar condicionado da sala", "type": AIR_CONDITIONER, "on": True,
                               "brightness": None, "color": None, "white": None, "temperature": 24.0,
                               "modes": {"ac.mode": "cool"}},
    }
    assert provider.calls[-1][-1] is True


def test_providers_added_or_removed_in_one_process_show_in_the_other(path, kinds):
    window = SmartHome(path=path, kinds=kinds())
    service = SmartHome(path=path, kinds=kinds())
    assert not service.is_linked()
    added = window.add_provider("fake", {"name": "Casa", "token": "t"})
    assert service.is_linked() and service.find("Abajur").provider == added.id
    window.remove_provider(added.id)
    assert not service.is_linked() and service.providers() == []


def test_a_provider_that_changes_its_secret_is_saved_again(home, path, kinds):
    provider = provider_of(home)
    provider.rotate_token_on_call = True
    home.devices(fresh=True)
    assert json.loads(path.read_text())["providers"][0]["config"]["token"] == "segredo+"
    other = SmartHome(path=path, kinds=kinds())
    assert provider_of(other).token == "segredo+"


def test_a_provider_removed_elsewhere_is_not_brought_back(home, path, kinds):
    provider = provider_of(home)
    home.devices()
    SmartHome(path=path, kinds=kinds()).remove_provider(provider.id)
    provider.rotate_token_on_call = True
    provider.devices()
    home._persist(provider)
    assert json.loads(path.read_text()) == {"providers": []}


def test_unloadable_entries_survive_a_save(path, kinds):
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"providers": [{"kind": "gone", "config": {"id": "gone-1", "host": "x"}}]}))
    registry = SmartHome(path=path, kinds=kinds())
    registry.add_provider("fake", {"name": "Casa", "token": "t"})
    saved = json.loads(path.read_text())["providers"]
    assert saved[0] == {"kind": "gone", "config": {"id": "gone-1", "host": "x"}} and saved[1]["kind"] == "fake"


def test_reconnecting_keeps_the_provider_id(home):
    provider = provider_of(home)
    again = home.add_provider("fake", {"name": "Casa nova", "token": "novo"}, replacing=provider.id)
    assert again.id == provider.id and [p.name for p in home.providers()] == ["Casa nova"]


def test_light_phrases_are_understood_and_the_rest_is_not():
    assert parse("Acende a luz da sala") == ("turn_on", "luz da sala", None)
    assert parse("Desliga a luz da cozinha.") == ("turn_off", "luz da cozinha", None)
    assert parse("apaga todas as luzes") == ("turn_off", "todas as luzes", None)
    assert parse("deixa a luz do quarto em 30%") == ("brightness", "luz do quarto", "30")
    assert parse("põe o quarto no 70 por cento") == ("brightness", "quarto", "70")
    assert parse("coloca a luz da sala de azul") == ("color", "luz da sala", "azul")
    assert parse("abre a live do canal na Kick") is None
    assert parse("YouTube no Chrome") is None


def test_air_conditioner_phrases():
    assert parse("ar em 23 graus") == ("temperature", "ar", "23")
    assert parse("Coloca o ar em 22°") == ("temperature", "ar", "22")
    assert parse("muda a temperatura do ar para 24") == ("temperature", "ar", "24")
    assert parse("coloca o ar no seco") == ("mode", "ar", "seco")
    assert parse("liga o ar") == ("turn_on", "ar", None)


def test_color_phrases_take_the_whole_palette():
    assert parse("coloca a luz da sala de turquesa") == ("color", "luz da sala", "turquesa")
    assert parse("deixa a luz do PC de verde limão") == ("color", "luz do pc", "verde limao")
    assert parse("muda o quarto pra rosa-choque") == ("color", "quarto", "rosa-choque")
    assert parse("coloca a luz da sala de rosa") == ("color", "luz da sala", "rosa")


def test_phrases_control_devices_of_any_provider(home):
    provider = provider_of(home)
    provider._devices.append(lamp(provider.id, "Smart Lâmpada Wi Fi", "smart"))
    assert run(home, "apaga a luz do quarto")["reply"] == "Luz do quarto apagada"
    assert run(home, "deixa o quarto em 30%")["reply"] == "Luz do quarto em 30%"
    done = run(home, "acende as luzes")
    assert done["state"] == OPENED and done["opened"] == ["Luz do quarto", "Smart Lâmpada Wi Fi"]
    assert run(home, "liga o ar")["reply"] == "Ar condicionado da sala ligado"
    assert run(home, "deixa o ar em 22")["reply"] == "Ar condicionado da sala em 22 °C"
    assert run(home, "coloca o ar no seco")["reply"] == "Ar condicionado da sala: Seco"
    assert run(home, "coloca a luz do quarto de turquesa")["reply"] == "Luz do quarto em turquesa"
    assert run(home, "coloca o ar no youtube") is None
    assert run(home, "liga o Steam") is None
    actions = [c[2:] for c in provider.calls if c[0] == "control"]
    assert actions[-1] == ("color", "#40e0d0") and ("mode", "dry") in actions and ("temperature", 22.0) in actions


def test_phrases_without_providers_go_the_usual_way(path, kinds):
    assert run(SmartHome(path=path, kinds=kinds()), "apaga a luz da sala") is None


def test_a_provider_error_becomes_the_reply(home):
    provider_of(home).fail = SmartHomeError("A conexão caiu.")
    assert run(home, "apaga a luz da sala") == {"state": NOTHING, "reply": "A conexão caiu."}


def test_colors_alexa_knows_and_the_palette():
    assert len(colors.ALEXA) == 141 and len(colors.PALETTE) == 23
    assert colors.parse("Turquesa") == "turquoise" and colors.parse("verde limão") == "chartreuse"
    assert colors.parse("#41dfd1") == "turquoise" and colors.parse("#41dfd") is None
    for bad in ("preto", "black", "grey", "cor-de-burro-quando-foge", "", None, 3):
        assert colors.parse(bad) is None
    assert colors.nearest("#00ffff") == "cyan" and colors.nearest("#ff00ff") == "magenta"
    assert colors.hex_of("Vermelho") == "#ff0000" and colors.hex_of("#ABCDEF") == "#abcdef"
    assert colors.label("medium_turquoise") == "Turquesa" and colors.dot("red") == "#e53935"
    assert [colors.white_kelvin(v) for v in ("quente", "Neutra", "cool_white", 2700, "3100", "x")] == [
        2200, 4000, 7000, 2700, 3100, None]
    assert colors.white_for(2650) == "soft_white" and colors.white_label("soft_white") == "Branco suave"


def test_the_shared_registry_is_one_per_process():
    import mylinux.smarthome
    from mylinux.smarthome import registry

    assert mylinux.smarthome.shared() is registry.shared()
