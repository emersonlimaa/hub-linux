from __future__ import annotations

import json
import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mylinux.paths import CONFIG_DIR
from mylinux.phone.control import PACKAGE_NAME
from mylinux.phone.device import PhoneError

log = logging.getLogger("mylinux")

FILE = CONFIG_DIR / "phone" / "scripts.json"
MAX_STEPS = 100
MAX_NAME = 80
MAX_TEXT = 2000
MAX_INDEX = 50
MAX_ID = 40
SLUG_LENGTH = 32
PRIVATE_MODE = 0o600
MIN_WAIT_S = 0.1
MAX_WAIT_S = 60
DEFAULT_WAIT_S = 2
DEFAULT_WAIT_FOR_S = 15
FALLBACK_ID = "script"
VALID_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")

STEP_TITLES = {
    "open_app": "Abrir app",
    "tap": "Tocar",
    "type_text": "Digitar texto",
    "wait": "Esperar",
    "wait_for": "Esperar aparecer",
    "swipe": "Deslizar",
    "back": "Voltar",
    "home": "Tela inicial",
}
STEP_TYPES = tuple(STEP_TITLES)
WAIT_TYPES = ("wait", "wait_for")
TAP_TARGETS = {"text": "Texto na tela", "description": "Descrição (acessibilidade)", "resource_id": "Id do elemento"}
TARGET_PHRASES = {"text": "em", "description": "na descrição", "resource_id": "no id"}
DIRECTIONS = {"up": "para cima", "down": "para baixo", "left": "para a esquerda", "right": "para a direita"}


class ScriptError(PhoneError):
    pass


@dataclass
class Script:
    id: str
    name: str
    steps: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "steps": self.steps}


def seconds_text(seconds: float) -> str:
    return f"{seconds:g}".replace(".", ",") + " s"


def steps_text(count: int) -> str:
    return "1 passo" if count == 1 else f"{count} passos"


def _text(step: dict, key: str, what: str) -> str:
    value = step.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ScriptError(f"falta {what}")
    if len(value) > MAX_TEXT:
        raise ScriptError(f"{what} passa de {MAX_TEXT} letras")
    return value


def _seconds(value: object, low: float, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= MAX_WAIT_S:
        raise ScriptError(f"{what} vai de {seconds_text(low)} a {seconds_text(MAX_WAIT_S)}")
    return int(value) if float(value).is_integer() else value


def _open_app(step: dict) -> dict:
    package = step.get("package")
    if not isinstance(package, str) or not PACKAGE_NAME.match(package.strip()):
        raise ScriptError("falta o pacote do app, um nome como com.android.camera")
    return {"package": package.strip()}


def _tap(step: dict) -> dict:
    given = [key for key in TAP_TARGETS if isinstance(step.get(key), str) and step[key].strip()]
    if len(given) != 1:
        raise ScriptError("diga em que tocar: um texto, uma descrição ou um id (só um deles)")
    checked = {given[0]: _text(step, given[0], "o alvo do toque").strip()}
    index = step.get("index", 0)
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index <= MAX_INDEX:
        raise ScriptError(f"a posição (index) vai de 0 a {MAX_INDEX}")
    if index:
        checked["index"] = index
    return checked


def _type_text(step: dict) -> dict:
    return {"text": _text(step, "text", "o texto para digitar")}


def _wait(step: dict) -> dict:
    return {"seconds": _seconds(step.get("seconds"), MIN_WAIT_S, "a espera")}


def _wait_for(step: dict) -> dict:
    text = _text(step, "text", "o texto que deve aparecer").strip()
    return {"text": text, "timeout": _seconds(step.get("timeout", DEFAULT_WAIT_FOR_S), 1, "o tempo máximo")}


def _swipe(step: dict) -> dict:
    direction = step.get("direction")
    if direction not in DIRECTIONS:
        raise ScriptError(f"a direção do deslize é {', '.join(DIRECTIONS)}")
    return {"direction": direction}


def _no_fields(_step: dict) -> dict:
    return {}


STEP_CHECKS: dict[str, Callable[[dict], dict]] = {
    "open_app": _open_app,
    "tap": _tap,
    "type_text": _type_text,
    "wait": _wait,
    "wait_for": _wait_for,
    "swipe": _swipe,
    "back": _no_fields,
    "home": _no_fields,
}


def has_fields(kind: str) -> bool:
    return STEP_CHECKS[kind] is not _no_fields


def check_step(step: object) -> dict:
    if not isinstance(step, dict):
        raise ScriptError('cada passo é um objeto JSON com "type"')
    kind = step.get("type")
    if kind not in STEP_CHECKS:
        raise ScriptError(f"tipo de passo desconhecido: {kind!r} (use {', '.join(STEP_TYPES)})")
    return {"type": kind, **STEP_CHECKS[kind](step)}


def _name(data: dict) -> str:
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ScriptError("dê um nome ao roteiro")
    if len(name.strip()) > MAX_NAME:
        raise ScriptError(f"o nome passa de {MAX_NAME} letras")
    return name.strip()


def _steps(data: dict) -> list[dict]:
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ScriptError("o roteiro precisa de pelo menos um passo")
    if len(steps) > MAX_STEPS:
        raise ScriptError(f"um roteiro tem no máximo {MAX_STEPS} passos")
    checked = []
    for number, step in enumerate(steps, 1):
        try:
            checked.append(check_step(step))
        except ScriptError as exc:
            raise ScriptError(f"passo {number}: {exc}") from None
    return checked


def parse(data: object) -> Script:
    if not isinstance(data, dict):
        raise ScriptError('o roteiro é um objeto JSON com "name" e "steps"')
    script_id = data.get("id")
    valid_id = isinstance(script_id, str) and len(script_id) <= MAX_ID and VALID_ID.match(script_id)
    return Script(script_id if valid_id else "", _name(data), _steps(data))


def slug(name: str) -> str:
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower())[:SLUG_LENGTH].strip("-") or FALLBACK_ID


