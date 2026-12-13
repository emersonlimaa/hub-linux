import subprocess

import pytest

from mylinux.phone import device, mirror

DEVICES = """List of devices attached
192.0.2.4:5555         device product:tv model:FireTV device:tv transport_id:3
SERIAL0001             device usb:1-1.2 product:phone model:Pixel_7 device:phone transport_id:1

"""
INSTALLED = "package:io.github.emersonlimaa.mylinux\n"
DEBUG_ONLY = "package:io.github.emersonlimaa.mylinux.debug\n"
DESK = "io.github.emersonlimaa.mylinux/io.github.emersonlimaa.mylinux.desk.DeskActivity"
LAUNCHER = "io.github.emersonlimaa.mylinux/io.github.emersonlimaa.mylinux.apps.LauncherActivity"


def test_chooses_the_usb_phone_never_a_network_device():
    devices = device.parse_devices(DEVICES)
    assert [d.serial for d in devices] == ["192.0.2.4:5555", "SERIAL0001"]
    chosen = device.choose(devices)
    assert chosen.serial == "SERIAL0001" and chosen.model == "Pixel 7"
    network_only = device.parse_devices("\n".join(DEVICES.splitlines()[:2]))
    with pytest.raises(device.PhoneError, match="nenhum celular no cabo"):
        device.choose(network_only)


def test_unauthorized_phone_asks_to_allow():
    devices = device.parse_devices("List of devices attached\nSERIAL0001 unauthorized usb:1-1.2 transport_id:1\n")
    with pytest.raises(device.PhoneError, match="Permitir"):
        device.choose(devices)


def test_sections_split_one_shell_output():
    found = device.sections("==a\r\n one \n\n==b\ntwo\nthree\n==empty\n")
    assert found == {"a": ["one"], "b": ["two", "three"], "empty": []}


def test_prepare_connects_the_cable_and_opens_the_desk():
    done = []

    def run(cmd, **_kwargs):
        done.append(cmd[3:])
        output = INSTALLED if cmd[3:6] == ["shell", "pm", "list"] else ""
        return subprocess.CompletedProcess(cmd, 0, output, "")

    assert mirror.prepare("SERIAL", run=run) == []
    assert done[0] == ["reverse", "tcp:47380", "tcp:47380"]
    assert done[-1] == ["shell", "am", "start", "-n", DESK]


def test_the_debug_build_counts_as_the_app():
    def run(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 0, DEBUG_ONLY if cmd[3:6] == ["shell", "pm", "list"] else "", "")

    assert device.installed_package("SERIAL", run=run) == "io.github.emersonlimaa.mylinux.debug"
    both = "package:io.github.emersonlimaa.mylinux.debug\npackage:io.github.emersonlimaa.mylinux\n"
    assert device.installed_package("SERIAL", run=lambda cmd, **_k: subprocess.CompletedProcess(cmd, 0, both, "")) \
        == "io.github.emersonlimaa.mylinux"
    assert device.component("io.github.emersonlimaa.mylinux.debug", mirror.DESK_ACTIVITY) == \
        "io.github.emersonlimaa.mylinux.debug/io.github.emersonlimaa.mylinux.desk.DeskActivity"


def test_without_the_app_it_warns_and_skips_the_desk():
    def run(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 0, "", "")

    alerts = mirror.prepare("SERIAL", run=run)
    assert any("não está instalado" in a for a in alerts)


def test_mirror_on_a_virtual_display():
    cmd = mirror.mirror_command("SERIAL0001")
    assert cmd[:3] == ["scrcpy", "-s", "SERIAL0001"] and "--new-display" in cmd and "--turn-screen-off" not in cmd


def test_reads_the_virtual_display_id():
    assert mirror.new_display("[server] INFO: New display: 1080x2400/480 (id=9)") == 9
    assert mirror.new_display("[server] INFO: Device: [vendor] Pixel 7 (Android 14)") is None


def test_the_new_display_gets_the_app_launcher():
    done = []

    def run(cmd, **_kwargs):
        done.append(cmd[3:])
        output = INSTALLED if cmd[3:5] == ["shell", "pm"] else ""
        return subprocess.CompletedProcess(cmd, 0, output, "")

    class Process:
        stdout = iter(["INFO: Renderer: opengl\n", "[server] INFO: New display: 1080x2400/480 (id=9)\n",
                       "[server] INFO: New display: 1080x2400/480 (id=10)\n"])

        def wait(self):
            return 0

    assert mirror.mirror("SERIAL", run=run, popen=lambda *a, **k: Process()) == 0
    opened = [d for d in done if d[:2] == ["shell", "am"]]
    assert opened == [["shell", "am", "start", "--display", "9", "-n", LAUNCHER]]


def test_launch_runs_the_real_mirror(monkeypatch):
    monkeypatch.setattr(mirror, "prepare", lambda serial, run: [])
    called = []
    monkeypatch.setattr(mirror, "mirror", lambda serial, run: called.append(serial) or 0)
    run = lambda *a, **k: subprocess.CompletedProcess(a[0], 0, DEVICES, "")  # noqa: E731
    assert mirror.launch(run=run, which=lambda name: "/usr/bin/" + name) == 0 and called == ["SERIAL0001"]


def test_launch_without_tools_says_what_is_missing():
    with pytest.raises(device.PhoneError, match="adb"):
        mirror.launch(which=lambda name: None)
