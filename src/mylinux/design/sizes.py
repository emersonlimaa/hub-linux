from __future__ import annotations

from pathlib import Path

from mylinux.design import prefs

COLUMNS = 12
NARROW_HALF = 6
NARROW_HALF_MAX = 7
KEY = "home_sizes"

SIZES: tuple[tuple[str, str, int], ...] = (
    ("small", "Pequeno", 3),
    ("medium", "Médio", 6),
    ("large", "Grande", 9),
    ("full", "Inteiro", 12),
)

DEFAULTS: dict[str, int] = {
    "alert": 12,
    "ask": 12,
    "pc": 6,
    "music": 3,
    "ac": 3,
    "light": 3,
    "smarthome": 6,
    "servers": 3,
    "scenes": 9,
    "today": 9,
    "downloading": 3,
}
FIXED = frozenset({"alert", "ask"})
FALLBACK_COLUMNS = 6


def card_type(card: str) -> str:
    return card.split(":", 1)[0]


def default_columns(card: str) -> int:
    return DEFAULTS.get(card_type(card), FALLBACK_COLUMNS)


def is_fixed(card: str) -> bool:
    return card_type(card) in FIXED


def columns_of(size: str) -> int | None:
    return next((c for n, _l, c in SIZES if n == size), None)


def label(size: str) -> str:
    return next((l for n, l, _c in SIZES if n == size), "")


def size_for(columns: int) -> str:
    return min(SIZES, key=lambda s: abs(s[2] - columns))[0]


class CardSizes:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        stored = prefs.load(path).get(KEY)
        self._choices: dict[str, str] = {}
        if isinstance(stored, dict):
            self._choices = {str(card): size for card, size in stored.items()
                             if isinstance(size, str) and columns_of(size) is not None and not is_fixed(str(card))}

    def choice(self, card: str) -> str | None:
        return self._choices.get(card)

    def current(self, card: str) -> str:
        return self._choices.get(card) or size_for(self.columns(card))

    def columns(self, card: str) -> int:
        if is_fixed(card):
            return COLUMNS
        chosen = self._choices.get(card)
        return columns_of(chosen) if chosen else default_columns(card)

    def set_size(self, card: str, size: str) -> int:
        if is_fixed(card):
            return COLUMNS
        if columns_of(size) is None:
            raise ValueError(f"tamanho desconhecido: {size}")
        self._choices[card] = size
        self._save()
        return self.columns(card)

    def reset(self) -> None:
        self._choices = {}
        self._save()

    def changed(self) -> bool:
        return bool(self._choices)

    def _save(self) -> None:
        prefs.update(KEY, dict(self._choices) or None, self._path)


def in_window(columns: int, narrow: bool) -> int:
    if not narrow:
        return max(1, min(COLUMNS, columns))
    return NARROW_HALF if columns <= NARROW_HALF_MAX else COLUMNS


def _first_fit(row: list[bool], width: int) -> int | None:
    return next((c for c in range(COLUMNS - width + 1) if all(row[c:c + width])), None)


def positions(widths: list[int]) -> list[tuple[int, int]]:
    free_rows: list[list[bool]] = []
    placed = []
    for width in widths:
        width = max(1, min(COLUMNS, width))
        row = 0
        while True:
            if row == len(free_rows):
                free_rows.append([True] * COLUMNS)
            column = _first_fit(free_rows[row], width)
            if column is not None:
                free_rows[row][column:column + width] = [False] * width
                placed.append((column, row))
                break
            row += 1
    return placed
