from __future__ import annotations


def create_page(window):
    from mylinux.home.page import HomePage

    return HomePage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
