from __future__ import annotations

import re
import unicodedata

DEFAULT_NAME = "PC"
PC_NAME = "pc"
NAME_MIN = 2
NAME_MAX = 24
FUZZY_FROM = 5
VOCABULARY_CHARS = 700
FILLERS_BEFORE_NAME = 2

PC_WORDS = {"pc", "pce", "pece", "pese", "pesse", "computador"}
PC_WORD_PAIRS = {("p", "c"), ("pe", "ce"), ("pe", "se")}
NAME_RE = re.compile(r"^[^\W\d_]+(?:[ -][^\W\d_]+){0,2}$")
COMMON_WORDS = ("lâmpadas", "luzes", "ar-condicionado", "volume", "música", "mudo", "rotina")
FILLERS = {"ei", "ey", "hey", "ok", "okay", "oi", "alo", "ola"}
STOP = re.compile(
    r"^(para|pare|parar) de (ouvir|escutar)\b|^(desliga|desligue|desligar) (o |a )?(microfone|escuta|voz)\b"
)
TRIM = " \t,.;:!?-—…\"'"


def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


def clean_name(name: object) -> str | None:
    if not isinstance(name, str):
        return None
    name = " ".join(name.split())
    if not NAME_MIN <= len(name) <= NAME_MAX or not NAME_RE.match(name):
        return None
    return name


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def _pc_name_end(words: list[tuple[str, int]], start: int) -> int | None:
    if start < len(words) and words[start][0] in PC_WORDS:
        return words[start][1]
    if start + 1 < len(words) and (words[start][0], words[start + 1][0]) in PC_WORD_PAIRS:
        return words[start + 1][1]
    return None


def _name_end(words: list[tuple[str, int]], start: int, name: str) -> int | None:
    if fold(name) == PC_NAME:
        return _pc_name_end(words, start)
    wanted = "".join(re.findall(r"\w+", fold(name)))
    joined = ""
    for k in range(start, min(len(words), start + len(name.split()) + 1)):
        joined += words[k][0]
        if joined == wanted or (len(wanted) >= FUZZY_FROM and distance(joined, wanted) <= 1):
            return words[k][1]
        if len(joined) > len(wanted) + 1:
            break
    return None


def request_after_call(text: str, name: str = DEFAULT_NAME) -> str | None:
    words = [(fold(m.group()), m.end()) for m in re.finditer(r"\w+", text)]
    start = 0
    while start < len(words) - 1 and start < FILLERS_BEFORE_NAME and words[start][0] in FILLERS:
        start += 1
    end = _name_end(words, start, name)
    if end is None:
        return None
    return text[end:].strip(TRIM).strip()


def is_stop(request: str) -> bool:
    return bool(STOP.search(fold(request).strip(" .!")))


def vocabulary(name: str, terms: list[str]) -> str:
    items, seen = [], {fold(name)}
    for term in [*terms, *COMMON_WORDS]:
        term = " ".join(str(term).split())
        if term and fold(term) not in seen:
            seen.add(fold(term))
            items.append(term)
    text = f"{name}, pedidos de voz ao {name}:"
    for item in items:
        if len(text) + len(item) + 2 > VOCABULARY_CHARS:
            break
        text += (" " if text.endswith(":") else ", ") + item
    return text + "."
