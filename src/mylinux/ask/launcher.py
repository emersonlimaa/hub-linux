from __future__ import annotations

import logging
import threading
import time
from urllib.parse import urlparse

from mylinux.ask import agent, local_ai, rules
from mylinux.ask.agent import APP, SITE, Action, AgentError, Context
from mylinux.ask.controls import LATER_SAID, Controls, shared_smarthome
from mylinux.ask.local_ai import CLAUDE, LOCAL, LOCAL_AND_CLAUDE, SUSPEND, LocalAIError
from mylinux.ask.store import FAILED, NOTHING, OPENED, PC, Request, Store

log = logging.getLogger("mylinux")

FULL = [0, 0, 1, 1]
ARRANGE = {"wait": 30, "hold": 3}
NEW_WINDOW = ("chrome", "chromium", "brave", "edge", "vivaldi", "opera", "firefox")
AGENTS_AT_ONCE = 2
SUSPEND_DELAY_S = 1.5
SHORT_URL_MAX = 60
NOT_UNDERSTOOD = "Não entendi o pedido."


def short_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.removeprefix("www.")
    path = parsed.path.rstrip("/")
    text = host + path + (f"?{parsed.query}" if parsed.query else "")
    return text if len(text) <= SHORT_URL_MAX else text[:SHORT_URL_MAX - 1] + "…"


def _site_plan(action: Action, system) -> tuple[str, list[str]] | None:
    from mylinux.routines import launch

    browser = system.browser(action.browser)
    if browser is None:
        return None
    desktop_id, base = browser
    profile = [f"--profile-directory={action.profile}"] if action.profile and launch.is_chromium(desktop_id) else []
    new = ["--new-window"] if any(n in desktop_id.lower() for n in NEW_WINDOW) else []
    return desktop_id, [*base, *profile, *new, action.url]


def _plan(actions: list[Action], system) -> tuple[list[tuple[Action, str, list[str]]], list[dict], list[str]]:
    windows = system.windows()
    running = None if windows is None else {w.get("app") for w in windows if w.get("app")}
    plan, slots, problems = [], [], []
    for action in actions:
        if action.type == SITE:
            site = _site_plan(action, system)
            if site is None:
                problems.append("nenhum navegador para abrir o site")
                continue
            plan.append((action, *site))
            slots.append({"app": site[0], "new": True, "rect": FULL, "focus": True})
        elif action.type == APP:
            if not system.has_app(action.app):
                problems.append(f"o app {action.app} não está instalado")
                continue
            plan.append((action, action.app, []))
            if running is not None and action.app not in running:
                slots.append({"app": action.app, "rect": FULL, "focus": True})
    return plan, slots, problems


def launch(actions: list[Action], system, ctx: Context) -> tuple[list[str], list[str]]:
    plan, slots, problems = _plan(actions, system)
    if slots:
        system.arrange({**ARRANGE, "windows": slots})
    opened = []
    for action, desktop_id, argv in plan:
        if action.type == SITE:
            if system.spawn(argv, desktop_id):
                opened.append(f"{ctx.name_of(desktop_id)}: {short_url(action.url)}")
            else:
                problems.append(f"não consegui abrir {short_url(action.url)}")
        elif system.launch_app(desktop_id):
            opened.append(ctx.name_of(desktop_id))
        else:
            problems.append(f"não consegui abrir {ctx.name_of(desktop_id)}")
    system.flush()
    return opened, problems


def _with_problems(text: str, problems: list[str]) -> str:
    return f"{text}. Não deu: {'; '.join(problems)}" if problems else text


def _changes(state: str, reply: str, ai: str, **extra) -> dict:
    return {"state": state, "reply": reply, "agent": bool(ai), "ai": ai, **extra}


