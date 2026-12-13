from __future__ import annotations


def create_page(window):
    from mylinux.alexa_bridge.page import AlexaBridgePage

    return AlexaBridgePage(window)


def watcher():
    from mylinux.alexa_bridge.service import AlexaBridge

    return AlexaBridge()


def needs_service() -> bool:
    from mylinux.alexa_bridge.settings import Settings

    return Settings.load().on
