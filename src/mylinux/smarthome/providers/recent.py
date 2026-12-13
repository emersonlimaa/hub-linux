from __future__ import annotations

import threading
import time
from typing import Callable, Generic, TypeVar

DEVICES_MAX_AGE_S = 600.0
STATES_MAX_AGE_S = 3.0

T = TypeVar("T")


class Recent(Generic[T]):
    def __init__(self, load: Callable[[], T], clock: Callable[[], float] = time.monotonic) -> None:
        self._load = load
        self._clock = clock
        self._lock = threading.Lock()
        self._value: T | None = None
        self._loaded_at: float | None = None

    def get(self, max_age: float, fresh: bool = False) -> T:
        with self._lock:
            now = self._clock()
            if fresh or self._loaded_at is None or now - self._loaded_at >= max_age:
                self._value = self._load()
                self._loaded_at = now
            return self._value

    def forget(self) -> None:
        with self._lock:
            self._loaded_at = None
