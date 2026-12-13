from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from mylinux.paths import CACHE_DIR
from mylinux.wallpapers.thumbs import USER_AGENT

SOURCES = {
    "wallhaven-top": "Wallhaven: mais populares",
    "wallhaven-random": "Wallhaven: aleatórios",
    "wallhaven-latest": "Wallhaven: mais novos",
    "blapples": "Coleção Blapples",
    "naive": "Coleção NA-ive",
}

WALLHAVEN = "https://wallhaven.cc/api/v1/search"
WALLHAVEN_SORTING = {"wallhaven-top": "toplist", "wallhaven-random": "random", "wallhaven-latest": "date_added"}


@dataclass(frozen=True)
class Collection:
    listing: str
    thumb_base: str
    full_base: str


COLLECTIONS = {
    "blapples": Collection(
        "https://raw.githubusercontent.com/Blapples/wallpapers/main/wallpapers.json",
        "https://raw.githubusercontent.com/Blapples/wallpapers/main/",
        "https://raw.githubusercontent.com/Blapples/wallpapers/main/",
    ),
    "naive": Collection(
        "https://raw.githubusercontent.com/na-ive/wallpapers/gh-pages/wallpapers.json",
        "https://raw.githubusercontent.com/na-ive/wallpapers/gh-pages/",
        "https://raw.githubusercontent.com/na-ive/wallpapers/main/",
    ),
}
LIST_CACHE_SECONDS = 24 * 3600
PAGE_SIZE = 24


@dataclass(frozen=True)
class Item:
    id: str
    thumb: str
    full: str
    resolution: str
    name: str

    @property
    def filename(self) -> str:
        suffix = Path(urllib.parse.urlparse(self.full).path).suffix or ".jpg"
        return f"{self.id}{suffix}"


def _get_json(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def _quote_path(path: str) -> str:
    return "/".join(urllib.parse.quote(part) for part in path.split("/"))


def _wallhaven_item(raw: dict) -> Item | None:
    if not raw.get("path") or raw.get("purity") != "sfw":
        return None
    thumbs = raw.get("thumbs") or {}
    return Item(
        id=f"wallhaven-{raw['id']}",
        thumb=thumbs.get("small") or thumbs.get("large") or raw["path"],
        full=raw["path"],
        resolution=str(raw.get("resolution", "")),
        name=str(raw.get("category", "")),
    )


def wallhaven(sorting: str, query: str = "", page: int = 1) -> list[Item]:
    params = {"categories": "110", "purity": "100", "sorting": sorting, "atleast": "1920x1080", "page": str(page)}
    if query:
        params["q"] = query
        params["sorting"] = "relevance" if sorting == "toplist" else sorting
    data = _get_json(f"{WALLHAVEN}?{urllib.parse.urlencode(params)}")
    items = (_wallhaven_item(raw) for raw in data.get("data") or [])
    return [item for item in items if item is not None]


def _cached_listing(source: str, url: str):
    cache = CACHE_DIR / f"list-{source}.json"
    try:
        if time.time() - cache.stat().st_mtime < LIST_CACHE_SECONDS:
            return json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    data = _get_json(url)
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(data), encoding="utf-8")
    return data


def _collection_item(source: str, entry: Collection, raw) -> Item | None:
    filename = raw.get("filename") if isinstance(raw, dict) else None
    if not filename:
        return None
    thumb = raw.get("thumbnail") or raw.get("preview") or filename
    stem = Path(filename).stem
    return Item(
        id=f"{source}-{stem}",
        thumb=entry.thumb_base + _quote_path(thumb),
        full=entry.full_base + _quote_path(filename),
        resolution=str(raw.get("resolution", "")),
        name=stem.replace("-", " ").replace("_", " "),
    )


def collection(source: str) -> list[Item]:
    entry = COLLECTIONS[source]
    data = _cached_listing(source, entry.listing)
    items = (_collection_item(source, entry, raw) for raw in (data if isinstance(data, list) else []))
    return [item for item in items if item is not None]


def fetch(source: str, query: str = "", page: int = 1) -> list[Item]:
    if source in WALLHAVEN_SORTING:
        return wallhaven(WALLHAVEN_SORTING[source], query, page)
    items = collection(source)
    if query:
        words = query.lower().split()
        items = [i for i in items if all(w in i.name.lower() for w in words)]
    start = (page - 1) * PAGE_SIZE
    return items[start : start + PAGE_SIZE]


def download(item: Item, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / item.filename
    if target.exists():
        return target
    request = urllib.request.Request(item.full, headers={"User-Agent": USER_AGENT})
    temp = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(request, timeout=60) as response, temp.open("wb") as handle:
        while chunk := response.read(1 << 16):
            handle.write(chunk)
    temp.replace(target)
    return target
