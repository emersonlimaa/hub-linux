import shutil
import subprocess
import threading

import pytest
from gi.repository import Gio, GLib

from mylinux import power
from mylinux.remote.api import Api, ApiError

pytestmark = pytest.mark.skipif(shutil.which("dbus-daemon") is None, reason="dbus-daemon not installed")

INTERFACE = """<node><interface name="org.gnome.SessionManager">
  <method name="Shutdown"/><method name="Reboot"/><method name="Suspend"/>
  <method name="CanShutdown"><arg type="u" direction="out"/></method>
  <method name="CanReboot"><arg type="u" direction="out"/></method>
  <method name="CanSuspend"><arg type="u" direction="out"/></method>
</interface></node>"""

CONFIG = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:dir={dir}</listen>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>"""

FLAGS = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION


@pytest.fixture
def bus(tmp_path):
    config = tmp_path / "bus.conf"
    config.write_text(CONFIG.format(dir=tmp_path))
    daemon = subprocess.Popen(
        ["dbus-daemon", f"--config-file={config}", "--nofork", "--nopidfile", "--print-address=1"],
        stdout=subprocess.PIPE, text=True,
    )
    address = daemon.stdout.readline().strip()
    client = Gio.DBusConnection.new_for_address_sync(address, FLAGS, None, None)
    yield address, client
    client.close_sync(None)
    daemon.terminate()
    daemon.wait(5)


class FakeSession:
    def __init__(self, address: str, can: dict[str, int], refuse_reboot: bool = False) -> None:
        self.can = can
        self.refuse_reboot = refuse_reboot
        self.calls: list[str] = []
        self.pending: list[Gio.DBusMethodInvocation] = []
        ready = threading.Event()
        self._thread = threading.Thread(target=self._serve, args=(address, ready), daemon=True)
        self._thread.start()
        assert ready.wait(10), "the fake gnome-session did not start"

    def _serve(self, address: str, ready: threading.Event) -> None:
        context = GLib.MainContext.new()
        context.push_thread_default()
        self.loop = GLib.MainLoop.new(context, False)
        connection = Gio.DBusConnection.new_for_address_sync(address, FLAGS, None, None)
        info = Gio.DBusNodeInfo.new_for_xml(INTERFACE).interfaces[0]
        connection.register_object(power.PATH, info, self._method, None, None)
        connection.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "RequestName",
                             GLib.Variant("(su)", (power.DEST, 4)), None, Gio.DBusCallFlags.NONE, -1, None)
        ready.set()
        self.loop.run()
        for invocation in self.pending:
            invocation.return_value(None)
        connection.flush_sync(None)
        connection.close_sync(None)
        context.pop_thread_default()

    def _method(self, _connection, _sender, _path, _interface, method, _parameters, invocation) -> None:
        self.calls.append(method)
        if method.startswith("Can"):
            invocation.return_value(GLib.Variant("(u)", (self.can[method],)))
        elif method == "Reboot" and self.refuse_reboot:
            invocation.return_dbus_error("org.gnome.SessionManager.NotInRunning",
                                         "Reboot interface is only available during the Running phase")
        elif method == "Shutdown":
            self.pending.append(invocation)
        else:
            invocation.return_value(None)

    def stop(self) -> None:
        self.loop.quit()
        self._thread.join(5)


@pytest.fixture
def gnome(bus):
    address, _client = bus
    fake = FakeSession(address, {"CanShutdown": 2, "CanReboot": 2, "CanSuspend": 3})
    yield fake
    fake.stop()


def test_tests_never_reach_the_real_session():
    with pytest.raises(AssertionError):
        power.Session().available()
    with pytest.raises(AssertionError):
        power.Session().run("turn_off")


def test_lists_what_gnome_allows(bus, gnome):
    _address, client = bus
    session = power.Session(bus=client)
    assert session.available() == ["turn_off", "restart", "suspend"]
    gnome.can["CanSuspend"] = 0
    assert session.available() == ["turn_off", "restart"]
    assert gnome.calls.count("CanShutdown") == 2


def test_runs_the_gnome_methods(bus, gnome):
    _address, client = bus
    session = power.Session(bus=client, run_timeout_ms=300)
    session.run("turn_off")
    session.run("suspend")
    assert gnome.calls == ["Shutdown", "Suspend"]


def test_gnome_refusal_comes_back(bus):
    address, client = bus
    fake = FakeSession(address, {"CanShutdown": 3, "CanReboot": 3, "CanSuspend": 3}, refuse_reboot=True)
    try:
        with pytest.raises(power.PowerError) as refused:
            power.Session(bus=client).run("restart")
        assert str(refused.value) == "Reboot interface is only available during the Running phase"
    finally:
        fake.stop()


def test_without_gnome_session(bus):
    _address, client = bus
    session = power.Session(bus=client)
    with pytest.raises(power.PowerError):
        session.available()
    with pytest.raises(power.PowerError):
        session.run("turn_off")


class FakePower:
    def __init__(self, allowed=("turn_off", "restart", "suspend"), broken=False, refuse=False):
        self.allowed = list(allowed)
        self.broken = broken
        self.refuse = refuse
        self.ran: list[str] = []
        self.asked = 0

    def available(self):
        self.asked += 1
        if self.broken:
            raise power.PowerError("no GNOME session")
        return self.allowed

    def run(self, action):
        if self.refuse:
            raise power.PowerError("Logout has been locked down")
        self.ran.append(action)


def api_with(fake, later=None):
    scheduled = []
    api = Api(power=fake, later=later or (lambda seconds, fn: scheduled.append((seconds, fn))))
    return api, scheduled


def test_api_needs_confirmation_and_a_known_action():
    fake = FakePower()
    api, _ = api_with(fake)
    with pytest.raises(ApiError) as unconfirmed:
        api.power("turn_off", {})
    assert unconfirmed.value.status == 400
    with pytest.raises(ApiError):
        api.power("turn_off", {"confirmed": "yes"})
    with pytest.raises(ApiError) as unknown:
        api.power("hibernate", {"confirmed": True})
    assert unknown.value.status == 404
    assert fake.ran == []


def test_api_shuts_down_and_says_how_long():
    fake = FakePower()
    api, scheduled = api_with(fake)
    out = api.power("turn_off", {"confirmed": True})
    assert fake.ran == ["turn_off"] and scheduled == []
    assert out["action"] == "turn_off" and "1 minuto" in out["message"]
    assert "reinicia" in api.power("restart", {"confirmed": True})["message"]


def test_api_suspends_after_answering():
    fake = FakePower()
    api, scheduled = api_with(fake)
    out = api.power("suspend", {"confirmed": True})
    assert out["action"] == "suspend"
    assert fake.ran == []
    [(seconds, run)] = scheduled
    assert seconds > 0
    run()
    assert fake.ran == ["suspend"]


def test_api_refuses_what_gnome_does_not_allow():
    api, _ = api_with(FakePower(allowed=["suspend"]))
    with pytest.raises(ApiError) as refused:
        api.power("turn_off", {"confirmed": True})
    assert refused.value.status == 409

    api, _ = api_with(FakePower(broken=True))
    with pytest.raises(ApiError) as missing:
        api.power("turn_off", {"confirmed": True})
    assert missing.value.status == 503

    api, _ = api_with(FakePower(refuse=True))
    with pytest.raises(ApiError) as locked:
        api.power("restart", {"confirmed": True})
    assert locked.value.status == 409 and "Logout has been locked down" in str(locked.value)


def test_state_lists_power_once_in_a_while(monkeypatch):
    fake = FakePower(allowed=["turn_off", "suspend"])
    api, _ = api_with(fake)
    assert api.power_actions() == ["turn_off", "suspend"]
    assert api.power_actions() == ["turn_off", "suspend"]
    assert fake.asked == 1
    assert Api(power=FakePower(broken=True)).power_actions() == []
