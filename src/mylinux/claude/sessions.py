from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path

from mylinux.claude import resume, settings, wake
from mylinux.claude.hook import MAX_TEXT, PREFIX, UUID, watching
from mylinux.claude.inbox import LOCK_FILE, Inbox
from mylinux.claude.reader import (FINISHED, RESUMED_GRACE_S, RUN, STOPPED, WINDOW, WORKING, RUNNING, Reader,
                                   Session, iso)

log = logging.getLogger("mylinux")

FOLLOW_PREFIX = "Deixe o que está fazendo e passe para isto: "
QUIET_S = 120
AUTO_RESUME_MAX_AGE_S = 6 * 3600
HOOK_CACHE_S = 10
BUSY_WAKE_S = 45
MAX_WAIT_S = 25
WAIT_STEP_S = 0.4

STATE_TEXT = {
    WORKING: "Trabalhando",
    STOPPED: "Parada, esperando você",
    RUNNING: "Rodada sem janela, trabalhando",
    FINISHED: "Rodada sem janela, terminou",
}
INSTALL_HOOK = "mylinux claude install-hook"
NO_HOOK = (
    "O gancho do MyLinux no Claude Code está desligado: a mensagem fica esperando. "
    f"Para ligar, no terminal do PC: {INSTALL_HOOK}."
)
NO_CLAUDE = (
    "O Claude Code não está instalado neste PC. Instale e entre na sua conta (docs.anthropic.com/claude-code); "
    f"depois, no terminal do PC: {INSTALL_HOOK}."
)
ANSWER_TIP = " Um “sim” solto a uma pergunta dela o Claude Code não conta como resposta sua: escreva o pedido inteiro."
STOPPED_NOTE = "A sessão está parada esperando você: "


def claude_installed(home: Path | None = None, which=shutil.which) -> bool:
    return resume.claude_binary(home) is not None or which("claude") is not None


def hook_alert(installed: bool | None = None) -> str:
    return NO_HOOK if (claude_installed() if installed is None else installed) else NO_CLAUDE


