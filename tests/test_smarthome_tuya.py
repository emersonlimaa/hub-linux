import sys
import types

import pytest

from mylinux.smarthome.providers.base import BRIGHTNESS, COLOR, LIGHT, PLUG, TOGGLE, TURN_ON, WHITE, SmartHomeError
from mylinux.smarthome.providers.tuya import INSTALL_HINT, Tuya

UNREACHABLE = {"Error": "Network Error: Device Unreachable", "Err": "905", "Payload": None}
BULB_B_WHITE = {"20": True, "21": "white", "22": 1000, "23": 0, "24": "000003e803e8"}


class Board:
    def __init__(self, dps: dict) -> None:
        self.dps = dps
        self.offline = False
        self.failing = ""
        self.built: list[tuple] = []
        self.commands: list[tuple] = []

    def answer(self, name: str, args: tuple) -> object:
        self.commands.append((name, *args))
        if self.offline or name == self.failing:
            return dict(UNREACHABLE)
        return {"dps": dict(self.dps)} if name == "status" else None

    def module(self) -> types.ModuleType:
        board = self

        class FakeDevice:
            family = "device"

            def __init__(self, dev_id, address=None, local_key="", version=3.1, **options):
                board.built.append((self.family, dev_id, address, local_key, version, options))

            def __getattr__(self, name):
                return lambda *args: board.answer(name, args)

        module = types.ModuleType("tinytuya")
        module.BulbDevice = type("BulbDevice", (FakeDevice,), {"family": "bulb"})
        module.OutletDevice = type("OutletDevice", (FakeDevice,), {"family": "outlet"})
        return module


@pytest.fixture
def board(monkeypatch):
    fake = Board(dict(BULB_B_WHITE))
    monkeypatch.setitem(sys.modules, "tinytuya", fake.module())
    return fake


def values_for(**changes):
    return {"name": "Luz da sala", "device_id": "abc123", "host": "192.0.2.20", "local_key": "secret-key",
            "version": "3.3", "kind": "light", **changes}


def commands_after_status(board):
    return [command for command in board.commands if command[0] != "status"]


def test_create_explains_how_to_install_tinytuya(monkeypatch):
    monkeypatch.setitem(sys.modules, "tinytuya", None)
    with pytest.raises(SmartHomeError) as error:
        Tuya.create("tuya", values_for())
    assert error.value.message == INSTALL_HINT


def test_create_detects_the_bulb_features(board):
    provider = Tuya.create("tuya", values_for())
    assert board.built == [("bulb", "abc123", "192.0.2.20", "secret-key", 3.3,
                            {"connection_timeout": 5.0, "connection_retry_limit": 1})]
    device = provider.devices()[0]
    assert (device.id, device.name, device.kind, device.provider) == ("tuya:abc123", "Luz da sala", LIGHT, "tuya")
    assert (device.brightness, device.color, device.white) == (True, True, True)


def test_create_finds_a_white_only_bulb(board):
    board.dps = {"1": True, "2": "white", "3": 140, "4": 255}
    device = Tuya.create("tuya", values_for(version="3.5")).devices()[0]
    assert (device.brightness, device.color, device.white) == (True, False, True)
    assert board.built[0][4] == 3.5


def test_create_fails_when_the_device_does_not_answer(board):
    board.offline = True
    with pytest.raises(SmartHomeError) as error:
        Tuya.create("tuya", values_for())
    assert error.value.message.startswith("Sem resposta de Luz da sala.")


def test_create_validates_choices_before_contacting_the_device(board):
    with pytest.raises(SmartHomeError) as error:
        Tuya.create("tuya", values_for(version="3.1"))
    assert error.value.status == 400
    assert board.built == []


def test_config_round_trips_with_the_detected_features(board):
    provider = Tuya.create("tuya", values_for())
    config = provider.to_config()
    assert config["features"] == ["brightness", "color", "white"]
    assert "kind" not in config
    copy = Tuya.from_config(config)
    assert (copy.id, copy.name, copy.settings) == ("tuya", "Luz da sala", provider.settings)


@pytest.mark.parametrize(("dps", "on", "brightness", "color", "white"), [
    (BULB_B_WHITE, True, 100, None, 2200),
    ({"20": False, "21": "colour", "22": 10, "23": 0, "24": "000003e803e8"}, False, 100, "#ff0000", None),
    ({"1": True, "2": "white", "3": 140, "4": 255}, True, 50, None, 6500),
    ({"1": True, "2": "colour", "3": 255, "4": 0, "5": "00ff000078ff80"}, True, 50, "#00ff00", None),
])
def test_states_read_both_bulb_layouts(board, dps, on, brightness, color, white):
    provider = Tuya.create("tuya", values_for())
    board.dps = dps
    state = provider.states(provider.devices(), fresh=True)["tuya:abc123"]
    assert (state.on, state.brightness, state.color, state.white) == (on, brightness, color, white)


def test_an_offline_device_is_reported_and_reconnected_later(board):
    provider = Tuya.create("tuya", values_for())
    devices = provider.devices()
    board.offline = True
    assert provider.states(devices, fresh=True)["tuya:abc123"].online is False
    board.offline = False
    assert provider.states(devices, fresh=True)["tuya:abc123"].online is True
    assert len(board.built) == 2


@pytest.mark.parametrize(("action", "value", "commands"), [
    (TURN_ON, None, [("turn_on",)]),
    (BRIGHTNESS, 30, [("turn_on",), ("set_brightness_percentage", 30)]),
    (BRIGHTNESS, 0, [("turn_off",)]),
    (COLOR, "#00ff00", [("turn_on",), ("set_colour", 0, 255, 0)]),
    (WHITE, 4350, [("turn_on",), ("set_mode", "white"), ("set_colourtemp_percentage", 50)]),
    (TOGGLE, None, [("turn_off",)]),
])
def test_control_runs_the_bulb_commands(board, action, value, commands):
    provider = Tuya.create("tuya", values_for())
    provider.control(provider.devices()[0], action, value)
    assert commands_after_status(board) == commands


def test_control_reports_a_failed_command(board):
    provider = Tuya.create("tuya", values_for())
    board.failing = "set_colour"
    with pytest.raises(SmartHomeError) as error:
        provider.control(provider.devices()[0], COLOR, "#0000ff")
    assert error.value.message.startswith("Sem resposta de Luz da sala.")


def test_plugs_only_switch(board):
    board.dps = {"1": False, "9": 0}
    provider = Tuya.create("tuya", values_for(name="Tomada", kind="plug"))
    device = provider.devices()[0]
    assert (device.kind, device.brightness, device.color, device.white) == (PLUG, False, False, False)
    assert board.built[0][0] == "outlet"
    assert provider.states([device])["tuya:abc123"].on is False
    provider.control(device, TOGGLE)
    assert commands_after_status(board) == [("turn_on",)]
    with pytest.raises(SmartHomeError) as error:
        provider.control(device, BRIGHTNESS, 50)
    assert error.value.status == 400
