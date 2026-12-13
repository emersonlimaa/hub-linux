from __future__ import annotations


def create_page(window):
    from mylinux.mural.page import MuralPage

    return MuralPage(window)


def watcher():
    from mylinux.mural.watch import Watcher

    return Watcher()


def needs_service() -> bool:
    from mylinux.mural.config import Config

    return Config.load().auto
