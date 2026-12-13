from __future__ import annotations

import ipaddress
import json
import subprocess
import time
from dataclasses import dataclass, field

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

from mylinux.monitor.resources.core import sysinfo  # noqa: E402

APT_CHECK = "/usr/lib/update-notifier/apt-check"
UPDATES_EVERY_SECONDS = 30 * 60
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
SKIP_INTERFACES = ("lo", "docker", "br-", "veth", "lxcbr", "virbr", "vmnet", "tun")

CONNECTED = "connected"
LIMITED = "limited"
OFFLINE = "offline"
INTERNET_LABELS = {CONNECTED: "Conectado", LIMITED: "Limitado", OFFLINE: "Sem internet"}


@dataclass
class Machine:
    cpu: float = 0.0
    cpu_name: str = ""
    temperature: float | None = None
    memory_used: int = 0
    memory_total: int = 0
    disk_free: int = 0
    disk_total: int = 0
    uptime: float = 0.0
    internet: str = ""
    home: list[str] = field(default_factory=list)
    tailscale: list[str] = field(default_factory=list)
    updates: tuple[int, int] | None = None


def parse_addresses(text: str) -> tuple[list[str], list[str]]:
    try:
        interfaces = json.loads(text or "[]")
    except ValueError:
        return [], []
    home, tailscale = [], []
    for interface in interfaces:
        name = interface.get("ifname", "")
        for info in interface.get("addr_info", []):
            address = info.get("local")
            if not address:
                continue
            ip = ipaddress.ip_address(address)
            if ip in TAILSCALE or name.startswith("tailscale"):
                tailscale.append(address)
            elif ip.is_private and not name.startswith(SKIP_INTERFACES):
                home.append(address)
    return home, tailscale


def parse_apt_check(text: str) -> tuple[int, int] | None:
    last = text.strip().splitlines()[-1] if text.strip() else ""
    parts = last.split(";")
    if len(parts) == 2 and all(p.strip().isdigit() for p in parts):
        return int(parts[0]), int(parts[1])
    return None


def internet_state(connectivity: Gio.NetworkConnectivity) -> str:
    if connectivity == Gio.NetworkConnectivity.FULL:
        return CONNECTED
    if connectivity in (Gio.NetworkConnectivity.LIMITED, Gio.NetworkConnectivity.PORTAL):
        return LIMITED
    return OFFLINE


def cpu_name() -> str:
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as cpuinfo:
            for line in cpuinfo:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return ""


def read_addresses() -> tuple[list[str], list[str]]:
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr", "show"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return [], []
    return parse_addresses(out)


class Reader:
    def __init__(self) -> None:
        self._cpu = sysinfo.CpuMonitor()
        self._cpu.sample()
        self._updates: tuple[int, int] | None = None
        self._updates_at = 0.0

    def read(self, with_updates: bool = True) -> Machine:
        machine = Machine()
        machine.cpu = self._cpu.sample().total
        machine.cpu_name = cpu_name()
        machine.temperature = sysinfo.cpu_temperature()
        memory = sysinfo.memory()
        machine.memory_used, machine.memory_total = memory.used, memory.total
        disk = sysinfo.root_disk()
        if disk is not None:
            machine.disk_free, machine.disk_total = disk.free, disk.total
        machine.uptime = sysinfo.uptime_seconds()
        machine.internet = internet_state(Gio.NetworkMonitor.get_default().get_connectivity())
        machine.home, machine.tailscale = read_addresses()
        if with_updates:
            machine.updates = self.updates()
        return machine

    def updates(self) -> tuple[int, int] | None:
        if self._updates_at and time.monotonic() - self._updates_at <= UPDATES_EVERY_SECONDS:
            return self._updates
        self._updates_at = time.monotonic()
        try:
            done = subprocess.run([APT_CHECK], capture_output=True, text=True, timeout=60)
            self._updates = parse_apt_check(done.stderr)
        except (OSError, subprocess.TimeoutExpired):
            self._updates = None
        return self._updates
