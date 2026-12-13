from __future__ import annotations

import logging
import random
import time
from pathlib import Path

from gi.repository import GLib

from mylinux.wallpapers.config import WallConfig, images

log = logging.getLogger("mylinux")

CHECK_SECONDS = 60


def _following(found: list[Path], last_image: str) -> Path:
    ordered = sorted(found, key=lambda p: p.name.lower())
    names = [str(p) for p in ordered]
    index = names.index(last_image) + 1 if last_image in names else 0
    return ordered[index % len(ordered)]


def next_image(config: WallConfig) -> Path | None:
    found = images(config.folder_path)
    if not found:
        return None
    if config.shuffle:
        return random.choice([p for p in found if str(p) != config.last_image] or found)
    return _following(found, config.last_image)


def change_now(config: WallConfig | None = None) -> Path | None:
    from mylinux.wallpapers.apply import set_everywhere

    config = config or WallConfig.load()
    image = next_image(config)
    if image is None:
        return None
    set_everywhere(image)
    config.last_image, config.last_change = str(image), time.time()
    config.save()
    return image


def _is_due(config: WallConfig) -> bool:
    return config.rotate and time.time() - config.last_change >= max(1, config.interval) * 60


class RotationWatcher:
    def start(self) -> None:
        GLib.timeout_add_seconds(CHECK_SECONDS, self._tick)

    def _tick(self) -> bool:
        try:
            config = WallConfig.load()
            if _is_due(config):
                image = change_now(config)
                if image is not None:
                    log.info("papel de parede trocado: %s", image.name)
        except Exception as exc:
            log.error("troca de papel de parede: %s", exc)
        return GLib.SOURCE_CONTINUE
