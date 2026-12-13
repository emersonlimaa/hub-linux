from __future__ import annotations

import subprocess
from pathlib import Path

from gi.repository import GLib

from mylinux.paths import executable

UNIT_NAME = "mylinux.service"
UNIT_DIR = Path(GLib.get_user_config_dir()) / "systemd" / "user"
ACTIVE = "active"
UNKNOWN = "unknown"
STATE_LABELS = {ACTIVE: "ativo", "inactive": "parado", "failed": "falhou", UNKNOWN: "desconhecido"}
STOPPED_TEXT = "serviço em segundo plano desligado"

UNIT = """[Unit]
Description=Serviço em segundo plano do MyLinux
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=simple
ExecStart={exec_start} watch
Restart=on-failure
RestartSec=3

[Install]
WantedBy=graphical-session.target
"""


def _systemctl(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, check=False)


def install() -> str:
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    (UNIT_DIR / UNIT_NAME).write_text(UNIT.format(exec_start=executable()), encoding="utf-8")
    _systemctl("daemon-reload")
    result = _systemctl("enable", UNIT_NAME)
    if result.returncode != 0:
        return f"unidade escrita, mas falhou ao ativar: {result.stderr.strip()}"
    _systemctl("restart", UNIT_NAME)
    return "serviço em segundo plano ligado"


def uninstall() -> str:
    _systemctl("disable", "--now", UNIT_NAME)
    (UNIT_DIR / UNIT_NAME).unlink(missing_ok=True)
    _systemctl("daemon-reload")
    return STOPPED_TEXT


def status() -> str:
    return _systemctl("is-active", UNIT_NAME).stdout.strip() or UNKNOWN


def is_running() -> bool:
    return status() == ACTIVE


def status_label() -> str:
    state = status()
    return STATE_LABELS.get(state, state)


def needed() -> bool:
    from mylinux.features import FEATURES

    return any(feature.load().needs_service() for feature in FEATURES)


def sync() -> str:
    if needed():
        return install()
    if (UNIT_DIR / UNIT_NAME).exists():
        return uninstall()
    return STOPPED_TEXT
