from __future__ import annotations


def create_page(window):
    from mylinux.looks.page import LooksPage

    return LooksPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
