from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from mylinux.ask.agent import App, Context, fold, is_web_url
from mylinux.paths import DATA_DIR

log = logging.getLogger("mylinux")

DEFAULT_URL = "http://127.0.0.1:11434"
MODEL = "gemma4:e4b-it-qat"
SETTINGS_FILE = DATA_DIR / "ask" / "local_ai.json"
TIMEOUT_S = 90
START_WAIT_S = 20
OLLAMA_UNIT = "ollama.service"
NOT_RESPONDING = "A IA do PC (Ollama) não está respondendo."
START_HINT = " Ligue o Ollama: sudo systemctl start ollama (ou ollama serve num terminal)."
NOT_INSTALLED = ("A IA do PC usa o Ollama, que não está instalado neste PC (veja ollama.com). Até lá, escreva o "
                 "endereço do site (youtube.com) ou o nome do app.")
MAX_STEPS = 5
MAX_SEARCH = 300
KEEP_ALIVE = "2m"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}

MUTE = "mute"
UNMUTE = "unmute"
VOLUME = "volume"
MUSIC = "music"
ROUTINE = "routine"
STOP_ROUTINE = "stop_routine"
APP = "app"
SITE = "site"
SMARTHOME = "smarthome"
LOCK = "lock"
SUSPEND = "suspend"
SEARCH = "search"
TYPES = (MUTE, UNMUTE, VOLUME, MUSIC, ROUTINE, STOP_ROUTINE, APP, SITE, SMARTHOME, LOCK, SUSPEND, SEARCH)
PLAIN_TYPES = (MUTE, UNMUTE, STOP_ROUTINE, LOCK, SUSPEND)

PLAY = "play"
PAUSE = "pause"
NEXT = "next"
PREVIOUS = "previous"
MUSIC_WORDS = {"tocar": PLAY, "play": PLAY, "toca": PLAY, "continuar": PLAY, "pausar": PAUSE, "pausa": PAUSE,
               "pause": PAUSE, "parar": PAUSE, "proxima": NEXT, "next": NEXT, "pular": NEXT, "anterior": PREVIOUS,
               "voltar": PREVIOUS, "previous": PREVIOUS}

TURN_ON = "turn_on"
TURN_OFF = "turn_off"
BRIGHTNESS = "brightness"
ON_WORDS = {"ligar", "liga", "acender", "acende", "on", TURN_ON}
OFF_WORDS = {"desligar", "desliga", "apagar", "apaga", "off", TURN_OFF}
ALL_LIGHTS = "as luzes"
ALL_LIGHTS_WORDS = {"luzes", "as luzes", "todas", "todas as luzes", "lampadas", "as lampadas", "todas as lampadas"}

LOCAL = "local"
CLAUDE = "claude"
LOCAL_AND_CLAUDE = "local+claude"

SCHEMA = {
    "type": "object",
    "properties": {
        "actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": list(TYPES)},
                    "target": {"type": "string"},
                    "value": {"type": "string"},
                },
                "required": ["type", "target", "value"],
            },
        },
        "reply": {"type": "string"},
    },
    "required": ["actions", "reply"],
}

