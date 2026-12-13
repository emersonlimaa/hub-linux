from __future__ import annotations

import logging
import subprocess

from mylinux.alexa_bridge.commands import (
    APP, LOCK, MUSIC, REQUEST, ROUTINE, SITE, SOUND_TYPES, SUSPEND, VOLUME, Command,
)

log = logging.getLogger("mylinux")

FAILURE_PREFIX = "erro: "
PLAY = "play"


def failure(reason: str) -> str:
    return FAILURE_PREFIX + reason


def failure_reason(outcome: str) -> str | None:
    return outcome.removeprefix(FAILURE_PREFIX) if outcome.startswith(FAILURE_PREFIX) else None


def _outcome(ok: bool, done: str, problem: str) -> str:
    return done if ok else failure(problem)


class Sound:
    SINK = "@DEFAULT_AUDIO_SINK@"

    def __init__(self, run=subprocess.run) -> None:
        self._run = run

    def read(self) -> tuple[bool, int] | None:
        try:
            out = self._run(["wpctl", "get-volume", self.SINK], capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            return None
        if out.returncode != 0 or "Volume:" not in out.stdout:
            return None
        try:
            volume = float(out.stdout.split("Volume:", 1)[1].split()[0])
        except (IndexError, ValueError):
            return None
        return "[MUTED]" in out.stdout, max(0, min(100, round(volume * 100)))

    def muted(self) -> bool | None:
        current = self.read()
        return None if current is None else current[0]

    def mute(self, muted: bool) -> bool:
        return self._wpctl("set-mute", self.SINK, "1" if muted else "0")

    def set_volume(self, percent: int) -> bool:
        return self._wpctl("set-volume", "-l", "1.0", self.SINK, f"{max(0, min(100, percent)) / 100:.2f}")

    def _wpctl(self, *args: str) -> bool:
        try:
            out = self._run(["wpctl", *args], capture_output=True, text=True, timeout=3)
        except (OSError, subprocess.SubprocessError):
            return False
        return out.returncode == 0


class Actions:
    def __init__(self, sound=None, routines=None, opener=None, asker=None, music=None, screen_locker=None,
                 power=None) -> None:
        self.sound = sound or Sound()
        self._routines = routines
        self._opener = opener
        self._asker = asker
        self._music = music
        self._screen_locker = screen_locker
        self._power = power

    def run(self, command: Command, on: bool) -> str | None:
        kind = command.type
        if kind in SOUND_TYPES:
            return _outcome(self.sound.mute(not on), "voltou o som" if on else "mutou", "o som não mudou")
        if kind == MUSIC:
            return self._music_switch(on)
        if kind == ROUTINE:
            routines = self.routines()
            return routines.turn_on(command.target) if on else routines.turn_off(command.target)
        if not on:
            return None
        return self._one_tap(command)

    def _music_switch(self, on: bool) -> str | None:
        playing = self.music().playing()
        if playing is None:
            return "nenhum player de música aberto"
        if playing == on:
            return None
        return _outcome(self.music().toggle(), "tocou a música" if on else "pausou a música", "a música não mudou")

    def _one_tap(self, command: Command) -> str | None:
        kind = command.type
        if kind in (APP, SITE):
            return self.opener()(command.name, kind, command.target)
        if kind == REQUEST:
            return self.asker()(command.target)
        if kind == LOCK:
            return _outcome(self.screen_locker()(), "bloqueou a tela", "a tela não bloqueou")
        if kind == SUSPEND:
            return _outcome(self.power()(SUSPEND), "suspendeu o PC", "o PC não suspendeu")
        return None

    def set_level(self, command: Command, percent: int) -> str | None:
        if command.type != VOLUME:
            return None
        return _outcome(self.sound.set_volume(percent), f"volume em {percent}%", "o volume não mudou")

    def state(self, commands: list[Command]) -> tuple[dict[str, bool], dict[str, int]]:
        on: dict[str, bool] = {}
        levels: dict[str, int] = {}
        kinds = {c.type for c in commands}
        sound = self.sound.read() if kinds & set(SOUND_TYPES) else None
        playing = self.music().playing() if MUSIC in kinds else None
        active = self.routines().active() if ROUTINE in kinds else None
        for c in commands:
            if c.type in SOUND_TYPES and sound is not None:
                on[c.id] = not sound[0]
                if c.type == VOLUME:
                    levels[c.id] = sound[1]
            elif c.type == MUSIC and playing is not None:
                on[c.id] = playing
            elif c.type == ROUTINE:
                on[c.id] = active == c.target
        return on, levels

    def routines(self):
        if self._routines is None:
            self._routines = Routines()
        return self._routines

    def music(self):
        if self._music is None:
            self._music = Music()
        return self._music

    def opener(self):
        return self._opener or open_on_pc

    def asker(self):
        return self._asker or ask_pc

    def screen_locker(self):
        return self._screen_locker or lock_screen

    def power(self):
        return self._power or gnome_power


class Routines:
    def active(self) -> str | None:
        from mylinux.routines import launch

        state = launch.read_active()
        return state.get("routine") if state else None

    def turn_on(self, routine_id: str) -> str:
        from mylinux.routines import launch, model

        routine = model.find(model.load(), routine_id)
        if routine is None:
            return failure("a rotina não existe mais no MyLinux")
        problems = launch.start(routine)
        return f"começou {routine.name}" + (f" ({'; '.join(problems)})" if problems else "")

    def turn_off(self, routine_id: str) -> str | None:
        from mylinux.routines import launch

        if self.active() != routine_id:
            return None
        name = launch.stop()
        return f"voltou ao normal ({name})" if name else None

    def stop(self) -> str | None:
        active = self.active()
        return self.turn_off(active) if active else None


class Music:
    def playing(self) -> bool | None:
        from mylinux.remote import media

        now = media.now_playing()
        return None if now is None else bool(now["playing"])

    def toggle(self) -> bool:
        return self.control(PLAY)

    def control(self, action: str) -> bool:
        from mylinux.remote import media

        return media.control(action)


def open_on_pc(name: str, kind: str, target: str) -> str:
    from mylinux.ask.agent import Action
    from mylinux.ask.launcher import shared

    action = Action(APP, app=target) if kind == APP else Action(SITE, url=target)
    item = shared().run_actions(f"Alexa: {name}", [action])
    return item.reply or f"abriu {name}"


def ask_pc(text: str) -> str:
    from mylinux.ask.launcher import shared
    from mylinux.ask.store import PC

    shared().ask(text, PC, voice=True)
    return f"pediu ao PC: {text}"


def lock_screen() -> bool:
    from gi.repository import Gio, GLib

    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "Lock", None, None,
                      Gio.DBusCallFlags.NONE, 3000, None)
    except GLib.Error as exc:
        log.warning("pc na alexa: bloquear: %s", exc.message)
        return False
    return True


def gnome_power(action: str) -> bool:
    from mylinux.power import PowerError, Session

    try:
        Session().run(action)
    except PowerError as exc:
        log.warning("pc na alexa: %s: %s", action, exc)
        return False
    return True
