from __future__ import annotations

import json
import re
import subprocess
import time
from dataclasses import dataclass

from mylinux.paths import CONFIG_DIR

FILE = CONFIG_DIR / "status.json"
VERSION = 1

KNOWN = (
    ("mylinux.service", False),
    ("jellyfin.service", False),
    ("jellyfin.service", True),
    ("ollama.service", False),
    ("ollama.service", True),
    ("syncthing.service", False),
    ("docker.service", True),
    ("tailscaled.service", True),
    ("ssh.service", True),
)

PROPERTIES = "Id,Description,LoadState,ActiveState,SubState,ActiveEnterTimestamp,UnitFileState"
URL = re.compile(r"https?://[^\s)]+")
ACTIONS = ("start", "stop", "restart")

ON = "on"
STOPPED = "stopped"
FAILED = "failed"
STARTING = "starting"
STOPPING = "stopping"
MISSING = "missing"
STATE_LABELS = {
    ON: "Ligado",
    STOPPED: "Parado",
    FAILED: "Falhou",
    STARTING: "Ligando…",
    STOPPING: "Desligando…",
    MISSING: "Não existe mais neste PC",
}
STATE_BY_ACTIVE = {"active": ON, "reloading": ON, "failed": FAILED, "activating": STARTING, "deactivating": STOPPING}


@dataclass(frozen=True)
class Watched:
    unit: str
    system: bool = False


@dataclass
class Service:
    unit: str
    system: bool
    description: str = ""
    load: str = ""
    active: str = ""
    sub: str = ""
    since: float | None = None
    enabled: str = ""

    @property
    def exists(self) -> bool:
        return self.load == "loaded"

    @property
    def name(self) -> str:
        text = URL.sub("", self.description).strip() or self.unit.removesuffix(".service")
        cuts = (text.find(":"), text.find(" — "), text.find(" - "), text.find(" ("))
        cut = min((i for i in cuts if i > 0), default=len(text))
        return text[:cut].strip()

    @property
    def detail(self) -> str:
        text = URL.sub("", self.description).strip()
        rest = text[len(self.name):].strip(" :—-()")
        return re.sub(r"\(\s*\)", "", rest).strip()

    @property
    def url(self) -> str | None:
        match = URL.search(self.description)
        return match.group(0).rstrip(".,") if match else None

    @property
    def state(self) -> str:
        if not self.exists:
            return MISSING
        return STATE_BY_ACTIVE.get(self.active, STOPPED)

    @property
    def is_up(self) -> bool:
        return self.state in (ON, STARTING)

    @property
    def in_use(self) -> bool:
        return self.exists and (self.active == "active" or self.enabled == "enabled")


def load() -> list[Watched]:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        items = data["services"]
        return [Watched(str(i["unit"]), bool(i.get("system", False))) for i in items if i.get("unit")]
    except (OSError, ValueError, KeyError, TypeError):
        return defaults()


def save(watched: list[Watched]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    data = {"version": VERSION, "services": [{"unit": w.unit, "system": w.system} for w in watched]}
    FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def defaults() -> list[Watched]:
    candidates = [Watched(unit, system) for unit, system in KNOWN]
    in_use = {(s.unit, s.system) for s in read(candidates) if s.in_use}
    seen_units = set()
    chosen = []
    for watched in candidates:
        if (watched.unit, watched.system) in in_use and watched.unit not in seen_units:
            chosen.append(watched)
            seen_units.add(watched.unit)
    return chosen


def _unix_time(stamp: str) -> float | None:
    if stamp.startswith("@") and stamp[1:].isdigit() and int(stamp[1:]) > 0:
        return float(stamp[1:])
    return None


def _parse_block(block: str) -> dict[str, str]:
    properties = {}
    for line in block.splitlines():
        key, _, value = line.partition("=")
        properties[key.strip()] = value.strip()
    return properties


def parse_show(text: str, system: bool) -> list[Service]:
    services = []
    for block in re.split(r"\n\s*\n", text.strip()):
        properties = _parse_block(block)
        if not properties.get("Id"):
            continue
        services.append(Service(
            unit=properties["Id"],
            system=system,
            description=properties.get("Description", ""),
            load=properties.get("LoadState", ""),
            active=properties.get("ActiveState", ""),
            sub=properties.get("SubState", ""),
            since=_unix_time(properties.get("ActiveEnterTimestamp", "")),
            enabled=properties.get("UnitFileState", ""),
        ))
    return services


def _systemctl(system: bool) -> list[str]:
    return ["systemctl"] if system else ["systemctl", "--user"]


def _show(units: list[str], system: bool) -> str:
    try:
        return subprocess.run(
            [*_systemctl(system), "show", "--timestamp=unix", "-p", PROPERTIES, "--", *units],
            capture_output=True, text=True, timeout=10,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def read(watched: list[Watched]) -> list[Service]:
    by_key: dict[tuple[str, bool], Service] = {}
    for system in (False, True):
        units = [w.unit for w in watched if w.system == system]
        if not units:
            continue
        for unit, service in zip(units, parse_show(_show(units, system), system)):
            by_key[(unit, system)] = service
    return [by_key.get((w.unit, w.system)) or Service(unit=w.unit, system=w.system) for w in watched]


def act(service: Service, action: str) -> tuple[bool, str]:
    if action not in ACTIONS:
        raise ValueError(action)
    try:
        done = subprocess.run([*_systemctl(service.system), action, "--", service.unit],
                              capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return False, "demorou demais para responder"
    except OSError as exc:
        return False, str(exc)
    return done.returncode == 0, done.stderr.strip()


def journal(service: Service, lines: int = 60) -> str:
    command = ["journalctl", "-u", service.unit, "-n", str(lines), "--no-pager", "-o", "short"]
    if not service.system:
        command.insert(1, "--user")
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"Não deu para ler o registro: {exc}"
    return done.stdout.strip() or done.stderr.strip() or "O registro está vazio."


def available(system: bool) -> list[tuple[str, str]]:
    try:
        out = subprocess.run(
            [*_systemctl(system), "list-units", "--type=service", "--all", "--no-legend", "--plain", "--no-pager"],
            capture_output=True, text=True, timeout=15,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    found = []
    for line in out.splitlines():
        parts = line.split(None, 4)
        if len(parts) >= 4 and parts[0].endswith(".service") and parts[1] != "not-found":
            found.append((parts[0], parts[4] if len(parts) > 4 else ""))
    return sorted(set(found))


def since_text(since: float | None, now: float | None = None) -> str:
    if since is None:
        return ""
    seconds = max(0, int((now or time.time()) - since))
    if seconds < 60:
        return "agora"
    if seconds < 3600:
        return f"há {seconds // 60} min"
    if seconds < 86400:
        hours, minutes = divmod(seconds // 60, 60)
        return f"há {hours} h" + (f" {minutes} min" if hours < 6 and minutes else "")
    days = seconds // 86400
    return f"há {days} {'dia' if days == 1 else 'dias'}"