SYSTEM = """\
Você é a IA de um PC com Ubuntu e GNOME. A pessoa fala ou escreve um pedido e você diz o que o PC deve fazer. \
Você não faz nada: devolve os passos em JSON e o MyLinux confere e faz.

Passos (cada um com "type", "target" e "value"; deixe vazio o que o tipo não usa):
- mute: tira o som do PC. unmute: volta o som.
- volume: "value" é a porcentagem de 0 a 100 ("30"), ou "+10" e "-10" para aumentar ou abaixar um pouco.
- music: "value" é play, pause, next ou previous (vale para o player que estiver aberto).
- routine: "target" é o nome de uma rotina da lista. A rotina abre os apps, pastas e sites de um projeto de uma vez.
- stop_routine: encerra a rotina ativa e volta o PC ao normal.
- app: "target" é o nome do app exatamente como está na lista de apps.
- site: "target" é o endereço completo (https://...), só quando você tem certeza dele.
- smarthome: "target" é o nome de um aparelho da lista da Casa, ou "luzes" para todas as luzes; "value" é \
turn_on, turn_off ou um número (brilho em % na lâmpada, graus no ar-condicionado).
- lock: bloqueia a tela. suspend: suspende o PC.
- search: "target" é o que precisa ser achado na internet (canal, live, perfil ou página cujo endereço você não sabe).

Regras:
- Faça só o que foi pedido, um passo por coisa pedida, na ordem da frase.
- Nome de projeto ou modo que é uma rotina da lista ("abre o Trabalho", "modo gamer") é a rotina, não um app.
- Um app da lista é app, não site, a menos que a pessoa peça o site.
- Não invente endereço: canal, live ou perfil de que você não tem certeza é search. Site conhecido (YouTube, \
Gmail, Netflix...) é site, com o endereço oficial.
- Aparelho da Casa ou rotina que não está na lista não vira outro parecido: devolva "actions" vazia e diga que não \
achou.
- O pedido pode vir da voz, com palavras ouvidas errado. Palavra que soa quase igual a um nome da lista é esse nome \
("napadas" é lâmpadas, "endesque" é AnyDesk, "league" é liga). Corrija \
só pelo som; um aparelho que não existe continua não existindo.
- Se o pedido não é nada disso, devolva "actions" vazia e, em "reply", diga em uma frase o que você não sabe fazer.
- "reply": uma frase curta em português, sem emoji, dizendo o que vai fazer.

Exemplos:
"muta o pc" -> [{"type":"mute","target":"","value":""}]
"volume em 30" -> [{"type":"volume","target":"","value":"30"}]
"aumenta o som" -> [{"type":"volume","target":"","value":"+10"}]
"pula essa música" -> [{"type":"music","target":"","value":"next"}]
"abre o youtube" -> [{"type":"site","target":"https://www.youtube.com","value":""}]
"apaga a luz do quarto e pausa a música" -> [{"type":"smarthome","target":"Quarto","value":"turn_off"},\
{"type":"music","target":"","value":"pause"}]
"acha o canal de receitas da Ana no YouTube" -> [{"type":"search","target":"canal de receitas da Ana no YouTube",\
"value":""}]"""


class LocalAIError(Exception):
    pass


def normalize_url(url: object) -> str | None:
    if not isinstance(url, str):
        return None
    url = url.strip().rstrip("/")
    if url and "://" not in url:
        url = f"http://{url}"
    return url if is_web_url(url) else None


def is_local(url: str) -> bool:
    return (urlparse(url).hostname or "") in LOCAL_HOSTS


