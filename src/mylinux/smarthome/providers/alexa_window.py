from __future__ import annotations

import json
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk, WebKit2  # noqa: E402

from mylinux.smarthome.providers.alexa_account import LOGIN_SITE, code_from_url  # noqa: E402

NAVIGATIONS = (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION)


class SignInWindow:
    def __init__(self, url: str) -> None:
        self.result: dict = {}
        self._window = Gtk.Window(title="Entrar na Amazon · Alexa")
        self._window.set_default_size(480, 760)
        self._context = WebKit2.WebContext.new_ephemeral()
        view = WebKit2.WebView.new_with_context(self._context)
        self._window.add(view)
        view.connect("decide-policy", self._decide)
        self._window.connect("destroy", lambda *_: Gtk.main_quit())
        view.load_uri(url)
        self._window.show_all()

    def _decide(self, _view, decision, kind) -> bool:
        if kind not in NAVIGATIONS:
            return False
        code = code_from_url(decision.get_navigation_action().get_request().get_uri() or "")
        if code is None:
            return False
        decision.ignore()
        self._finish(code)
        return True

    def _finish(self, code: str) -> None:
        manager = self._context.get_website_data_manager().get_cookie_manager()

        def got(source, task) -> None:
            cookies = {}
            try:
                for cookie in source.get_cookies_finish(task) or []:
                    cookies[cookie.get_name()] = cookie.get_value()
            except GLib.Error:
                pass
            self.result = {"code": code, "cookies": cookies}
            self._window.destroy()

        manager.get_cookies(f"https://www.{LOGIN_SITE}/", None, got)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("uso: python -m mylinux.smarthome.providers.alexa_window <endereço do login>", file=sys.stderr)
        return 2
    window = SignInWindow(argv[1])
    Gtk.main()
    if not window.result.get("code"):
        return 1
    print(json.dumps(window.result), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
