import json

import pytest
from gi.repository import Gio, GLib

from mylinux.smarthome import panel
from mylinux.smarthome.providers.base import SmartHomeError


class FakeSmartHome:
    def __init__(self):
        self.requests = []
        self.on = True

    def is_linked(self):
        return True

    def list(self, fresh=False):
        self.requests.append(("list", fresh))
        return {"account": {"linked": True}, "devices": [{"id": "air", "name": "Ar", "on": self.on}], "error": None}

    def control(self, ident, action, value=None):
        self.requests.append((ident, action, value))
        if ident == "tv":
            raise SmartHomeError("TV não respondeu. Está sem energia ou fora do Wi-Fi?")
        if ident == "broken":
            raise RuntimeError("network down")
        self.on = action == "turn_on"
        return {"id": ident, "name": "Ar", "on": self.on}


def test_respond_lists_and_controls():
    home = FakeSmartHome()
    assert panel.respond(home, "List", (True,))["devices"][0]["id"] == "air"
    assert home.requests[-1] == ("list", True)
    assert panel.respond(home, "Control", ("air", "turn_off", ""))["item"]["on"] is False
    assert home.requests[-1] == ("air", "turn_off", None)
    assert panel.respond(home, "Control", ("air", "temperature", "23"))["item"]["id"] == "air"
    assert home.requests[-1] == ("air", "temperature", "23")


def test_errors_become_text():
    home = FakeSmartHome()
    assert panel.respond(home, "Control", ("tv", "turn_on", ""))["error"].startswith("TV não respondeu")
    assert panel.respond(home, "Control", ("broken", "turn_on", ""))["error"] == panel.UNAVAILABLE
    assert panel.respond(home, "Control", ("air", "explode", ""))["error"] == "ação desconhecida: explode"
    assert "error" in panel.respond(home, "Other", ())


def test_dbus_interface_is_valid():
    info = Gio.DBusNodeInfo.new_for_xml(panel.XML).interfaces[0]
    assert info.name == panel.BUS_NAME == "io.github.emersonlimaa.MyLinux.SmartHome"
    assert panel.OBJECT_PATH == "/io/github/emersonlimaa/MyLinux/SmartHome"
    assert {m.name for m in info.methods} == {"List", "Control"}
    assert [s.name for s in info.signals] == ["Changed"]
    assert [a.name for a in info.lookup_method("Control").in_args] == ["id", "action", "value"]
    assert [a.name for a in info.lookup_method("List").in_args] == ["fresh"]


def test_smarthome_module_on_the_bar():
    from mylinux.bar import model

    assert "smarthome" in model.MODULES
    assert model.DEFAULTS["smarthome"]["box"] == "right"


@pytest.fixture
def bus_address():
    bus = Gio.TestDBus.new(Gio.TestDBusFlags.NONE)
    bus.up()
    try:
        yield bus.get_bus_address()
    finally:
        bus.down()


def _connect(address):
    flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
    return Gio.DBusConnection.new_for_address_sync(address, flags, None, None)


def _wait(condition, seconds=5.0):
    context = GLib.MainContext.default()
    end = GLib.get_monotonic_time() + int(seconds * 1e6)
    while not condition() and GLib.get_monotonic_time() < end:
        context.iteration(False)
    assert condition()


def test_over_dbus_it_controls_and_tells_whoever_is_watching(bus_address):
    home = FakeSmartHome()
    server = _connect(bus_address)
    panel.SmartHomePanel(smarthome=home, module_enabled=lambda: True).start(server)
    client = _connect(bus_address)

    signals = []
    client.signal_subscribe(None, panel.BUS_NAME, "Changed", panel.OBJECT_PATH, None, Gio.DBusSignalFlags.NONE,
                            lambda *a: signals.append(json.loads(a[5].unpack()[0])))
    replies = []

    def call(method, arguments):
        client.call(server.get_unique_name(), panel.OBJECT_PATH, panel.BUS_NAME, method, arguments,
                    GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 5000, None,
                    lambda c, r: replies.append(json.loads(c.call_finish(r).unpack()[0])))

    call("List", GLib.Variant("(b)", (True,)))
    _wait(lambda: len(replies) == 1)
    assert replies[0]["devices"][0]["on"] is True

    call("Control", GLib.Variant("(sss)", ("air", "turn_off", "")))
    _wait(lambda: len(replies) == 2 and signals)
    assert replies[1]["item"]["on"] is False
    assert signals[-1]["devices"][0]["on"] is False

    call("Control", GLib.Variant("(sss)", ("tv", "turn_on", "")))
    _wait(lambda: len(replies) == 3)
    assert replies[2]["error"].startswith("TV não respondeu")