@dataclass
class Settings:
    on: bool = True
    model: str = MODEL
    search: bool = True
    url: str = DEFAULT_URL

    @classmethod
    def load(cls, path: Path | None = None) -> Settings:
        try:
            raw = json.loads((path or SETTINGS_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        model = raw.get("model")
        return cls(on=raw.get("on") is not False,
                   model=model if isinstance(model, str) and model.strip() else MODEL,
                   search=raw.get("search") is not False,
                   url=normalize_url(raw.get("url")) or DEFAULT_URL)

    def save(self, path: Path | None = None) -> None:
        target = path or SETTINGS_FILE
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(asdict(self)), encoding="utf-8")
        os.replace(tmp, target)


def update(path: Path | None = None, **changes) -> Settings:
    if "url" in changes:
        url = normalize_url(changes["url"])
        if url is None:
            raise ValueError("endereço inválido: use algo como http://127.0.0.1:11434")
        changes["url"] = url
    settings = Settings.load(path)
    for key, value in changes.items():
        setattr(settings, key, value)
    settings.save(path)
    return settings


@dataclass
class Catalog:
    apps: list[App] = field(default_factory=list)
    routines: list[tuple[str, str]] = field(default_factory=list)
    active: str | None = None
    smarthome: list[tuple[str, str]] = field(default_factory=list)
    sites: list[tuple[str, str]] = field(default_factory=list)


def saved_routines() -> tuple[list[tuple[str, str]], str | None]:
    from mylinux.routines import launch, model

    try:
        routines = [(r.id, r.name) for r in model.load()]
    except Exception:
        routines = []
    active = launch.read_active()
    return routines, (active or {}).get("routine")


def _smarthome_devices(smarthome, pc_names: set[str]) -> list[tuple[str, str]]:
    try:
        if smarthome is None or not smarthome.is_linked():
            return []
        from mylinux.smarthome.items import kind_label

        return [(d.name, kind_label(d.kind)) for d in smarthome.devices() if fold(d.name) not in pc_names]
    except Exception:
        log.debug("ia do pc: sem a lista da Casa", exc_info=True)
        return []


def bridge_commands() -> list:
    try:
        from mylinux.alexa_bridge import commands
        from mylinux.alexa_bridge.service import Settings as BridgeSettings

        return commands.parse(BridgeSettings.load().commands) or []
    except Exception:
        return []


def catalog(ctx: Context, smarthome=None, routines=saved_routines, bridge=bridge_commands) -> Catalog:
    routine_list, active = routines()
    pc_commands = bridge()
    return Catalog(apps=list(ctx.apps), routines=routine_list, active=active,
                   smarthome=_smarthome_devices(smarthome, {fold(c.name) for c in pc_commands}),
                   sites=[(c.name, c.target) for c in pc_commands if c.type == SITE])


def _bullets(lines: list[str], empty: str) -> str:
    return "\n".join(f"- {line}" for line in lines) or f"- {empty}"


def prompt(text: str, catalog: Catalog) -> str:
    active = next((name for ident, name in catalog.routines if ident == catalog.active), None)
    apps = ", ".join(sorted({a.name for a in catalog.apps}, key=fold)) or "(nenhum)"
    parts = [
        "Rotinas:\n" + _bullets([name for _ident, name in catalog.routines], "(nenhuma)"),
        f"Rotina ativa agora: {active or 'nenhuma'}",
        "Aparelhos da Casa:\n" + _bullets([f"{name} ({kind.lower()})" for name, kind in catalog.smarthome], "(nenhum)"),
        *(["Sites com nome:\n" + _bullets([f"{name}: {url}" for name, url in catalog.sites], "")] if catalog.sites else []),
        f"Apps instalados: {apps}",
        f"Pedido: {text}",
    ]
    return "\n\n".join(parts)


def _request(url: str, body: dict | None = None, timeout: float = TIMEOUT_S) -> dict:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def _refused(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, ConnectionRefusedError | FileNotFoundError) or "refused" in str(reason).lower()


def ollama_installed(which=shutil.which) -> bool:
    return which("ollama") is not None


def user_unit_exists(run=subprocess.run) -> bool:
    return run(["systemctl", "--user", "cat", OLLAMA_UNIT], capture_output=True, timeout=10).returncode == 0


def start_ollama(base_url: str = DEFAULT_URL, run=subprocess.run, request=None, clock=time.monotonic,
                 sleep=time.sleep) -> bool:
    request = request or _request
    try:
        if not user_unit_exists(run):
            return False
        run(["systemctl", "--user", "start", OLLAMA_UNIT], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return False
    deadline = clock() + START_WAIT_S
    while clock() < deadline:
        try:
            request(base_url + "/api/version", timeout=2)
            log.info("ia do pc: liguei o Ollama")
            return True
        except (OSError, ValueError):
            sleep(0.5)
    return False


def _http_error(exc: urllib.error.HTTPError, body: dict | None) -> LocalAIError:
    detail = ""
    try:
        detail = json.loads(exc.read().decode()).get("error", "")
    except (OSError, ValueError, AttributeError):
        pass
    if exc.code == 404 and "not found" in detail:
        model = (body or {}).get("model", "")
        return LocalAIError(f"O modelo {model} não está no Ollama (veja os modelos na página Pedir ao PC).")
    return LocalAIError(f"A IA do PC deu erro: {detail or exc.code}")


def _not_responding(local_and_stopped: bool, installed) -> LocalAIError:
    if not local_and_stopped:
        return LocalAIError(NOT_RESPONDING)
    if not installed():
        return LocalAIError(NOT_INSTALLED)
    return LocalAIError(NOT_RESPONDING + START_HINT)


def call(path: str, body: dict | None = None, timeout: float = TIMEOUT_S, request=None, start=None,
         base_url: str | None = None, installed=ollama_installed) -> dict:
    request = request or _request
    base = base_url or Settings.load().url
    start = start or (lambda: start_ollama(base))
    for attempt in (1, 2):
        try:
            return request(base + path, body, timeout=timeout)
        except urllib.error.HTTPError as exc:
            raise _http_error(exc, body) from None
        except TimeoutError:
            raise LocalAIError("A IA do PC demorou demais (pode estar ocupada com outro app). Peça de novo.") from None
        except (urllib.error.URLError, OSError) as exc:
            local_and_stopped = _refused(exc) and is_local(base)
            if attempt == 1 and local_and_stopped and start():
                continue
            raise _not_responding(local_and_stopped, installed) from None
        except ValueError:
            raise LocalAIError("A IA do PC respondeu algo que não é JSON.") from None
    raise LocalAIError(NOT_RESPONDING)


def models(caller=None) -> list[str]:
    data = (caller or call)("/api/tags", timeout=5)
    names = [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict)]
    return [n for n in names if n and "embed" not in n.lower()]


def is_loaded(model: str, caller=None) -> bool:
    try:
        data = (caller or call)("/api/ps", timeout=3)
    except Exception:
        return False
    loaded = data.get("models") if isinstance(data, dict) else None
    return any(isinstance(m, dict) and model in (m.get("name"), m.get("model")) for m in loaded or [])


def _chat_body(text: str, catalog: Catalog, model: str) -> dict:
    return {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt(text, catalog)}],
        "stream": False,
        "think": False,
        "format": SCHEMA,
        "options": {"temperature": 0},
    }


