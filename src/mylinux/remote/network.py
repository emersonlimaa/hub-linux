from __future__ import annotations

import ipaddress
import json
import subprocess
from pathlib import Path

VIRTUAL_INTERFACES = ("lo", "docker", "br-", "veth", "virbr", "lxcbr", "tailscale", "tun", "wg", "vmnet")
UFW_CONFIG = Path("/etc/ufw/ufw.conf")
FALLBACK_NETWORK = "192.168.0.0/16"


def _interfaces() -> list[tuple[str, ipaddress.IPv4Interface]]:
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, timeout=3).stdout
        data = json.loads(out or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []
    found = []
    for link in data:
        name = link.get("ifname", "")
        if name.startswith(VIRTUAL_INTERFACES):
            continue
        for info in link.get("addr_info", []):
            interface = ipaddress.IPv4Interface(f"{info['local']}/{info['prefixlen']}")
            if interface.ip.is_private:
                found.append((name, interface))
    return found


def lan_addresses() -> list[str]:
    return [str(interface.ip) for _name, interface in _interfaces()]


def firewall_enabled() -> bool:
    try:
        text = UFW_CONFIG.read_text(encoding="utf-8")
    except OSError:
        return False
    return any(line.strip().upper() == "ENABLED=YES" for line in text.splitlines())


def firewall_command(port: int) -> str:
    networks = sorted({str(interface.network) for _name, interface in _interfaces()}) or [FALLBACK_NETWORK]
    rules = [f"sudo ufw allow from {net} to any port {port} proto tcp comment 'MyLinux'" for net in networks]
    return " && ".join(rules)


def short_fingerprint(fingerprint_hex: str) -> str:
    head = fingerprint_hex[:16].upper()
    return " ".join(head[i : i + 4] for i in range(0, 16, 4))
