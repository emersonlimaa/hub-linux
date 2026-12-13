from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from mylinux.claude.resume import claude_binary, claude_path
from mylinux.paths import DATA_DIR

MODEL = "haiku"
TIMEOUT_S = 150
MAX_ACTIONS = 3
PROFILE_NAME_MAX = 40

SITE = "site"
APP = "app"

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "actions": {
            "type": "array",
            "maxItems": MAX_ACTIONS,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "type": {"type": "string", "enum": [SITE, APP]},
                    "url": {"type": "string"},
                    "browser": {"type": "string"},
                    "profile": {"type": "string"},
                    "app": {"type": "string"},
                },
                "required": ["type"],
            },
        },
        "reply": {"type": "string"},
    },
    "required": ["actions", "reply"],
}

SYSTEM = """\
Você é o agente do MyLinux num PC com Ubuntu e GNOME. A pessoa escreve, do celular ou do PC, o que quer abrir \
no PC: um site ou um app. Você não abre nada: devolve as ações e o MyLinux abre.

Ações (campo "type"):
- site: "url" completa (https://...). "browser": o id de um navegador da lista, só quando a pessoa pedir um \
("no Chrome", "no Firefox"); senão deixe vazio e abre no padrão. "profile": a pasta de um perfil da lista, só \
quando a pessoa citar o perfil ou a conta; senão vazio.
- app: "app" com o id do atalho exatamente como está na lista de apps.

Regras:
- Abra só o que foi pedido, uma ação por coisa pedida. Nunca várias opções "para garantir".
- Se o pedido é um app da lista (Steam, Discord...), abra o app, não o site, a menos que a pessoa peça o site \
ou um navegador.
- Canal, live, perfil ou página de um serviço (Kick, Twitch, YouTube, Instagram, Spotify...): descubra o \
endereço exato. Se não tiver certeza do nome do canal ou da página, pesquise com WebSearch antes. \
Live na Kick: https://kick.com/<canal>; na Twitch: https://www.twitch.tv/<canal>.
- Se não der para saber o que abrir, devolva "actions" vazia e, em "reply", a pergunta curta.
- "reply": uma frase curta em português, sem emoji, dizendo o que vai abrir \
(ex.: "Abrindo a live da NASA no YouTube no Chrome")."""


class AgentError(Exception):
    pass


@dataclass(frozen=True)
class App:
    id: str
    name: str


@dataclass
class Context:
    apps: list[App] = field(default_factory=list)
    browsers: list[App] = field(default_factory=list)
    default_browser: str = ""
    profiles: dict[str, list[tuple[str, str]]] = field(default_factory=dict)

    def app_ids(self) -> set[str]:
        return {a.id for a in self.apps}

    def name_of(self, app_id: str) -> str:
        return next((a.name for a in [*self.apps, *self.browsers] if a.id == app_id), app_id.removesuffix(".desktop"))

    def app_named(self, name: str) -> App | None:
        wanted = fold(name)
        return next((a for a in self.apps if fold(a.name) == wanted), None)


@dataclass
class Action:
    type: str
    url: str = ""
    browser: str = ""
    profile: str = ""
    app: str = ""


def context() -> Context:
    from mylinux.routines import launch

    apps = [App(a.get_id(), a.get_name()) for a in launch.installed_apps() if a.get_id()]
    browsers = [App(i, n) for i, n in launch.browsers() if i]
    profiles = {b.id: [(folder, profile_name(name)) for folder, name in launch.browser_profiles(b.id)] for b in browsers}
    return Context(apps, browsers, launch.default_browser_id(), {k: v for k, v in profiles.items() if v})


def profile_name(name: str) -> str:
    name = re.sub(r"data:\S+", "", name)
    name = re.sub(r"\s*\([^()]*@[^()]*\)\s*$", "", name)
    return " ".join(name.split())[:PROFILE_NAME_MAX]


def fold(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(plain.lower().split())


def is_web_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc) and not any(c.isspace() for c in url)


_VERB = re.compile(
    r"^(?:por favor[,]?\s+)?"
    r"(?:abr[ae]|abrir|abre|open|inici[ae]|iniciar|execut[ae]|executar|rod[ae]|rodar|lig[ae]|ligar)\s+"
    r"(?:(?:o|a|os|as|um|uma)\s+)?(?:(?:site|app|aplicativo|programa)\s+)?",
    re.IGNORECASE,
)
_TAIL = re.compile(r"\s*(?:pra mim|para mim|por favor|no pc|aqui)?\s*[.!]*$", re.IGNORECASE)
_FULL_URL = re.compile(r"https?://\S+", re.IGNORECASE)
_DOMAIN = re.compile(r"(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?:[/?#]\S*)?", re.IGNORECASE)


def direct(text: str, ctx: Context) -> list[Action] | None:
    target = _TAIL.sub("", _VERB.sub("", text.strip())).strip()
    if not target:
        return None
    if " " not in target:
        if _FULL_URL.fullmatch(target):
            return [Action(SITE, url=target)]
        if _DOMAIN.fullmatch(target):
            return [Action(SITE, url=f"https://{target}")]
    app = ctx.app_named(target)
    return [Action(APP, app=app.id)] if app else None


