from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

HEARTBEAT_SECONDS = 10
RECENT = 5
STEAM_ID_BASE = 76561197960265728
TOOLS = ("proton", "steam linux runtime", "steamworks common", "steamvr")
FULLY_INSTALLED = 4
UPDATING = 256 | 1024
DEFAULT_NAME = "Jogo"
_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')


def output_path() -> Path:
    from mylinux.paths import CACHE_DIR

    return CACHE_DIR / "games.json"


def vdf(text: str) -> dict:
    root: dict = {}
    stack = [root]
    key = None
    for value, brace in _TOKEN.findall(text):
        if brace == "{":
            block: dict = {}
            stack[-1][key if key is not None else ""] = block
            stack.append(block)
            key = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            key = None
        elif key is None:
            key = value.replace('\\"', '"').replace("\\\\", "\\")
        else:
            stack[-1][key] = value.replace('\\"', '"').replace("\\\\", "\\")
            key = None
    return root


def lookup(node: dict | None, *keys: str):
    for key in keys:
        if not isinstance(node, dict):
            return None
        node = next((v for k, v in node.items() if k.lower() == key.lower()), None)
    return node


def _read(path: Path) -> dict:
    try:
        return vdf(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {}


def roots(home: Path | None = None) -> list[Path]:
    home = home or Path.home()
    return [
        home / "snap/steam/common/.local/share/Steam",
        home / ".local/share/Steam",
        home / ".steam/steam",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
    ]


def find_steam(home: Path | None = None) -> Path | None:
    return next((r for r in roots(home) if (r / "steamapps").is_dir()), None)


def _number(text, default: int = 0) -> int:
    try:
        return int(str(text))
    except (TypeError, ValueError):
        return default


def _manifest(state: dict) -> dict | None:
    name = str(lookup(state, "name") or "")
    if not name or name.lower().startswith(TOOLS):
        return None
    flags = _number(lookup(state, "StateFlags"))
    done = _number(lookup(state, "BytesDownloaded"))
    total = _number(lookup(state, "BytesToDownload"))
    downloading = flags & FULLY_INSTALLED == 0 or flags & UPDATING != 0
    return {
        "id": _number(lookup(state, "appid")),
        "name": name,
        "installed": not downloading,
        "downloading": downloading,
        "fraction": round(min(1.0, done / total), 3) if downloading and total > 0 else None,
    }


def _libraries(root: Path) -> list[Path]:
    folders = [root]
    listed = lookup(_read(root / "steamapps/libraryfolders.vdf"), "libraryfolders") or {}
    for item in listed.values():
        path = lookup(item, "path")
        if isinstance(path, str) and Path(path) not in folders:
            folders.append(Path(path))
    return folders


class Reader:
    def __init__(self, root: Path | None = None, home: Path | None = None) -> None:
        self.home = home or Path.home()
        self.root = root
        self._game: int | None = None
        self._since = 0.0
        self._local: tuple[Path, float, dict] | None = None

    def _steam(self) -> Path | None:
        if self.root is None or not (self.root / "steamapps").is_dir():
            self.root = find_steam(self.home)
        return self.root

    def _registry(self, root: Path) -> Path | None:
        for path in (root.parent.parent.parent / ".steam/registry.vdf", self.home / ".steam/registry.vdf"):
            if path.is_file():
                return path
        return None

    def open_game(self, root: Path) -> int | None:
        path = self._registry(root)
        if path is None:
            return None
        value = _number(lookup(_read(path), "Registry", "HKCU", "Software", "Valve", "Steam", "RunningAppID"))
        return value or None

    def manifests(self, root: Path) -> list[dict]:
        games = []
        for folder in _libraries(root):
            for path in sorted((folder / "steamapps").glob("appmanifest_*.acf")):
                state = lookup(_read(path), "AppState")
                game = _manifest(state) if isinstance(state, dict) else None
                if game is not None:
                    games.append(game)
        return games

    def _local_config(self, root: Path) -> dict | None:
        users = lookup(_read(root / "config/loginusers.vdf"), "users") or {}
        accounts = [(k, v) for k, v in users.items() if isinstance(v, dict)]
        chosen = next((k for k, v in accounts if lookup(v, "MostRecent") == "1"), accounts[0][0] if accounts else None)
        if chosen is None:
            return None
        path = root / f"userdata/{_number(chosen) - STEAM_ID_BASE}/config/localconfig.vdf"
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return None
        if self._local is None or self._local[0] != path or self._local[1] != mtime:
            self._local = (path, mtime, _read(path))
        return self._local[2]

    def times(self, root: Path) -> dict[int, tuple[int, int]]:
        config = self._local_config(root)
        apps = lookup(config, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps") or {}
        return {
            _number(k): (_number(lookup(v, "LastPlayed")), _number(lookup(v, "Playtime")))
            for k, v in apps.items()
            if isinstance(v, dict) and _number(k)
        }

    def _track(self, game: int | None, now: float) -> None:
        if game != self._game:
            self._game = game
            self._since = now

    def read(self, now: float) -> dict:
        root = self._steam()
        if root is None:
            return {"steam": False, "playing": None, "downloading": [], "recent": []}
        manifests = self.manifests(root)
        names = {m["id"]: m["name"] for m in manifests}
        game = self.open_game(root)
        self._track(game, now)
        times = self.times(root)
        installed = [m for m in manifests if m["installed"]]
        recent = sorted(installed, key=lambda m: times.get(m["id"], (0, 0))[0], reverse=True)[:RECENT]
        return {
            "steam": True,
            "playing": {"id": game, "name": names.get(game, DEFAULT_NAME), "since": round(self._since)} if game else None,
            "downloading": [{"id": m["id"], "name": m["name"], "fraction": m["fraction"]}
                            for m in manifests if m["downloading"]],
            "recent": [{"id": m["id"], "name": m["name"], "minutes": times.get(m["id"], (0, 0))[1],
                        "last": times.get(m["id"], (0, 0))[0]} for m in recent],
        }


class Writer:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._last: dict | None = None
        self._written_at = 0.0

    def write(self, data: dict, now: float) -> bool:
        changed = data != self._last
        alive = bool(data.get("playing") or data.get("downloading")) and now - self._written_at >= HEARTBEAT_SECONDS
        if not (changed or alive):
            return False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({**data, "updated": round(now, 1)}, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, self.path)
        self._last = dict(data)
        self._written_at = now
        return True


def refresh(reader: Reader, writer: Writer, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    return writer.write(reader.read(now), now)
