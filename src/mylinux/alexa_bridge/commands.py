from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass

NAME_MAX = 32
SLUG_MAX = 30
MATTER_LEVEL_MAX = 254

PLUG = "plug"
DIMMER = "dimmer"

SOUND = "sound"
VOLUME = "volume"
MUSIC = "music"
ROUTINE = "routine"
APP = "app"
SITE = "site"
REQUEST = "request"
LOCK = "lock"
SUSPEND = "suspend"

SOUND_TYPES = (SOUND, VOLUME)

URL = "url"
TEXT = "text"


@dataclass(frozen=True)
class CommandType:
    label: str
    device: str
    momentary: bool
    target: str = ""
    icon: str = "system-run-symbolic"


TYPES: dict[str, CommandType] = {
    SOUND: CommandType("Mudo (fica sempre)", PLUG, False, icon="audio-volume-muted-symbolic"),
    VOLUME: CommandType("Volume em porcentagem", DIMMER, False, icon="audio-volume-medium-symbolic"),
    MUSIC: CommandType("Tocar e pausar a música", PLUG, False, icon="media-playback-start-symbolic"),
    ROUTINE: CommandType("Rotina do MyLinux", PLUG, False, ROUTINE, "media-playlist-repeat-symbolic"),
    APP: CommandType("Abrir um app", PLUG, True, APP, "application-x-executable-symbolic"),
    SITE: CommandType("Abrir um site", PLUG, True, URL, "web-browser-symbolic"),
    REQUEST: CommandType("Pedir ao PC", PLUG, True, TEXT, "system-run-symbolic"),
    LOCK: CommandType("Bloquear a tela", PLUG, True, icon="system-lock-screen-symbolic"),
    SUSPEND: CommandType("Suspender o PC", PLUG, True, icon="weather-clear-night-symbolic"),
}

ORDER = (ROUTINE, APP, SITE, REQUEST, VOLUME, MUSIC, LOCK, SUSPEND, SOUND)

ONE_TAP_EFFECT = {APP: "abre o app", SITE: "abre o site", REQUEST: "faz o pedido", LOCK: "bloqueia a tela",
                  SUSPEND: "suspende o PC"}


@dataclass(frozen=True)
class Command:
    id: str
    name: str
    type: str
    target: str = ""

    @property
    def info(self) -> CommandType:
        return TYPES[self.type]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data) -> Command | None:
        if not isinstance(data, dict):
            return None
        ident, name, kind = str(data.get("id") or ""), str(data.get("name") or "").strip(), str(data.get("type") or "")
        if not re.fullmatch(r"[a-z0-9-]{1,40}", ident) or not name or kind not in TYPES:
            return None
        target = str(data.get("target") or "")
        if TYPES[kind].target and not target:
            return None
        return cls(ident, name[:NAME_MAX], kind, target)


SOUND_COMMAND = Command(SOUND, "Som do PC", SOUND)


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-")[:SLUG_MAX] or "command"


def new_id(name: str, existing: list[Command]) -> str:
    used = {c.id for c in existing}
    base = slug(name)
    ident, n = base, 2
    while ident in used:
        ident, n = f"{base}-{n}", n + 1
    return ident


def name_problem(name: str, existing: list[Command], ignore: str = "", alexa_devices=()) -> str | None:
    name = name.strip()
    if not name:
        return "Dê um nome: é o que você vai falar para a Alexa."
    if len(name) > NAME_MAX:
        return f"Nome comprido demais para a Alexa (até {NAME_MAX} letras)."
    if any(fold(c.name) == fold(name) for c in existing if c.id != ignore):
        return "Já existe um comando com esse nome."
    if any(fold(a) == fold(name) for a in alexa_devices):
        return "A Alexa já tem um aparelho com esse nome."
    return None


def defaults(routines: list[tuple[str, str]]) -> list[Command]:
    commands = [SOUND_COMMAND, Command(VOLUME, "Volume do PC", VOLUME), Command(MUSIC, "Música do PC", MUSIC)]
    for ident, name in routines:
        if name_problem(name, commands) is None:
            commands.append(Command(new_id(name, commands), name[:NAME_MAX], ROUTINE, ident))
    return commands


def available_routines() -> list[tuple[str, str]]:
    try:
        from mylinux.routines import model

        return [(r.id, r.name) for r in model.load()]
    except Exception:
        return []


def parse(raw) -> list[Command] | None:
    if not isinstance(raw, list):
        return None
    commands, ids = [], set()
    for item in raw:
        command = Command.from_dict(item)
        if command is not None and command.id not in ids:
            commands.append(command)
            ids.add(command.id)
    if SOUND not in ids:
        commands.insert(0, SOUND_COMMAND)
    return commands


def phrases(command: Command) -> list[tuple[str, str]]:
    n = command.name
    if command.type == SOUND:
        return [(f"Alexa, desliga o {n}", "muta o PC"), (f"Alexa, liga o {n}", "volta o som")]
    if command.type == VOLUME:
        return [(f"Alexa, coloca o {n} em 30%", "volume em 30%"), (f"Alexa, aumenta o {n}", "mais alto")]
    if command.type == MUSIC:
        return [(f"Alexa, liga a {n}", "toca"), (f"Alexa, desliga a {n}", "pausa")]
    if command.type == ROUTINE:
        return [(f"Alexa, liga o {n}", "começa a rotina"), (f"Alexa, desliga o {n}", "volta o PC ao normal")]
    return [(f"Alexa, liga o {n}", ONE_TAP_EFFECT[command.type])]


def describe(command: Command, target_name: str = "") -> str:
    label = command.info.label
    target = target_name or command.target
    return f"{label}: {target}" if command.info.target and target else label


def level_to_percent(level: int) -> int:
    return max(0, min(100, round(int(level) * 100 / MATTER_LEVEL_MAX)))


def percent_to_level(percent: float) -> int:
    return max(1, min(MATTER_LEVEL_MAX, round(float(percent) * MATTER_LEVEL_MAX / 100)))
