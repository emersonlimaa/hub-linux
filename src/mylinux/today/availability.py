from __future__ import annotations

import threading
import time
from collections.abc import Callable

from mylinux.ask.local_ai import START_HINT, ollama_installed
from mylinux.today.ollama import Ollama, OllamaUnavailable, is_local
from mylinux.today.settings import TodaySettings

RECHECK_S = 60
TAG = "IA local fora do ar"
TITLE = "A lista de tarefas precisa do Ollama"
STILL_WORKS = "Os commits sem push continuam aparecendo."
OTHER_PC = "ou, nos Ajustes do Hoje, aponte o Endereço do Ollama para outro PC"


def unreachable(url: str, installed: Callable[[], bool] = ollama_installed) -> str:
    if not is_local(url):
        return f"O Ollama em {url} não respondeu: confira se aquele PC está ligado {OTHER_PC}."
    if not installed():
        return f"O Ollama não está instalado neste PC: instale pelo ollama.com {OTHER_PC}."
    return f"O Ollama deste PC não está respondendo.{START_HINT}"


def probe(url: str, client=Ollama, installed: Callable[[], bool] = ollama_installed) -> str:
    try:
        client(url).ping()
    except OllamaUnavailable:
        return unreachable(url, installed)
    return ""


class Checker:
    def __init__(self, check: Callable[[str], str] = probe, clock: Callable[[], float] = time.monotonic) -> None:
        self._check = check
        self._clock = clock
        self._lock = threading.Lock()
        self._results: dict[str, tuple[float, str]] = {}

    def cached(self, url: str) -> str | None:
        with self._lock:
            found = self._results.get(url)
        if found is None or self._clock() - found[0] >= RECHECK_S:
            return None
        return found[1]

    def check(self, url: str) -> str:
        problem = self._check(url)
        with self._lock:
            self._results[url] = (self._clock(), problem)
        return problem

    def problem(self, url: str) -> str:
        known = self.cached(url)
        return self.check(url) if known is None else known


checker = Checker()


def current_problem(settings: TodaySettings | None = None) -> str:
    settings = settings or TodaySettings.load()
    return checker.problem(settings.ollama_url) if settings.folders else ""
