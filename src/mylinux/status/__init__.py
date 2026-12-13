from __future__ import annotations


def create_page(window):
    from mylinux.status.page import StatusPage

    return StatusPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
