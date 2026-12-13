from __future__ import annotations


def create_page(window):
    from mylinux.smarthome.page import SmartHomePage

    return SmartHomePage(window)


def watcher():
    from mylinux.smarthome.panel import SmartHomePanel

    return SmartHomePanel()


def needs_service() -> bool:
    from mylinux import shell

    if shell.installed_version() is None:
        return False
    from mylinux.bar import model

    return model.enabled("smarthome")


def shared():
    from mylinux.smarthome import registry

    return registry.shared()