def new_id(name: str, scripts: list[Script]) -> str:
    taken = {script.id for script in scripts}
    base = slug(name)
    candidate, number = base, 2
    while candidate in taken:
        candidate, number = f"{base}-{number}", number + 1
    return candidate


def load() -> list[Script]:
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    entries = data.get("scripts") if isinstance(data, dict) else None
    scripts: list[Script] = []
    for entry in entries if isinstance(entries, list) else []:
        try:
            script = parse(entry)
        except ScriptError as exc:
            log.warning("roteiro do celular ignorado: %s", exc)
            continue
        if not script.id or find(scripts, script.id) is not None:
            script.id = new_id(script.name, scripts)
        scripts.append(script)
    return scripts


def save(scripts: list[Script]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = FILE.with_suffix(".tmp")
    data = {"scripts": [script.to_dict() for script in scripts]}
    temp.unlink(missing_ok=True)
    temp.touch(mode=PRIVATE_MODE)
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(FILE)


def find(scripts: list[Script], key: str) -> Script | None:
    return next((s for s in scripts if s.id == key), None) or next((s for s in scripts if s.id == slug(key)), None)


def put(script: Script) -> Script:
    checked = parse(script.to_dict())
    scripts = load()
    if not checked.id:
        checked.id = new_id(checked.name, scripts)
    index = next((i for i, s in enumerate(scripts) if s.id == checked.id), None)
    if index is None:
        scripts.append(checked)
    else:
        scripts[index] = checked
    save(scripts)
    return checked


def delete(script_id: str) -> Script | None:
    scripts = load()
    found = find(scripts, script_id)
    if found is not None:
        save([s for s in scripts if s.id != found.id])
    return found


def import_file(source: Path) -> Script:
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except OSError:
        raise ScriptError(f"não consegui ler {source}") from None
    except ValueError:
        raise ScriptError(f"{source} não é um JSON válido") from None
    script = parse(data)
    scripts = load()
    if not script.id or find(scripts, script.id) is not None:
        script.id = new_id(script.name, scripts)
    return put(script)


def export_file(script_id: str, target: Path) -> Script:
    script = find(load(), script_id)
    if script is None:
        raise ScriptError(f"o roteiro {script_id!r} não existe")
    try:
        target.write_text(json.dumps(script.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise ScriptError(f"não consegui gravar {target}: {exc.strerror or exc}") from None
    return script


def target_text(step: dict) -> str:
    key = next(k for k in TAP_TARGETS if k in step)
    order = f" (o {step['index'] + 1}º)" if step.get("index") else ""
    return f"{TARGET_PHRASES[key]} “{step[key]}”{order}"


def summary(step: dict) -> str:
    kind = step["type"]
    if kind == "open_app":
        return f"Abrir o app {step['package']}"
    if kind == "tap":
        return f"Tocar {target_text(step)}"
    if kind == "type_text":
        return f"Digitar “{step['text']}”"
    if kind == "wait":
        return f"Esperar {seconds_text(step['seconds'])}"
    if kind == "wait_for":
        return f"Esperar “{step['text']}” aparecer (até {seconds_text(step['timeout'])})"
    if kind == "swipe":
        return f"Deslizar {DIRECTIONS[step['direction']]}"
    return "Voltar" if kind == "back" else "Ir para a tela inicial"
