from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

from mylinux.today import collect, sources, summary
from mylinux.today.collect import Call
from mylinux.today.ollama import Ollama, OllamaUnavailable, is_local
from mylinux.today.settings import TodaySettings
from mylinux.today.sources import Unpushed
from mylinux.today.store import OPEN, Store

log = logging.getLogger("mylinux")

INTERVAL_S = 120
FIRST_TICK_S = 5
UNPUSHED_EVERY_S = 300

_lock = threading.Lock()
_unavailable_logged = False


def cache() -> Path:
    from mylinux.paths import CACHE_DIR

    return CACHE_DIR / "today.json"


def write_cache(data: dict, path: Path | None = None) -> None:
    target = path or cache()
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, target)


def game_running() -> bool:
    try:
        from mylinux.bar import games

        root = games.find_steam()
        return bool(root and games.Reader().open_game(root))
    except Exception:
        return False


def ai_allowed(settings: TodaySettings) -> bool:
    return not (is_local(settings.ollama_url) and game_running())


class Watcher:
    def __init__(self) -> None:
        self.unpushed: list[Unpushed] = []
        self.unpushed_at = float("-inf")
        self.unpushed_folders: list[Path] = []
        self._busy = False

    def start(self) -> None:
        from gi.repository import GLib

        GLib.timeout_add_seconds(FIRST_TICK_S, self._tick_once)
        GLib.timeout_add_seconds(INTERVAL_S, self._tick)

    def _tick_once(self) -> bool:
        self._tick()
        return False

    def _tick(self) -> bool:
        if not self._busy:
            self._busy = True
            threading.Thread(target=self._run, name="today", daemon=True).start()
        return True

    def _run(self) -> None:
        try:
            sweep(self)
        except Exception as exc:
            log.error("hoje: %s", exc)
        finally:
            self._busy = False

    def unpushed_for(self, folders: list[Path], now: float) -> list[Unpushed]:
        if folders != self.unpushed_folders or now - self.unpushed_at >= UNPUSHED_EVERY_S:
            self.unpushed, self.unpushed_at, self.unpushed_folders = sources.unpushed(folders), now, list(folders)
        return self.unpushed


def read_summary() -> dict:
    try:
        return json.loads(cache().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return sweep(with_ai=False)


def _collect(store: Store, settings: TodaySettings, now: float, call: Call | None) -> None:
    global _unavailable_logged
    try:
        added = collect.collect(store, call or Ollama(settings.ollama_url), settings.model, settings.folder_paths(), now=now)
    except OllamaUnavailable as exc:
        if not _unavailable_logged:
            log.warning("hoje: a IA não leu as conversas agora (lê quando o Ollama responder): %s", exc)
        _unavailable_logged = True
        return
    _unavailable_logged = False
    if added:
        log.info("hoje: %d %s para fazer", added, "item novo" if added == 1 else "itens novos")


def sweep(watcher: Watcher | None = None, now: float | None = None, call: Call | None = None,
          with_ai: bool | None = None, settings: TodaySettings | None = None) -> dict:
    now = now or time.time()
    settings = settings or TodaySettings.load()
    folders = settings.folder_paths()
    with _lock:
        store = Store.load()
        if folders and (ai_allowed(settings) if with_ai is None else with_ai):
            _collect(store, settings, now, call)
        store.tidy()
        store.prune(now)
        store.save()
        found = watcher.unpushed_for(folders, now) if watcher is not None else sources.unpushed(folders)
        data = summary.build(store, found, now)
        write_cache(data)
        return data


def _cached_unpushed() -> list[Unpushed]:
    try:
        return summary.unpushed_from(json.loads(cache().read_text(encoding="utf-8")))
    except (OSError, ValueError, AttributeError):
        return []


def mark(item_id: str, state: str) -> bool:
    with _lock:
        store = Store.load()
        changed = store.reopen(item_id) if state == OPEN else store.close(item_id, state)
        if changed:
            store.save()
    if changed:
        write_cache(summary.build(store, _cached_unpushed()))
    return changed
