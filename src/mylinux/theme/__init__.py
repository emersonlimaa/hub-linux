from __future__ import annotations


def create_page(window):
    from mylinux.theme.page import ThemePage

    return ThemePage(window)


def watcher():
    from mylinux.theme.watch import Watcher

    return Watcher()


def needs_service() -> bool:
    from mylinux.theme.apply import State
    from mylinux.theme.config import ThemeConfig

    if not State.load().applied:
        return False
    config = ThemeConfig.load()
    targets = config.targets
    return config.follows_wallpaper or targets.gtk3 or targets.shell or targets.icons
