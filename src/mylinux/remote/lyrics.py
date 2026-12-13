from __future__ import annotations

import bisect
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from mylinux import USER_AGENT

API = "https://lrclib.net/api"
LEAD_MS = 150
TIMEOUT_S = 15
STAMP = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
TAG = re.compile(r"\[[^\]]*\]")
INSTRUMENTAL = "♪"

_cache: dict[str, list[tuple[int, str]] | None] = {}
_pending: set[str] = set()
_lock = threading.Lock()


def parse_lrc(text: str) -> list[tuple[int, str]]:
    lines = []
    for raw in (text or "").splitlines():
        stamps = STAMP.findall(raw)
        if not stamps:
            continue
        content = TAG.sub("", raw).strip()
        for minutes, seconds in stamps:
            lines.append((round((int(minutes) * 60 + float(seconds.replace(":", "."))) * 1000), content))
    return sorted(lines)


def current(lines: list[tuple[int, str]], position_ms: int) -> int:
    return bisect.bisect_right([t for t, _ in lines], position_ms + LEAD_MS) - 1


def _get(path: str, params: dict):
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v not in ("", None)})
    request = urllib.request.Request(f"{API}/{path}?{query}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def _search(title: str, artist: str, album: str, length_ms: int) -> list[tuple[int, str]]:
    exact = _get("get", {"track_name": title, "artist_name": artist, "album_name": album,
                         "duration": round(length_ms / 1000) if length_ms else None})
    if exact and exact.get("syncedLyrics"):
        return parse_lrc(exact["syncedLyrics"])
    found = _get("search", {"track_name": title, "artist_name": artist}) or []
    synced = next((item for item in found if item.get("syncedLyrics")), None)
    return parse_lrc(synced["syncedLyrics"]) if synced else []


def _fetch(key: str, title: str, artist: str, album: str, length_ms: int) -> None:
    try:
        lines = _search(title, artist, album, length_ms)
    except Exception:
        lines = None
    with _lock:
        _pending.discard(key)
        if lines is not None:
            _cache[key] = lines


def lines_for(title: str, artist: str, album: str = "", length_ms: int = 0) -> list[tuple[int, str]] | None:
    if not title:
        return []
    key = f"{artist}\n{title}"
    with _lock:
        if key in _cache:
            return _cache[key]
        if key in _pending:
            return None
        _pending.add(key)
    threading.Thread(target=_fetch, args=(key, title, artist, album, length_ms), daemon=True).start()
    return None


def window(lines: list[tuple[int, str]], position_ms: int) -> dict:
    index = current(lines, position_ms)

    def text(i: int) -> str:
        return (lines[i][1] or INSTRUMENTAL) if 0 <= i < len(lines) else ""

    return {"previous": text(index - 1), "current": text(index) if index >= 0 else INSTRUMENTAL, "next": text(index + 1)}
