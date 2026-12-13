from __future__ import annotations


def create_page(window):
    from mylinux.remote.page import RemotePage

    return RemotePage(window)


def watcher():
    from mylinux.remote.watch import RemoteWatcher

    return RemoteWatcher()


def needs_service() -> bool:
    from mylinux.remote.config import RemoteConfig

    return RemoteConfig.load().enabled
