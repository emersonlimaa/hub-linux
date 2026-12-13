from __future__ import annotations


def create_page(window):
    from mylinux.aura.page import AuraPage

    return AuraPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
