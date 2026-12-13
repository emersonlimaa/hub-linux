from __future__ import annotations

import unicodedata


def fold(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(plain.lower().split())


def fold_words(text: str) -> str:
    return fold(text.replace("-", " "))
