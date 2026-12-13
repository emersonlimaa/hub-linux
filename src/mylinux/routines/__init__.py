from __future__ import annotations


def create_page(window):
    from mylinux.routines.page import RoutinesPage

    return RoutinesPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
