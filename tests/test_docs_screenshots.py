from __future__ import annotations

import importlib.util
import random
import sys
import time
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = sys.modules.setdefault(spec.name, importlib.util.module_from_spec(spec))
    spec.loader.exec_module(module)
    return module


docs_screenshots = _load("docs_screenshots")
docs_demo = _load("docs_demo")

BACKGROUND = (10, 12, 16)
CONTENT = (200, 120, 40)


def _phone(blank: int) -> Image.Image:
    image = Image.new("RGB", (40, 100 + blank + 50), BACKGROUND)
    image.paste(CONTENT, (5, 20, 35, 100))
    image.paste(CONTENT, (5, 100 + blank, 35, 100 + blank + 40))
    return image


def test_a_long_empty_band_shrinks_and_keeps_the_bottom_bar():
    image = _phone(blank=600)
    collapsed = docs_screenshots.collapse_blank_band(image)
    assert collapsed.height < image.height
    assert collapsed.height >= 100 + docs_screenshots.BLANK_BAND_KEPT
    assert collapsed.getpixel((20, collapsed.height - 20)) == CONTENT
    assert collapsed.getpixel((20, 50)) == CONTENT


def test_a_short_empty_band_stays():
    image = _phone(blank=docs_screenshots.BLANK_BAND_KEPT // 2)
    assert docs_screenshots.collapse_blank_band(image).size == image.size


def test_a_large_png_is_quantized(tmp_path):
    rng = random.Random(1)
    noise = Image.frombytes("RGB", (400, 400), bytes(rng.randrange(256) for _ in range(400 * 400 * 3)))
    target = docs_screenshots.save_optimized(noise, tmp_path / "noise.png")
    with Image.open(target) as saved:
        assert saved.mode == "P"


def test_a_small_png_keeps_its_colors(tmp_path):
    target = docs_screenshots.save_optimized(Image.new("RGBA", (64, 64), (1, 2, 3, 255)), tmp_path / "plain.png")
    with Image.open(target) as saved:
        assert saved.mode == "RGBA"


def test_every_demo_server_has_a_status():
    servers = docs_demo.demo_servers()
    statuses = docs_demo.check_servers(servers)
    assert set(statuses) == {server.id for server in servers}
    assert all(status.is_on for status in statuses.values())


def test_the_demo_smart_home_lists_devices_from_three_connections(tmp_path):
    from mylinux.smarthome import registry, store

    path = tmp_path / "providers.json"
    store.write(path, [{"kind": kind, "config": {"id": kind, "name": name}} for kind, name in docs_demo.CONNECTIONS])
    listing = registry.SmartHome(path, kinds=docs_demo.demo_kinds()).list()
    assert listing["error"] is None
    assert {item["name"] for item in listing["devices"]} == {demo.device.name for demo in docs_demo.demo_devices()}
    assert len({device.provider for device in (demo.device for demo in docs_demo.demo_devices())}) == 3


def test_the_demo_claude_session_has_a_short_conversation():
    claude = docs_demo.DemoClaude(time.time())
    waiting = next(card for card in claude.sessions()["sessions"] if card["id"] == docs_demo.DemoClaude.WAITING)
    detail = claude.detail(waiting["id"])
    assert detail["items"][0]["type"] == "you"
    assert detail["items"][-1]["type"] == "claude"
    assert detail["delivery"]


def test_the_demo_today_summary_has_tasks_for_today():
    summary = docs_demo.today_summary(time.time())
    assert summary["total"] == len(summary["todo"])
    assert any(item["today"] for item in summary["todo"])