class Requests:
    def __init__(self, store: Store | None = None, system=None, context=None, ask=None, smarthome=None,
                 settings=None, local_ask=None, catalog=None, controls=None, bridge=None, sleep=time.sleep) -> None:
        self.store = store or Store()
        self._smarthome = smarthome
        self._system = system
        self._context = context or agent.context
        self._ask = ask or agent.query
        self._agents = threading.BoundedSemaphore(AGENTS_AT_ONCE)
        self._settings = settings or local_ai.Settings.load
        self._local_ask = local_ask or local_ai.query
        self._catalog = catalog or (lambda ctx: local_ai.catalog(ctx, smarthome=self._smarthome_or_none()))
        self._controls = controls
        self._bridge_commands = bridge or local_ai.bridge_commands
        self._local = threading.Lock()
        self._sleep = sleep

    def system(self):
        if self._system is None:
            from mylinux.routines.launch import System

            self._system = System()
        return self._system

    def smarthome(self):
        if self._smarthome is None:
            self._smarthome = shared_smarthome()
        return self._smarthome

    def controls(self) -> Controls:
        if self._controls is None:
            self._controls = Controls(smarthome=self._smarthome)
        return self._controls

    def _smarthome_or_none(self):
        try:
            return self.smarthome()
        except Exception:
            return None

    def ask(self, text: str, origin: str, background: bool = True, voice: bool = False) -> Request:
        item = self.store.add(text, origin, voice=voice)
        log.info("pedido ao PC (%s%s): %s", item.source, ", voz" if item.voice else "", item.text)
        if background:
            threading.Thread(target=self.run, args=(item,), name="mylinux-ask", daemon=True).start()
            return item
        self.run(item)
        return self.store.get(item.id) or item

    def run_actions(self, text: str, actions: list[Action], origin: str = PC) -> Request:
        item = self.store.add(text, origin, voice=True)
        log.info("pedido ao PC (%s, voz): %s", item.source, item.text)
        try:
            opened, problems = launch(actions, self.system(), self._context())
        except Exception as exc:
            log.exception("pedido ao PC falhou")
            opened, problems = [], [f"deu erro no PC: {exc}"]
        if opened:
            changes = {"state": OPENED, "reply": "Abrindo " + ", ".join(opened), "opened": opened}
        else:
            changes = {"state": FAILED, "reply": "Não abriu: " + "; ".join(problems)}
        self.store.update(item.id, **changes)
        return self.store.get(item.id) or item

    def run(self, item: Request) -> None:
        try:
            changes = self._decide_and_run(item)
        except Exception as exc:
            log.exception("pedido ao PC falhou")
            changes = {"state": FAILED, "reply": f"Deu erro no PC: {exc}"}
        later = changes.pop("later", [])
        self.store.update(item.id, **changes)
        for kind in later:
            self._run_later(item, kind, changes.get("reply", ""))

    def _run_later(self, item: Request, kind: str, reply: str) -> None:
        if kind == SUSPEND:
            self._sleep(SUSPEND_DELAY_S)
        problem = self.controls().run_later(kind)
        if problem:
            self.store.update(item.id, reply=f"{reply}. Não deu: {problem}".lstrip(". "))

    def _decide_and_run(self, item: Request) -> dict:
        settings = self._settings()
        lights = self._lights(item, settings)
        if lights is not None:
            return lights
        ctx = self._context()
        actions = agent.direct(item.text, ctx)
        if actions is not None:
            return self._open(actions, [], "", ctx, "")
        if settings.on:
            return self._by_local_ai(item, ctx, settings)
        return self._by_claude(item, ctx)

    def _lights(self, item: Request, settings) -> dict | None:
        from mylinux.smarthome import command

        found = command.parse(item.text)
        if found is None or (settings.on and self._is_pc_command(found[1])):
            return None
        return command.run(self.smarthome(), item.text)

    def _is_pc_command(self, target: str) -> bool:
        names = {agent.fold(c.name) for c in self._bridge_commands()}
        return agent.fold(target) in names

    def _open(self, actions: list[Action], problems: list[str], answer: str, ctx: Context, ai: str) -> dict:
        if not actions:
            text = answer or "Não entendi o que abrir. Diga o site ou o nome do app."
            if problems:
                text += f" ({'; '.join(problems)})"
            return _changes(NOTHING, text, ai)
        opened, more = launch(actions, self.system(), ctx)
        problems = [*problems, *more]
        if not opened:
            return _changes(FAILED, "Não abriu: " + "; ".join(problems), ai)
        return _changes(OPENED, _with_problems(answer or "Abrindo " + ", ".join(opened), problems), ai,
                        opened=opened)

    def _claude(self, item: Request, text: str, ctx: Context, ai: str) -> tuple[list[Action], list[str], str]:
        self.store.update(item.id, agent=True, ai=ai)
        with self._agents:
            raw, answer = self._ask(text, ctx)
        actions, problems = agent.validate(raw, ctx)
        return actions, problems, answer

    def _by_claude(self, item: Request, ctx: Context) -> dict:
        try:
            actions, problems, answer = self._claude(item, item.text, ctx, CLAUDE)
        except AgentError as exc:
            return _changes(FAILED, str(exc), CLAUDE)
        return self._open(actions, problems, answer, ctx, CLAUDE)

    def _understand_locally(self, item: Request, catalog, settings) -> tuple[list[dict], str, str]:
        raw = rules.without_ai(item.text, catalog)
        if raw is not None:
            return raw, "", ""
        self.store.update(item.id, agent=True, ai=LOCAL)
        with self._local:
            raw, answer = self._local_ask(item.text, catalog, settings.model)
        return raw, answer, LOCAL

    def _search(self, item: Request, searches: list[str], ctx: Context, settings) -> tuple[list[Action], list[str], bool]:
        found_actions, problems, used = [], [], False
        for search in searches:
            if not settings.search:
                problems.append(f"\"{search}\" precisa de pesquisa na internet (a pesquisa pelo Claude está desligada)")
                continue
            used = True
            try:
                found, more, _answer = self._claude(item, search, ctx, LOCAL_AND_CLAUDE)
            except AgentError as exc:
                problems.append(str(exc).rstrip("."))
                continue
            found_actions += found
            problems += more
        return found_actions, problems, used

    def _by_local_ai(self, item: Request, ctx: Context, settings) -> dict:
        catalog = self._catalog(ctx)
        try:
            raw, answer, ai = self._understand_locally(item, catalog, settings)
        except LocalAIError as exc:
            return _changes(FAILED, str(exc), LOCAL)
        steps, problems = local_ai.validate(raw, catalog, item.text)
        log.info("%s: %s -> %s", "ia do pc" if ai else "pedido sem ia", item.text,
                 [s.text() for s in steps] or answer)
        if not steps:
            text = answer or NOT_UNDERSTOOD
            if problems:
                text += f" ({'; '.join(problems)})"
            return _changes(NOTHING, text, ai)
        result = self.controls().run(steps)
        problems = [*problems, *result.problems]
        found, more, searched = self._search(item, result.searches, ctx, settings)
        ai = LOCAL_AND_CLAUDE if searched else ai
        actions = [*result.to_open, *found]
        problems += more
        opened: list[str] = []
        if actions:
            opened, more = launch(actions, self.system(), ctx)
            problems += more
        parts = [*result.done, *(["abrindo " + ", ".join(opened)] if opened else []),
                 *(LATER_SAID[k] for k in result.later)]
        if not parts:
            if problems:
                return _changes(FAILED, "Não deu: " + "; ".join(problems), ai)
            return _changes(NOTHING, answer or NOT_UNDERSTOOD, ai)
        text = "; ".join(parts)
        text = text[:1].upper() + text[1:]
        return _changes(OPENED, _with_problems(text, problems), ai, opened=[*opened, *result.done],
                        later=list(result.later))


_shared: Requests | None = None
_shared_lock = threading.Lock()


def shared() -> Requests:
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = Requests()
        return _shared
