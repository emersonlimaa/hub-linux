from __future__ import annotations


def create_page(window):
    from mylinux.monitor.page import MonitorPage

    return MonitorPage(window)


def watcher():
    return None


def needs_service() -> bool:
    return False
