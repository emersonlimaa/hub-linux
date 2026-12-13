from __future__ import annotations

import re

from mylinux.ask.agent import fold
from mylinux.ask.local_ai import (
    APP, LOCK, MUSIC, MUTE, NEXT, PAUSE, PLAY, PREVIOUS, ROUTINE, STOP_ROUTINE, SUSPEND, UNMUTE, VOLUME, Catalog,
)

_PC = r"(?: (?:do|no|o|a) (?:pc|computador))?"
_PUT = r"(?:(?:coloca|coloque|poe|ponha|bota|bote|deixa|deixe|muda|mude) )?"
_MUTE = re.compile(rf"^(?:muta|mute|mutar|silencia|silencie|silenciar|tira o som|mudo){_PC}$")
_UNMUTE = re.compile(rf"^(?:desmuta|desmute|desmutar|tira do mudo|tira o mudo|volta o som|liga o som){_PC}$")
_VOLUME = re.compile(rf"^{_PUT}(?:o )?(?:volume|som){_PC} (?:em|no|para|pra|a) (?P<n>\d{{1,3}}) ?(?:%|por cento)?$"
                     r"|^(?:volume|som) (?P<m>\d{1,3}) ?(?:%|por cento)?$")
_LOUDER = re.compile(rf"^(?:aumenta|aumente|sobe|suba)(?: o)? (?:volume|som){_PC}(?: um pouco)?$")
_QUIETER = re.compile(rf"^(?:abaixa|abaixe|baixa|baixe|diminui|diminua)(?: o)? (?:volume|som){_PC}(?: um pouco)?$")
_MUSIC = (
    (re.compile(r"^(?:pausa|pause|pausar|para|pare)(?: a)?(?: musica)?$"), PAUSE),
    (re.compile(r"^(?:toca|toque|tocar|continua|continue|solta|play)(?: a)? musica$|^play$"), PLAY),
    (re.compile(r"^(?:proxima|pula|pular|passa|avanca)(?: (?:a|essa|esta))?(?: musica)?$"), NEXT),
    (re.compile(r"^(?:musica anterior|volta a musica|volta musica|anterior)$"), PREVIOUS),
)
_LOCK = re.compile(rf"^(?:bloqueia|bloqueie|bloquear|trava|trave|travar)(?: a tela)?{_PC}$")
_SUSPEND = re.compile(rf"^(?:suspende|suspenda|suspender){_PC}$")
_STOP_ROUTINE = re.compile(
    r"^(?:para|pare|parar|encerra|encerre|encerrar|termina|termine|terminar|desliga|desligue|desligar)"
    r" (?:a )?rotina$|^volta(?: o pc)? ao normal$"
)
_OPEN = re.compile(r"^(?:(?P<verb>abre|abra|abrir|abri|abrou|inicia|inicie|iniciar|liga|ligue|ligar|comeca|comece"
                   r"|comecar|ativa|ative|ativar|entra|entre|entrar)(?: (?:o|a|no|na))? )?"
                   r"(?:(?P<kind>rotina|app|aplicativo|programa)(?: (?:do|da|de))? )?(?P<name>.+)$")
_ROUTINE_WORD = "rotina"
_ROUTINE_PREFIX = "Rotina "
_SYSTEM = ((_LOCK, LOCK), (_SUSPEND, SUSPEND), (_STOP_ROUTINE, STOP_ROUTINE))


def squashed(text: str) -> str:
    return re.sub(r"[\s\-_.]+", "", fold(text))


def clean(text: str) -> str:
    text = fold(text).replace(",", " ")
    text = re.sub(r"^por favor\s+", "", " ".join(text.split()))
    text = re.sub(r"\s+(?:por favor|pra mim|para mim|agora)$", "", text)
    return text.rstrip(".!? ")


def _step(kind: str, target: str = "", value: str = "") -> list[dict]:
    return [{"type": kind, "target": target, "value": value}]


def _sound(text: str) -> list[dict] | None:
    if _MUTE.match(text):
        return _step(MUTE)
    if _UNMUTE.match(text):
        return _step(UNMUTE)
    if m := _VOLUME.match(text):
        return _step(VOLUME, value=m["n"] or m["m"])
    if _LOUDER.match(text):
        return _step(VOLUME, value="+10")
    if _QUIETER.match(text):
        return _step(VOLUME, value="-10")
    return None


def _music(text: str) -> list[dict] | None:
    action = next((action for rule, action in _MUSIC if rule.match(text)), None)
    return _step(MUSIC, value=action) if action else None


def _system(text: str) -> list[dict] | None:
    kind = next((kind for rule, kind in _SYSTEM if rule.match(text)), None)
    return _step(kind) if kind else None


def _routine_named(name: str, catalog: Catalog) -> str | None:
    for ident, routine in catalog.routines:
        if name in (squashed(routine), squashed(routine.removeprefix(_ROUTINE_PREFIX)), ident.replace("-", "")):
            return ident
    return None


def _open(text: str, catalog: Catalog) -> list[dict] | None:
    m = _OPEN.match(text)
    if m is None:
        return None
    name = squashed(m["name"])
    if m["kind"] in (None, _ROUTINE_WORD) and (routine := _routine_named(name, catalog)):
        return _step(ROUTINE, target=routine)
    if m["verb"] and m["kind"] != _ROUTINE_WORD:
        found = {a.id for a in catalog.apps if squashed(a.name) == name}
        if len(found) == 1:
            return _step(APP, target=found.pop())
    return None


def without_ai(text: str, catalog: Catalog) -> list[dict] | None:
    text = clean(text)
    if not text:
        return None
    return _sound(text) or _music(text) or _system(text) or _open(text, catalog)
