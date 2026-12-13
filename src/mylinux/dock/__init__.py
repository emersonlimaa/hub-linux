from __future__ import annotations


def create_page(window):
    from mylinux.dock.page import DockPage

    return DockPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
