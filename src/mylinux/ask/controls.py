from __future__ import annotations

from dataclasses import dataclass, field

from mylinux.alexa_bridge.actions import failure_reason
from mylinux.ask.agent import Action
from mylinux.ask.local_ai import (
    APP, BRIGHTNESS, LOCK, MUSIC, MUTE, NEXT, PAUSE, PLAY, PREVIOUS, ROUTINE, SEARCH, SITE, SMARTHOME,
    STOP_ROUTINE, SUSPEND, TURN_OFF, TURN_ON, UNMUTE, VOLUME, Step,
)
from mylinux.ask.store import OPENED

LATER_SAID = {LOCK: "bloqueando a tela", SUSPEND: "suspendendo o PC"}
MUSIC_SAID = {PLAY: "música tocando", PAUSE: "música pausada", NEXT: "próxima música", PREVIOUS: "música anterior"}
NO_PLAYER = "nenhum player de música aberto"


def shared_smarthome():
    from mylinux.smarthome import shared

    return shared()


@dataclass
class Result:
    done: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    to_open: list[Action] = field(default_factory=list)
    later: list[str] = field(default_factory=list)
    searches: list[str] = field(default_factory=list)

    def report(self, ok: bool, done: str, problem: str) -> None:
        (self.done if ok else self.problems).append(done if ok else problem)

    def add_outcome(self, text: str | None) -> None:
        if not text:
            return
        reason = failure_reason(text)
        if reason is None:
            self.done.append(text)
        else:
            self.problems.append(reason)


class Controls:
    def __init__(self, actions=None, smarthome=None) -> None:
        self._actions = actions
        self._smarthome = smarthome
        self._handlers = {
            MUTE: self._mute, UNMUTE: self._mute, VOLUME: self._volume, MUSIC: self._music,
            ROUTINE: self._routine, STOP_ROUTINE: self._stop_routine, APP: self._open, SITE: self._open,
            SMARTHOME: self._smarthome_step, LOCK: self._later, SUSPEND: self._later, SEARCH: self._search,
        }

    def actions(self):
        if self._actions is None:
            from mylinux.alexa_bridge.actions import Actions

            self._actions = Actions()
        return self._actions

    def smarthome(self):
        if self._smarthome is None:
            self._smarthome = shared_smarthome()
        return self._smarthome

    def run(self, steps: list[Step]) -> Result:
        result = Result()
        for step in steps:
            handler = self._handlers.get(step.type)
            if handler is None:
                continue
            try:
                handler(step, result)
            except Exception as exc:
                result.problems.append(f"{step.text()}: {exc}")
        return result

    def run_later(self, kind: str) -> str | None:
        actions = self.actions()
        if kind == LOCK:
            return None if actions.screen_locker()() else "a tela não bloqueou"
        if kind == SUSPEND:
            return None if actions.power()(SUSPEND) else "o PC não suspendeu"
        return None

    def _mute(self, step: Step, result: Result) -> None:
        mute = step.type == MUTE
        ok = self.actions().sound.mute(mute)
        result.report(ok, "PC mudo" if mute else "som de volta", "o som não mudou")

    def _volume(self, step: Step, result: Result) -> None:
        sound = self.actions().sound
        current = sound.read()
        if step.value[:1] in "+-":
            if current is None:
                result.problems.append("não consegui ler o volume")
                return
            level = current[1] + int(step.value)
        else:
            level = int(step.value)
        level = max(0, min(100, level))
        ok = sound.set_volume(level)
        if ok and current is not None and current[0]:
            sound.mute(False)
        result.report(ok, f"volume em {level}%", "o volume não mudou")

    def _music(self, step: Step, result: Result) -> None:
        music = self.actions().music()
        action = step.value
        if action in (PLAY, PAUSE):
            playing = music.playing()
            if playing is None:
                result.problems.append(NO_PLAYER)
                return
            ok = True if playing == (action == PLAY) else music.toggle()
        else:
            ok = music.control(action)
            if not ok and music.playing() is None:
                result.problems.append(NO_PLAYER)
                return
        result.report(ok, MUSIC_SAID[action], "a música não mudou")

    def _routine(self, step: Step, result: Result) -> None:
        result.add_outcome(self.actions().routines().turn_on(step.target))

    def _stop_routine(self, step: Step, result: Result) -> None:
        name = self.actions().routines().stop()
        if name is None:
            result.problems.append("nenhuma rotina estava ativa")
        else:
            result.add_outcome(name)

    def _open(self, step: Step, result: Result) -> None:
        if step.type == APP:
            result.to_open.append(Action(APP, app=step.target))
        else:
            result.to_open.append(Action(SITE, url=step.target))

    def _later(self, step: Step, result: Result) -> None:
        result.later.append(step.type)

    def _search(self, step: Step, result: Result) -> None:
        result.searches.append(step.target)

    def _smarthome_step(self, step: Step, result: Result) -> None:
        from mylinux.smarthome import command

        smarthome = self.smarthome()
        if not smarthome.is_linked():
            result.problems.append("nenhum aparelho da casa configurado (veja a página Casa)")
            return
        action = step.value if step.value in (TURN_ON, TURN_OFF) else BRIGHTNESS
        value = step.value if action == BRIGHTNESS else None
        done = command.execute(smarthome, action, step.target, value)
        if done is None:
            result.problems.append(f"a Casa não tem \"{step.name or step.target}\"")
        elif done.get("state") == OPENED:
            result.done.append(done.get("reply") or step.text())
        else:
            result.problems.append(done.get("reply") or f"{step.name} não respondeu")
