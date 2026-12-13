from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass, field

from mylinux.paths import CONFIG_DIR

DIR = CONFIG_DIR / "remote"
CONFIG_FILE = DIR / "remote.json"
PORT = 47380
TOUCH_INTERVAL_S = 60


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def write_private(path, text: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)


@dataclass
class Device:
    id: str
    name: str
    token_hash: str
    paired_at: float = 0.0
    last_seen: float = 0.0


def _valid_port(value) -> int:
    return value if isinstance(value, int) and 1024 < value < 65536 else PORT


def _devices(raw: list) -> list[Device]:
    devices = []
    for item in raw or []:
        try:
            devices.append(Device(**{k: item[k] for k in Device.__dataclass_fields__ if k in item}))
        except TypeError:
            continue
    return devices


@dataclass
class RemoteConfig:
    enabled: bool = False
    port: int = PORT
    devices: list[Device] = field(default_factory=list)

    @classmethod
    def load(cls) -> "RemoteConfig":
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        return cls(
            enabled=bool(raw.get("enabled")),
            port=_valid_port(raw.get("port", PORT)),
            devices=_devices(raw.get("devices")),
        )

    def save(self) -> None:
        DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        temp = CONFIG_FILE.with_suffix(".tmp")
        write_private(temp, json.dumps(asdict(self), ensure_ascii=False, indent=2))
        os.replace(temp, CONFIG_FILE)

    def device_for(self, token: str) -> Device | None:
        digest = token_hash(token)
        return next((d for d in self.devices if d.token_hash == digest), None)

    def touch(self, device: Device) -> None:
        now = time.time()
        if now - device.last_seen > TOUCH_INTERVAL_S:
            device.last_seen = now
            self.save()
