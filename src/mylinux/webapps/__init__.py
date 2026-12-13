from __future__ import annotations


def create_page(window):
    from mylinux.webapps.page import WebAppsPage

    return WebAppsPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
