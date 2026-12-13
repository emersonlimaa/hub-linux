from __future__ import annotations


def create_page(window):
    from mylinux.screen.page import ScreenPage

    return ScreenPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
