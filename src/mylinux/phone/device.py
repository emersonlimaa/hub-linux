from __future__ import annotations

import subprocess
from dataclasses import dataclass

NAMESPACE = "io.github.emersonlimaa.mylinux"
PACKAGES = (NAMESPACE, f"{NAMESPACE}.debug")
READY = "device"
UNAUTHORIZED = "unauthorized"
SECTION_MARK = "=="


class PhoneError(Exception):
    pass


@dataclass(frozen=True)
class Device:
    serial: str
    state: str
    model: str = ""

    @property
    def on_usb(self) -> bool:
        return ":" not in self.serial


def parse_devices(output: str) -> list[Device]:
    devices = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2 or parts[0].startswith("*"):
            continue
        model = next((p.split(":", 1)[1] for p in parts[2:] if p.startswith("model:")), "")
        devices.append(Device(parts[0], parts[1], model.replace("_", " ")))
    return devices


def choose(devices: list[Device]) -> Device:
    usb = [d for d in devices if d.on_usb]
    ready = [d for d in usb if d.state == READY]
    if ready:
        return ready[0]
    if any(d.state == UNAUTHORIZED for d in usb):
        raise PhoneError("o celular ainda não autorizou este PC: desbloqueie a tela e toque em Permitir")
    raise PhoneError("nenhum celular no cabo USB (com a depuração USB ligada)")


def usb_device(run=subprocess.run) -> Device:
    output = run(["adb", "devices", "-l"], capture_output=True, text=True, timeout=10).stdout
    return choose(parse_devices(output))


def adb(serial: str, *args: str, run=subprocess.run, timeout: int = 20) -> subprocess.CompletedProcess:
    return run(["adb", "-s", serial, *args], capture_output=True, text=True, timeout=timeout)


def package_in(lines: list[str]) -> str | None:
    found = {line.strip().removeprefix("package:") for line in lines}
    return next((package for package in PACKAGES if package in found), None)


def installed_package(serial: str, run=subprocess.run) -> str | None:
    listing = adb(serial, "shell", "pm", "list", "packages", NAMESPACE, run=run).stdout or ""
    return package_in(listing.splitlines())


def component(package: str, name: str) -> str:
    return f"{package}/{NAMESPACE}.{name}"


def sections(output: str) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    current = None
    for line in output.replace("\r", "").splitlines():
        if line.startswith(SECTION_MARK):
            current = line[len(SECTION_MARK):].strip()
            found[current] = []
        elif current is not None and line.strip():
            found[current].append(line.strip())
    return found