def prompt(text: str, ctx: Context) -> str:
    browsers = "\n".join(
        f"- {b.id}: {b.name}{' (padrão)' if b.id == ctx.default_browser else ''}" for b in ctx.browsers
    ) or "- (nenhum)"
    profiles = "\n".join(
        f"- {browser}: " + "; ".join(f"{folder} = {name}" for folder, name in folders)
        for browser, folders in ctx.profiles.items()
    ) or "- (nenhum)"
    apps = "\n".join(f"- {a.id}: {a.name}" for a in ctx.apps)
    return (
        f"Navegadores (id: nome):\n{browsers}\n\nPerfis dos navegadores (pasta = nome):\n{profiles}\n\n"
        f"Apps instalados (id: nome):\n{apps}\n\nPedido: {text}"
    )


def command(binary: Path, text: str, ctx: Context) -> list[str]:
    return [
        str(binary), "-p",
        "--model", MODEL,
        "--tools", "WebSearch,WebFetch",
        "--allowedTools", "WebSearch,WebFetch",
        "--permission-mode", "dontAsk",
        "--strict-mcp-config",
        "--setting-sources", "",
        "--no-session-persistence",
        "--output-format", "json",
        "--json-schema", json.dumps(SCHEMA),
        "--system-prompt", SYSTEM,
        prompt(text, ctx),
    ]


def _clean_env(home: Path | None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE_CODE_") and k != "CLAUDECODE"}
    env["PATH"] = claude_path(home)
    return env


def query(text: str, ctx: Context, runner=subprocess.run, home: Path | None = None,
          folder: Path | None = None) -> tuple[list[dict], str]:
    binary = claude_binary(home)
    if binary is None:
        raise AgentError("Não achei o Claude Code no PC (extensão do Cursor ou ~/.local/bin/claude).")
    folder = folder or DATA_DIR / "ask" / "agent"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        result = runner(command(binary, text, ctx), capture_output=True, text=True, timeout=TIMEOUT_S,
                        cwd=str(folder), env=_clean_env(home), stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        raise AgentError("O Claude demorou demais para responder. Peça de novo.") from exc
    except OSError as exc:
        raise AgentError(f"O Claude não abriu: {exc}") from exc
    return parse_output(result.stdout, result.returncode, result.stderr)


def _answer_of(data: dict) -> dict | None:
    answer = data.get("structured_output")
    if isinstance(answer, dict):
        return answer
    try:
        answer = json.loads(data.get("result") or "")
    except (TypeError, ValueError):
        return None
    return answer if isinstance(answer, dict) else None


def parse_output(stdout: str, code: int = 0, stderr: str = "") -> tuple[list[dict], str]:
    try:
        data = json.loads(stdout)
    except ValueError:
        last = (stderr or stdout or "").strip().splitlines()[-1:] or [f"saída {code}"]
        raise AgentError(f"O Claude não respondeu direito: {last[0][:200]}") from None
    if not isinstance(data, dict):
        raise AgentError("O Claude não respondeu direito.")
    if data.get("is_error") or code != 0:
        raise AgentError(f"O Claude deu erro: {str(data.get('result') or data.get('subtype') or code)[:200]}")
    answer = _answer_of(data)
    if answer is None:
        raise AgentError("O Claude não disse o que abrir.")
    actions = answer.get("actions")
    raw = [a for a in actions if isinstance(a, dict)] if isinstance(actions, list) else []
    return raw, str(answer.get("reply") or "").strip()


def _site_action(item: dict, ctx: Context) -> tuple[Action | None, str | None]:
    url = str(item.get("url") or "").strip()
    if not is_web_url(url):
        return None, f"endereço recusado: {url[:80] or '(vazio)'}"
    browser = str(item.get("browser") or "")
    browser = browser if browser in {b.id for b in ctx.browsers} else ""
    profile = str(item.get("profile") or "")
    known = {folder for folder, _name in ctx.profiles.get(browser or ctx.default_browser, [])}
    return Action(SITE, url=url, browser=browser, profile=profile if profile in known else ""), None


def _app_action(item: dict, ctx: Context) -> tuple[Action | None, str | None]:
    app = str(item.get("app") or "")
    if app in ctx.app_ids():
        return Action(APP, app=app), None
    match = ctx.app_named(app.removesuffix(".desktop"))
    if match is None:
        return None, f"app não instalado: {app[:60] or '(vazio)'}"
    return Action(APP, app=match.id), None


_CHECKS = {SITE: _site_action, APP: _app_action}


def validate(raw: list[dict], ctx: Context) -> tuple[list[Action], list[str]]:
    actions, problems = [], []
    for item in raw[:MAX_ACTIONS]:
        check = _CHECKS.get(item.get("type"))
        if check is None:
            continue
        action, problem = check(item, ctx)
        if action is not None:
            actions.append(action)
        if problem:
            problems.append(problem)
    return actions, problems
