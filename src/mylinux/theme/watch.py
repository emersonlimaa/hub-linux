from __future__ import annotations

import logging
from typing import Callable

from gi.repository import Gio, GLib

from mylinux.theme import system
from mylinux.theme.apply import State, apply, follow_scheme
from mylinux.theme.config import ThemeConfig

log = logging.getLogger("mylinux.theme")

SCHEME_DEBOUNCE_MS = 800
WALLPAPER_DEBOUNCE_MS = 1_500


class _Debounced:
    def __init__(self, delay_ms: int, action: Callable[[], None]) -> None:
        self._delay_ms = delay_ms
        self._action = action
        self._pending: int | None = None

    def schedule(self, *_args) -> None:
        if self._pending is not None:
            GLib.source_remove(self._pending)
        self._pending = GLib.timeout_add(self._delay_ms, self._fire)

    def _fire(self) -> bool:
        self._pending = None
        self._action()
        return GLib.SOURCE_REMOVE


def _follow_scheme() -> None:
    try:
        if follow_scheme():
            log.info("tema refeito para o modo %s", "escuro" if system.is_dark() else "claro")
    except Exception as exc:
        log.error("falhou ao refazer o tema: %s", exc)


def _follow_wallpaper() -> None:
    config = ThemeConfig.load()
    if not config.follows_wallpaper or not State.load().applied:
        return
    try:
        apply(config)
        log.info("cores refeitas a partir do papel de parede (%s)", config.accent)
    except Exception as exc:
        log.error("falhou ao tirar as cores do papel de parede: %s", exc)


class Watcher:
    def __init__(self) -> None:
        self._settings: Gio.Settings | None = None
        self._background: Gio.Settings | None = None
        self._scheme = _Debounced(SCHEME_DEBOUNCE_MS, _follow_scheme)
        self._wallpaper = _Debounced(WALLPAPER_DEBOUNCE_MS, _follow_wallpaper)

    def start(self) -> None:
        self._settings = system.interface()
        self._settings.connect("changed::color-scheme", self._scheme.schedule)
        self._background = Gio.Settings.new("org.gnome.desktop.background")
        self._background.connect("changed::picture-uri", self._wallpaper.schedule)
        self._background.connect("changed::picture-uri-dark", self._wallpaper.schedule)
        self._scheme.schedule()
        log.info("tema: observando o modo claro/escuro e o papel de parede")
