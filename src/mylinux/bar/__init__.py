from __future__ import annotations


def create_page(window):
    from mylinux.bar.page import BarPage

    return BarPage(window)


def watcher():
    from mylinux.bar.watch import BarWatcher

    return BarWatcher()


def needs_service() -> bool:
    from mylinux import shell

    if shell.installed_version() is None:
        return False
    from mylinux.bar import model

    return bool(model.enabled_kinds() & set(model.WATCHED_MODULES))