def _answer(data: object) -> dict:
    content = ((data.get("message") or {}).get("content") or "") if isinstance(data, dict) else ""
    try:
        answer = json.loads(content)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise LocalAIError("A IA do PC não respondeu no formato combinado.")
    return answer


def query(text: str, catalog: Catalog, model: str = MODEL, caller=None) -> tuple[list[dict], str]:
    caller = caller or call
    body = _chat_body(text, catalog, model)
    if not is_loaded(model, caller):
        body["keep_alive"] = KEEP_ALIVE
    started = time.monotonic()
    data = caller("/api/chat", body)
    answer = _answer(data)
    log.info("ia do pc: %s respondeu em %.1f s (%s tokens do pedido)", model, time.monotonic() - started,
             data.get("prompt_eval_count", "?"))
    actions = answer.get("actions")
    raw = [a for a in actions if isinstance(a, dict)] if isinstance(actions, list) else []
    return raw, str(answer.get("reply") or "").strip()


@dataclass(frozen=True)
class Step:
    type: str
    target: str = ""
    value: str = ""
    name: str = ""

    def text(self) -> str:
        return " ".join(p for p in (self.type, self.name or self.target, self.value) if p)


def _find(target: str, items: list[tuple[str, str]]) -> tuple[str, str] | None:
    if not target:
        return None
    wanted = fold(target)
    for ident, name in items:
        if target == ident or wanted == fold(name):
            return ident, name
    similar = [(i, n) for i, n in items if wanted in fold(n) or fold(n) in wanted]
    return similar[0] if len(similar) == 1 else None


def volume_level(value: str) -> str | None:
    text = fold(value).replace("%", "").replace("por cento", "").strip()
    if text in ("mais", "aumentar", "aumenta", "+"):
        return "+10"
    if text in ("menos", "abaixar", "abaixa", "diminuir", "diminui", "-"):
        return "-10"
    if m := re.fullmatch(r"([+-])\s*(\d{1,3})", text):
        return f"{m[1]}{min(100, int(m[2]))}"
    if m := re.fullmatch(r"(\d{1,3})", text):
        return str(min(100, int(m[1])))
    return None


