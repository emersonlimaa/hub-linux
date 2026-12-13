from __future__ import annotations


def create_page(window):
    from mylinux.widgets.page import WidgetsPage

    return WidgetsPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
