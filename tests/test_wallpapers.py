import os
import time

import pytest
from PIL import Image

from mylinux.wallpapers import config as wall_config
from mylinux.wallpapers import online, shaped, watch


@pytest.fixture()
def folder(tmp_path):
    folder = tmp_path / "wallpapers"
    folder.mkdir()
    for index, name in enumerate(["b.jpg", "a.png", "c.webp"]):
        Image.new("RGB", (64, 36), (40 * index, 90, 160)).save(folder / name)
        stamp = time.time() - 100 + index
        os.utime(folder / name, (stamp, stamp))
    (folder / "readme.txt").write_text("não é imagem", encoding="utf-8")
    return folder


def test_images_lists_only_pictures_newest_first(folder):
    assert [p.name for p in wall_config.images(folder)] == ["c.webp", "a.png", "b.jpg"]
    assert wall_config.images(folder / "missing") == []


def test_next_image_in_name_order_and_never_repeats(folder):
    config = wall_config.WallConfig(folder=str(folder), shuffle=False)
    first = watch.next_image(config)
    assert first.name == "a.png"
    config.last_image = str(first)
    assert watch.next_image(config).name == "b.jpg"
    config.last_image = str(folder / "c.webp")
    assert watch.next_image(config).name == "a.png"

    config.shuffle = True
    for _ in range(10):
        assert str(watch.next_image(config)) != config.last_image


def test_collection_items(monkeypatch, tmp_path):
    monkeypatch.setattr(online, "CACHE_DIR", tmp_path)
    data = [
        {"filename": "neon city.png", "thumbnail": "thumbnails/thumb_neon city.webp", "resolution": "3840x2160"},
        {"noname": True},
    ]
    monkeypatch.setattr(online, "_get_json", lambda url: data)
    items = online.collection("naive")
    assert len(items) == 1
    item = items[0]
    assert item.full == "https://raw.githubusercontent.com/na-ive/wallpapers/main/neon%20city.png"
    assert item.thumb.endswith("/gh-pages/thumbnails/thumb_neon%20city.webp")
    assert item.filename == "naive-neon city.png"
    monkeypatch.setattr(online, "_get_json", lambda url: pytest.fail("fetched the list again"))
    assert online.fetch("naive", "neon") == items
    assert online.fetch("naive", "beach") == []


def test_wallhaven_keeps_only_sfw(monkeypatch):
    data = {
        "data": [
            {"id": "abc", "purity": "sfw", "path": "https://w.wallhaven.cc/full/ab/wallhaven-abc.jpg",
             "thumbs": {"small": "https://th.wallhaven.cc/small/ab/abc.jpg"}, "resolution": "1920x1080", "category": "general"},
            {"id": "nope", "purity": "sketchy", "path": "https://x/y.jpg", "thumbs": {}},
        ]
    }
    seen = {}
    monkeypatch.setattr(online, "_get_json", lambda url: seen.setdefault("url", url) and data)
    items = online.fetch("wallhaven-top", "mountain lake")
    assert [i.id for i in items] == ["wallhaven-abc"]
    assert items[0].filename == "wallhaven-abc.jpg"
    assert "purity=100" in seen["url"] and "q=mountain+lake" in seen["url"]


def test_shaped_wallpaper(tmp_path, monkeypatch):
    monkeypatch.setattr(shaped, "OUT_DIR", tmp_path / "wallpapers")
    monkeypatch.setattr(shaped, "_cleanup", lambda folder: None)
    source = tmp_path / "photo.png"
    Image.new("RGB", (300, 200), (220, 60, 40)).save(source)
    out = shaped.compose(source, "circle", 50, "dark", 400, 200)
    with Image.open(out) as image:
        assert image.size == (400, 200)
        center = image.getpixel((200, 100))
        corner = image.getpixel((2, 2))
    assert center == (220, 60, 40)
    assert corner != center and sum(corner) < 200
    assert shaped.compose(source, "circle", 50, "dark", 400, 200) == out


def test_collection_list_is_refetched_when_stale(monkeypatch, tmp_path):
    monkeypatch.setattr(online, "CACHE_DIR", tmp_path)
    cache = tmp_path / "list-blapples.json"
    cache.write_text('[{"filename": "old.png"}]', encoding="utf-8")
    stale = time.time() - online.LIST_CACHE_SECONDS - 10
    os.utime(cache, (stale, stale))
    monkeypatch.setattr(online, "_get_json", lambda url: [{"filename": "new.png"}])
    assert [i.id for i in online.collection("blapples")] == ["blapples-new"]


def test_shaped_wallpaper_shapes_skip_the_plain_rectangle():
    assert "none" not in shaped.SHAPES and "cookie" in shaped.SHAPES
    assert set(shaped.COLORS) == {"dark", "light", "vivid"}
