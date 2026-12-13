from __future__ import annotations


def create_page(window):
    from mylinux.servers.page import ServersPage

    return ServersPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
