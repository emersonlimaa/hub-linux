from __future__ import annotations

import json
import os
import secrets
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from mylinux.alexa_bridge.commands import (
    APP, NAME_MAX, ROUTINE, SOUND, TEXT, TYPES, URL, Command, available_routines, defaults, name_problem, new_id,
    parse,
)
from mylinux.paths import DATA_DIR

CONFIG_DIR = DATA_DIR / "alexa_bridge"
SETTINGS_FILE = CONFIG_DIR / "config.json"
MATTER_DIR = CONFIG_DIR / "matter"
PASSCODE_MAX = 99999998
DISCRIMINATOR_MAX = 4095
INVALID_PASSCODES = {int(str(d) * 8) for d in range(10)} | {12345678, 87654321}
MISSING_TARGET = {ROUTINE: "Escolha a rotina.", APP: "Escolha o app.", URL: "Escreva o endereço do site.",
                  TEXT: "Escreva o pedido."}


def new_passcode(draw=secrets.randbelow) -> int:
    while True:
        code = 1 + draw(PASSCODE_MAX)
        if code not in INVALID_PASSCODES:
            return code


@dataclass
class Settings:
    on: bool = False
    passcode: int = 0
    discriminator: int = 0
    serial: str = ""
    generation: int = 0
    commands: list | None = None

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        try:
            raw = json.loads((path or SETTINGS_FILE).read_text(encoding="utf-8"))
            return cls(
                on=raw.get("on") is True,
                passcode=int(raw.get("passcode") or 0),
                discriminator=int(raw.get("discriminator") or 0),
                serial=str(raw.get("serial") or ""),
                generation=int(raw.get("generation") or 0),
                commands=raw.get("commands") if isinstance(raw.get("commands"), list) else None,
            )
        except (OSError, ValueError, TypeError, AttributeError):
            return cls()

    def with_codes(self) -> Settings:
        if not self.passcode or self.passcode in INVALID_PASSCODES:
            self.passcode = new_passcode()
        if not 0 < self.discriminator <= DISCRIMINATOR_MAX:
            self.discriminator = 1 + secrets.randbelow(DISCRIMINATOR_MAX)
        if not self.serial:
            self.serial = f"mylinux-{secrets.token_hex(4)}"
        return self

    def save(self, path: Path | None = None) -> None:
        target = path or SETTINGS_FILE
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(asdict(self)), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)


def set_enabled(on: bool, path: Path | None = None) -> Settings:
    settings = Settings.load(path).with_codes()
    settings.on = on
    settings.save(path)
    return settings


def forget(path: Path | None = None, matter_dir: Path | None = None) -> Settings:
    settings = Settings.load(path)
    settings.passcode, settings.discriminator, settings.serial = 0, 0, ""
    settings.with_codes()
    settings.generation += 1
    settings.save(path)
    if not settings.on:
        shutil.rmtree(matter_dir or MATTER_DIR, ignore_errors=True)
    return settings


def commands(path: Path | None = None, routines=available_routines) -> list[Command]:
    settings = Settings.load(path)
    saved = parse(settings.commands)
    if saved is not None:
        return saved
    created = defaults(routines())
    settings.commands = [c.to_dict() for c in created]
    settings.save(path)
    return created


def save_commands(items: list[Command], path: Path | None = None) -> None:
    settings = Settings.load(path)
    settings.commands = [c.to_dict() for c in items]
    settings.save(path)


def _target_for(kind: str, target: str) -> str:
    target = target.strip()
    needs = TYPES[kind].target
    if needs and not target:
        raise ValueError(MISSING_TARGET[needs])
    if needs == URL and "://" not in target:
        target = f"https://{target}"
    return target


def add(name: str, kind: str, target: str = "", path: Path | None = None, alexa_devices=()) -> Command:
    if kind not in TYPES:
        raise ValueError(f"tipo desconhecido: {kind}")
    existing = commands(path)
    problem = name_problem(name, existing, alexa_devices=alexa_devices)
    if problem:
        raise ValueError(problem)
    command = Command(new_id(name, existing), name.strip()[:NAME_MAX], kind, _target_for(kind, target))
    save_commands([*existing, command], path)
    return command


def remove(command_id: str, path: Path | None = None) -> bool:
    if command_id == SOUND:
        return False
    existing = commands(path)
    kept = [c for c in existing if c.id != command_id]
    if len(kept) == len(existing):
        return False
    save_commands(kept, path)
    return True
