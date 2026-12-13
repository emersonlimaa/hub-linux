from __future__ import annotations


def create_page(window):
    from mylinux.downloads.page import DownloadsPage

    return DownloadsPage(window)


def watcher():
    from mylinux.downloads.watch import DownloadsWatcher

    return DownloadsWatcher()


def needs_service() -> bool:
    from mylinux import shell

    if shell.installed_version() is None:
        return False
    from mylinux.bar import model

    return model.enabled("downloads")
