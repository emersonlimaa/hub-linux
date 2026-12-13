from __future__ import annotations

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw

from mylinux import shell

MESSAGES = {
    shell.MISSING: (
        "Isto precisa da extensão do MyLinux no GNOME Shell.",
        "Instalar",
    ),
    shell.NEEDS_RELOGIN: (
        "Saia e entre na sessão uma vez para a extensão do MyLinux começar a funcionar. "
        "Depois disso, as atualizações entram sem sair.",
        "Sair da sessão",
    ),
    shell.RELOADING: (
        "A extensão do MyLinux está trocando para a versão nova.",
        "Tentar de novo",
    ),
    shell.FAILED: (
        "A versão nova da extensão do MyLinux não ligou; a anterior continua rodando.",
        "Tentar de novo",
    ),
    shell.DISABLED: (
        "A extensão do MyLinux está desligada.",
        "Ligar",
    ),
}

ACTIONS = {
    shell.MISSING: lambda: shell.install(),
    shell.NEEDS_RELOGIN: lambda: shell.logout(),
    shell.RELOADING: lambda: shell.reload(),
    shell.FAILED: lambda: shell.reload(),
    shell.DISABLED: lambda: shell.enable_extension(shell.UUID),
}


class ExtensionBanner:
    def __init__(self) -> None:
        self.widget = Adw.Banner()
        self.widget.connect("button-clicked", self._on_button)
        self.refresh()

    def refresh(self) -> None:
        self._state = shell.state()
        message = MESSAGES.get(self._state)
        self.widget.set_revealed(message is not None)
        if message:
            title, button = message
            self.widget.set_title(title)
            self.widget.set_button_label(button)

    def _on_button(self, _banner) -> None:
        action = ACTIONS.get(self._state)
        if action:
            action()
        self.refresh()
