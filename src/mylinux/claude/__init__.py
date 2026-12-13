from __future__ import annotations


def create_page(window):
    from mylinux.claude.page import ClaudePage

    return ClaudePage(window)


def watcher():
    from mylinux.claude.watch import ClaudeSessionsWatcher

    return ClaudeSessionsWatcher()


def needs_service() -> bool:
    from mylinux.claude import settings

    return settings.installed_anywhere()