def smarthome_value(value: str) -> str | None:
    text = fold(value).replace("%", "").replace("graus", "").replace("°", "").strip()
    if text in ON_WORDS:
        return TURN_ON
    if text in OFF_WORDS:
        return TURN_OFF
    if re.fullmatch(r"\d{1,3}", text):
        return text
    return None


def web_url(target: str) -> str | None:
    target = target.strip()
    has_scheme = re.match(r"^[a-z][a-z0-9+.-]*://", target, re.IGNORECASE)
    if not has_scheme and re.fullmatch(r"[\w.-]+\.[a-z]{2,}(/\S*)?", target, re.IGNORECASE):
        target = f"https://{target}"
    return target if is_web_url(target) else None


def _check_volume(kind: str, target: str, value: str, catalog: Catalog, text: str):
    level = volume_level(value or target)
    if level is None:
        return None, f"volume sem número: {value or target or '(vazio)'}"
    return Step(kind, value=level), None


def _check_music(kind: str, target: str, value: str, catalog: Catalog, text: str):
    action = MUSIC_WORDS.get(fold(value or target))
    if action is None:
        return None, f"música: não sei \"{value or target}\""
    return Step(kind, value=action), None


def _check_routine(kind: str, target: str, value: str, catalog: Catalog, text: str):
    found = _find(target, catalog.routines)
    if found is None:
        return None, f"não há rotina \"{target}\""
    return Step(kind, target=found[0], name=found[1]), None


def _check_app(kind: str, target: str, value: str, catalog: Catalog, text: str):
    found = _find(target.removesuffix(".desktop"), [(a.id, a.name) for a in catalog.apps]) or _find(target, catalog.routines)
    if found is None:
        return None, f"app não instalado: {target or '(vazio)'}"
    if found[0] in {ident for ident, _name in catalog.routines}:
        return Step(ROUTINE, target=found[0], name=found[1]), None
    return Step(kind, target=found[0], name=found[1]), None


def _check_site(kind: str, target: str, value: str, catalog: Catalog, text: str):
    named = _find(target, [(url, name) for name, url in catalog.sites])
    url = named[0] if named else web_url(target)
    if url is None:
        return None, f"endereço recusado: {target[:80] or '(vazio)'}"
    return Step(kind, target=url), None


def _check_smarthome(kind: str, target: str, value: str, catalog: Catalog, text: str):
    if fold(target) in ALL_LIGHTS_WORDS:
        found = (ALL_LIGHTS, ALL_LIGHTS)
    else:
        found = _find(target, [(name, name) for name, _kind in catalog.smarthome])
    if found is None:
        return None, f"a Casa não tem \"{target}\""
    action = smarthome_value(value)
    if action is None:
        return None, f"{found[1]}: não sei \"{value}\""
    return Step(kind, target=found[0], value=action, name=found[1]), None


def _check_search(kind: str, target: str, value: str, catalog: Catalog, text: str):
    return Step(kind, target=(target or text)[:MAX_SEARCH]), None


def _check_plain(kind: str, target: str, value: str, catalog: Catalog, text: str):
    return Step(kind), None


_CHECKS = {
    VOLUME: _check_volume,
    MUSIC: _check_music,
    ROUTINE: _check_routine,
    APP: _check_app,
    SITE: _check_site,
    SMARTHOME: _check_smarthome,
    SEARCH: _check_search,
    **{kind: _check_plain for kind in PLAIN_TYPES},
}


def _squeeze(value: object) -> str:
    return " ".join(str(value or "").split())


def validate(raw: list[dict], catalog: Catalog, text: str = "") -> tuple[list[Step], list[str]]:
    steps: list[Step] = []
    problems: list[str] = []
    for item in raw:
        kind = str(item.get("type") or "")
        check = _CHECKS.get(kind)
        if check is None:
            continue
        step, problem = check(kind, _squeeze(item.get("target")), _squeeze(item.get("value")), catalog, text)
        if problem:
            problems.append(problem)
        if step is not None and step not in steps:
            steps.append(step)
        if len(steps) >= MAX_STEPS:
            break
    return steps, problems
