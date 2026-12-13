from __future__ import annotations

import hashlib
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

from gi.repository import Gio, GLib

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
ACTIONS = {"play": "PlayPause", "next": "Next", "previous": "Previous"}
PROXY_PLAYER_SUFFIX = ".playerctld"
LIVE_STREAM_MS = 86_400_000
TIMEOUT_MS = 2000

_last_player: str | None = None


def _bus() -> Gio.DBusConnection:
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def _names(bus) -> list[str]:
    (names,) = bus.call_sync(
        "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames",
        None, GLib.VariantType("(as)"), Gio.DBusCallFlags.NONE, TIMEOUT_MS, None,
    ).unpack()
    return [n for n in names if n.startswith(PREFIX) and not n.endswith(PROXY_PLAYER_SUFFIX)]


def _properties(bus, name: str) -> dict:
    (props,) = bus.call_sync(
        name, PATH, "org.freedesktop.DBus.Properties", "GetAll", GLib.Variant("(s)", (PLAYER,)),
        GLib.VariantType("(a{sv})"), Gio.DBusCallFlags.NONE, TIMEOUT_MS, None,
    ).unpack()
    return props


def _pick(players: dict[str, dict]) -> str | None:
    global _last_player
    playing = [n for n, p in players.items() if p.get("PlaybackStatus") == "Playing"]
    if _last_player in playing:
        return _last_player
    if playing:
        _last_player = playing[0]
        return _last_player
    if _last_player in players:
        return _last_player
    with_track = [n for n, p in players.items() if (p.get("Metadata") or {}).get("xesam:title")]
    return with_track[0] if with_track else None


def _players(bus) -> dict[str, dict]:
    players = {}
    for name in _names(bus):
        try:
            players[name] = _properties(bus, name)
        except GLib.Error:
            continue
    return players


def _length_ms(meta: dict) -> int:
    length = int(meta.get("mpris:length") or 0) // 1000
    return length if length < LIVE_STREAM_MS else 0


def _describe(name: str, props: dict) -> dict:
    meta = props.get("Metadata") or {}
    artists = meta.get("xesam:artist") or []
    return {
        "bus": name,
        "player": name.removeprefix(PREFIX).split(".")[0],
        "title": str(meta.get("xesam:title") or ""),
        "artist": ", ".join(artists) if isinstance(artists, list) else str(artists),
        "album": str(meta.get("xesam:album") or ""),
        "art": str(meta.get("mpris:artUrl") or ""),
        "length_ms": _length_ms(meta),
        "position_ms": int(props.get("Position") or 0) // 1000,
        "playing": props.get("PlaybackStatus") == "Playing",
        "can_next": bool(props.get("CanGoNext", True)),
        "can_previous": bool(props.get("CanGoPrevious", True)),
        "read_at": time.monotonic(),
    }


def now_playing() -> dict | None:
    try:
        players = _players(_bus())
    except GLib.Error:
        return None
    name = _pick(players)
    return None if name is None else _describe(name, players[name])


def control(action: str) -> bool:
    current = now_playing()
    method = ACTIONS.get(action)
    if current is None or method is None:
        return False
    try:
        _bus().call_sync(current["bus"], PATH, PLAYER, method, None, None, Gio.DBusCallFlags.NONE, TIMEOUT_MS, None)
    except GLib.Error:
        return False
    return True


def art_file(art_url: str) -> Path | None:
    if art_url.startswith("file://"):
        path = Path(unquote(urlparse(art_url).path))
        return path if path.is_file() else None
    if art_url.startswith(("http://", "https://")):
        from mylinux.wallpapers import thumbs

        try:
            return thumbs.remote(art_url)
        except Exception:
            return None
    return None


def art_id(art_url: str) -> str:
    return hashlib.sha1(art_url.encode()).hexdigest()[:12] if art_url else ""
