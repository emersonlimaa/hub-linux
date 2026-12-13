from __future__ import annotations


def create_page(window):
    from mylinux.transfer.page import TransferPage

    return TransferPage(window)


def watcher():
    from mylinux.transfer.watch import TransferWatcher

    return TransferWatcher()


def needs_service() -> bool:
    return True
