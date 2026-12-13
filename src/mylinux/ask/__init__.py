from __future__ import annotations


def create_page(window):
    from mylinux.ask.page import AskPage

    return AskPage(window)


def watcher():
    from mylinux.ask.voice import Listener

    return Listener()


def needs_service() -> bool:
    from mylinux.ask.voice import VoiceSettings

    return VoiceSettings.load().on
