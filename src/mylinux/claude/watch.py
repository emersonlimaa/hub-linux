from __future__ import annotations

import logging

from gi.repository import GLib

from mylinux.claude import sessions, settings

log = logging.getLogger("mylinux")

INTERVAL_SECONDS = 30
ALERT_SECONDS = 2


class ClaudeSessionsWatcher:
    def __init__(self) -> None:
        self._alert_error = ""

    def start(self) -> None:
        self._refresh_hook_script()
        GLib.timeout_add_seconds(INTERVAL_SECONDS, self._tick)
        GLib.timeout_add_seconds(ALERT_SECONDS, self._alerts)

    @staticmethod
    def _refresh_hook_script() -> None:
        try:
            script = settings.default_script()
            if script.exists():
                settings.copy_script(script)
        except OSError as exc:
            log.warning("claude: não atualizei o gancho: %s", exc)

    def _alerts(self) -> bool:
        from mylinux.claude import alerts, indicator

        try:
            found = alerts.shared().refresh()
            indicator.shared().want(bool(found))
            self._alert_error = ""
        except Exception as exc:
            if str(exc) != self._alert_error:
                log.error("claude: avisos: %s", exc)
            self._alert_error = str(exc)
        return GLib.SOURCE_CONTINUE

    def _tick(self) -> bool:
        try:
            claude = sessions.shared()
            if claude.inbox.root.is_dir():
                claude.tick()
        except Exception as exc:
            log.error("claude: %s", exc)
        return GLib.SOURCE_CONTINUE
