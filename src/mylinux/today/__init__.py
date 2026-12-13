from __future__ import annotations


def create_page(window):
    from mylinux.today.page import TodayPage

    return TodayPage(window)


def watcher():
    from mylinux.today.watch import Watcher

    return Watcher()


def needs_service() -> bool:
    return True
