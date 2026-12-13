from __future__ import annotations

import re
import shutil
import subprocess
import sys

from mylinux.phone.device import PhoneError, adb, component, installed_package, usb_device
from mylinux.remote.config import PORT

DESK_ACTIVITY = "desk.DeskActivity"
LAUNCHER_ACTIVITY = "apps.LauncherActivity"
WINDOW_TITLE = "Celular"
NEW_DISPLAY = re.compile(r"New display: \S+ \(id=(\d+)\)")


def prepare(serial: str, run=subprocess.run) -> list[str]:
    alerts = []
    if adb(serial, "reverse", f"tcp:{PORT}", f"tcp:{PORT}", run=run).returncode != 0:
        alerts.append("não deu para ligar o MyLinux pelo cabo (o app do celular usa o Wi-Fi)")
    package = installed_package(serial, run)
    if package is None:
        alerts.append("o app MyLinux não está instalado no celular: sem o modo Mesa")
        return alerts
    if adb(serial, "shell", "am", "start", "-n", component(package, DESK_ACTIVITY), run=run).returncode != 0:
        alerts.append("o modo Mesa não abriu no celular")
    return alerts


def mirror_command(serial: str) -> list[str]:
    return ["scrcpy", "-s", serial, "--new-display", "--window-title", WINDOW_TITLE, "--stay-awake"]


def new_display(line: str) -> int | None:
    match = NEW_DISPLAY.search(line)
    return int(match[1]) if match else None


def mirror(serial: str, run=subprocess.run, popen=subprocess.Popen) -> int:
    package = installed_package(serial, run)
    process = popen(mirror_command(serial), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    opened = False
    for line in process.stdout:
        sys.stdout.write(line)
        display = new_display(line)
        if package is not None and not opened and display is not None:
            opened = True
            adb(serial, "shell", "am", "start", "--display", str(display), "-n",
                component(package, LAUNCHER_ACTIVITY), run=run)
    return process.wait()


def launch(with_mirror: bool = True, run=subprocess.run, which=shutil.which) -> int:
    if not which("adb"):
        raise PhoneError("o adb não está instalado")
    device = usb_device(run)
    for alert in prepare(device.serial, run):
        print(f"aviso: {alert}")
    if not with_mirror:
        print(f"{device.model or device.serial}: Mesa aberta e MyLinux no cabo")
        return 0
    if not which("scrcpy"):
        raise PhoneError("o scrcpy não está instalado (sudo apt install scrcpy)")
    return mirror(device.serial, run)
