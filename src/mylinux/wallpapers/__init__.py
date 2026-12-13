from __future__ import annotations


def create_page(window):
    from mylinux.wallpapers.page import WallpapersPage

    return WallpapersPage(window)


def watcher():
    from mylinux.wallpapers.watch import RotationWatcher

    return RotationWatcher()


def needs_service() -> bool:
    from mylinux.wallpapers.config import WallConfig

    return WallConfig.load().rotate