class Refused(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def delivery_note(session: Session, hook: bool, awake: bool = False, pokeable: bool = False) -> str:
    if session.state == FINISHED:
        return "A rodada terminou: responder continua a conversa numa rodada nova, sem janela, na pasta dela."
    later = " Se a rodada terminar antes, o MyLinux continua a conversa numa rodada nova." if session.kind == RUN else ""
    if not hook:
        return NO_HOOK + later
    if session.state != STOPPED:
        return "A mensagem entra no próximo passo do Claude nesta sessão." + later + ANSWER_TIP
    if awake:
        return STOPPED_NOTE + "a mensagem acorda ela e entra na hora." + ANSWER_TIP
    if pokeable:
        return STOPPED_NOTE + "o MyLinux acorda ela e a mensagem entra em uns segundos." + ANSWER_TIP
    return (STOPPED_NOTE + "a mensagem fica na fila e entra quando ela voltar a trabalhar (por exemplo, depois que "
            "você mandar algo nela no PC). Depois da próxima resposta dela, as mensagens passam a acordar a sessão.")


def _created(name: str) -> float:
    try:
        return int(name.split("-", 1)[0]) / 1e9
    except ValueError:
        return 0.0


def _version(*seen) -> str:
    return hashlib.sha1(json.dumps(seen, ensure_ascii=False).encode()).hexdigest()[:16]


class Claude:
    def __init__(self, reader: Reader | None = None, inbox: Inbox | None = None, settings_file: Path | None = None,
                 launcher=None, send_wake=None, background=None) -> None:
        self.reader = reader or Reader()
        self.inbox = inbox or Inbox()
        self._settings_file = settings_file
        self._launch = launcher or resume.resume
        self._waker = wake.Waker(send_wake, background)
        self._lock = threading.RLock()
        self._hook_cache: dict[str, tuple[float, bool]] = {}

    def hook_installed(self, config: str = "") -> bool:
        now = time.monotonic()
        cached = self._hook_cache.get(config)
        if cached is None or now - cached[0] > HOOK_CACHE_S:
            path = self._settings_file if (self._settings_file is not None and not config) else settings.settings_for(config)
            cached = self._hook_cache[config] = (now, settings.installed(path))
        return cached[1]

    def awake(self, session: Session) -> bool:
        return session.kind != RUN and watching(str(self.inbox.root), session.id)

    @staticmethod
    def _address(session: Session) -> str:
        return wake.address(session.socket, session.pid)

    def pokeable(self, session: Session) -> bool:
        return session.kind == WINDOW and bool(self._address(session))

    def poke(self, session: Session, force: bool = False, now: float | None = None) -> bool:
        to = self._address(session)
        pending = self.inbox.pending(session.id)
        if not to or not pending:
            return False
        return self._waker.request(session.id, to, session.config, pending[-1].name, force, now)

    def _sessions(self) -> list[Session]:
        with self._lock:
            return self.reader.sessions(resumed=self.inbox.resumed_at)

    def _find(self, session_id: str) -> Session:
        if not UUID.match(session_id):
            raise Refused(404, "sessão desconhecida")
        found = next((s for s in self._sessions() if s.id == session_id), None)
        if found is None:
            raise Refused(404, "Essa sessão não está mais aberta")
        return found

    def card(self, session: Session) -> dict:
        return {
            "id": session.id,
            "name": session.name,
            "folder": session.folder,
            "type": session.kind,
            "state": session.state,
            "state_text": STATE_TEXT[session.state],
            "activity": iso(session.activity) if session.activity else None,
            "summary": session.summary(),
            "waiting": len(self.inbox.pending(session.id)),
        }

    def sessions(self) -> dict:
        found = self._sessions()
        hook = all(self.hook_installed(config) for config in ({s.config for s in found} or {""}))
        return {"sessions": [self.card(s) for s in found], "hook": hook, "alert": None if hook else hook_alert()}

    def detail(self, session_id: str, since: int | None = None, generation: str | None = None,
               wait: float = 0, version: str = "") -> dict:
        deadline = time.monotonic() + max(0.0, min(float(wait or 0), MAX_WAIT_S))
        while True:
            out = self._detail(session_id, since, generation)
            if not version or out["version"] != version or time.monotonic() >= deadline:
                return out
            time.sleep(WAIT_STEP_S)

    def _detail(self, session_id: str, since: int | None = None, generation: str | None = None) -> dict:
        with self._lock:
            session = self._find(session_id)
            transcript = session.transcript
            items = list(transcript.items) if transcript else []
            current = transcript.generation if transcript else ""
        last = items[-1].seq if items else 0
        partial = since is not None and generation == current
        if partial:
            items = [item for item in items if item.seq > since]
        card = self.card(session)
        messages = [m.to_json() for m in self.inbox.messages(session.id)]
        hook = self.hook_installed(session.config)
        note = delivery_note(session, hook, self.awake(session), self.pokeable(session))
        version = _version(current, last, card["state"], card["name"], card["waiting"],
                           [(m["id"], m["state"]) for m in messages], note)
        return {
            "session": card,
            "items": [item.to_json() for item in items],
            "generation": current,
            "partial": partial,
            "messages": messages,
            "delivery": note,
            "hook": hook,
            "version": version,
        }

    def _reply_outcome(self, session: Session) -> str:
        if session.state == FINISHED:
            done = self._resume(session)
            return "A rodada continuou com a sua mensagem" if done else "Na fila: a rodada já está continuando"
        if not self.hook_installed(session.config):
            return "Na fila. O gancho do MyLinux está desligado no Claude Code: a mensagem espera até ele ser ligado."
        if session.state != STOPPED:
            return "Mandada: entra no próximo passo do Claude"
        if self.awake(session):
            return "Mandada: a sessão acorda com ela"
        if self.pokeable(session):
            self.poke(session, force=True)
            return "Mandada: o MyLinux está acordando a sessão, entra em uns segundos"
        return "Na fila: entra quando a sessão voltar a trabalhar"

    def reply(self, session_id: str, text: str, source: str, follow: bool = False) -> dict:
        text = (text or "").strip()
        if not text:
            raise Refused(400, "Escreva a mensagem antes")
        if follow:
            text = FOLLOW_PREFIX + text
        if len(text) > MAX_TEXT:
            raise Refused(413, f"Mensagem grande demais (até {MAX_TEXT} letras)")
        session = self._find(session_id)
        self.inbox.add(session.id, text, source)
        message = self._reply_outcome(session)
        log.info("claude: mensagem%s para %s (%s)", " de seguir" if follow else "", session.id[:8], source)
        return {"message": message, "messages": [m.to_json() for m in self.inbox.messages(session.id)]}

    def _resume(self, session: Session) -> bool:
        folder = self.inbox.folder(session.id)
        folder.mkdir(parents=True, exist_ok=True)
        fd = os.open(folder / LOCK_FILE, os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            return self._resume_locked(session, folder)
        finally:
            os.close(fd)

    def _resume_locked(self, session: Session, folder: Path) -> bool:
        resumed = self.inbox.resumed_at(session.id)
        if resumed is not None and time.time() - resumed < RESUMED_GRACE_S:
            return False
        taken = self.inbox.claim(session.id)
        if not taken:
            return False
        prompt = "\n\n".join(PREFIX + message.text for _path, message in taken)
        try:
            unit = self._launch(session.id, session.cwd, prompt, folder, config=session.config)
        except resume.ResumeError as exc:
            self.inbox.release(session.id, taken)
            raise Refused(503, f"Não deu para continuar a rodada: {exc}") from exc
        self.inbox.mark_resumed(session.id)
        log.info("claude: rodada %s continuou (%s)", session.id[:8], unit)
        return True

    def _poke_if_stuck(self, session: Session, now: float) -> None:
        oldest = min((_created(p.name) for p in self.inbox.pending(session.id)), default=now)
        if session.state == STOPPED:
            stuck = not self.awake(session)
        else:
            stuck = now - oldest >= BUSY_WAKE_S and now - session.activity >= BUSY_WAKE_S
        if stuck and self.pokeable(session):
            self.poke(session, now=now)

    def _resume_if_due(self, session: Session, now: float) -> None:
        if session.state != FINISHED or now - session.activity < QUIET_S:
            return
        newest = max((_created(p.name) for p in self.inbox.pending(session.id)), default=0)
        if now - newest > AUTO_RESUME_MAX_AGE_S:
            return
        try:
            self._resume(session)
        except Refused as exc:
            log.warning("claude: %s", exc)

    def tick(self, now: float | None = None) -> None:
        now = now or time.time()
        waiting = self.inbox.sessions_with_pending()
        if waiting:
            by_id = {s.id: s for s in self._sessions()}
            for session in (by_id[session_id] for session_id in waiting if session_id in by_id):
                if session.kind == WINDOW and self.hook_installed(session.config):
                    self._poke_if_stuck(session, now)
                else:
                    self._resume_if_due(session, now)
        self.inbox.prune(now)


_shared: Claude | None = None
_shared_lock = threading.Lock()


def shared() -> Claude:
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = Claude()
        return _shared
