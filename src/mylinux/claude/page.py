from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk

from mylinux.claude import sessions
from mylinux.claude.conversation import CSS, Conversation
from mylinux.claude.session_list import SessionList
from mylinux.claude.times import ago
from mylinux.ui import add_css

REFRESH_MS = 3000
LIST = "list"
EMPTY = "empty"
CONVERSATION = "conversation"
SOURCE = "pc"


def _subtitle(card: dict, *extra: str) -> str:
    return " · ".join(p for p in (card["folder"], card["state_text"], *extra) if p)


class ClaudePage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Claude", tag="claude")
        add_css(CSS)
        self._window = window
        self._claude = sessions.Claude()
        self._timer = 0
        self._loading = False
        self._open: dict | None = None

        self._list = SessionList(self._open_session, self._open_alerts)
        self._empty = Adw.StatusPage(
            icon_name="internet-chat-symbolic",
            title="Nenhuma sessão do Claude",
            description="As janelas do Claude Code abertas e as rodadas sem janela (claude -p) aparecem aqui.",
        )
        self._conversation = Conversation(self._send)
        self._stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self._stack.add_named(self._list, LIST)
        self._stack.add_named(self._empty, EMPTY)
        self._stack.add_named(self._conversation, CONVERSATION)
        self._banner = Adw.Banner(title=sessions.NO_HOOK)

        content = Adw.ToolbarView()
        content.add_top_bar(self._build_header())
        content.add_top_bar(self._banner)
        content.set_content(self._stack)
        self.set_child(content)

        self.connect("map", lambda *_: self._watch(True))
        self.connect("unmap", lambda *_: self._watch(False))
        self.connect("destroy", lambda *_: self._watch(False))

    def _build_header(self) -> Gtk.Widget:
        self._title = Adw.WindowTitle(title="Claude")
        self._back = Gtk.Button(icon_name="go-previous-symbolic", tooltip_text="Voltar à lista", visible=False)
        self._back.connect("clicked", lambda *_: self._close())
        header = Adw.HeaderBar(title_widget=self._title)
        header.pack_start(self._back)
        alerts = Gtk.Button(icon_name="preferences-system-notifications-symbolic",
                            tooltip_text="Avisos: luz âmbar e celular quando o Claude espera você")
        alerts.connect("clicked", lambda *_: self._open_alerts())
        header.pack_end(alerts)
        self._stack.connect("notify::visible-child-name",
                            lambda stack, _p: header.set_visible(stack.get_visible_child_name() != LIST))
        header.set_visible(self._stack.get_visible_child_name() != LIST)
        return header

    def _watch(self, on: bool) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if on:
            self._refresh()
            self._timer = GLib.timeout_add(REFRESH_MS, self._tick)

    def _tick(self) -> bool:
        self._refresh()
        return GLib.SOURCE_CONTINUE

    def _read(self, opened: str | None, since: int | None, generation: str | None) -> tuple[dict | None, str | None]:
        try:
            data = self._claude.detail(opened, since, generation) if opened else self._claude.sessions()
            return data, None
        except sessions.Refused as exc:
            return None, str(exc)
        except Exception as exc:
            return None, f"Não li as sessões: {exc}"

    def _refresh(self) -> None:
        if self._loading:
            return
        self._loading = True
        opened = self._open["id"] if self._open else None
        since, generation = (self._conversation.last, self._conversation.generation) if opened else (None, None)

        def work() -> None:
            data, error = self._read(opened, since, generation)
            GLib.idle_add(self._show, opened, data, error)

        threading.Thread(target=work, daemon=True, name="claude-page").start()

    def _show(self, opened: str | None, data: dict | None, error: str | None) -> bool:
        self._loading = False
        current = self._open["id"] if self._open else None
        if opened != current:
            return GLib.SOURCE_REMOVE
        if error:
            if opened:
                self._toast(error)
                self._close()
            return GLib.SOURCE_REMOVE
        if opened:
            self._show_detail(data)
        else:
            self._show_list(data)
        return GLib.SOURCE_REMOVE

    def _show_list(self, data: dict) -> None:
        alert = None if data.get("hook") else data.get("alert") or sessions.NO_HOOK
        if alert:
            self._banner.set_title(alert)
        self._banner.set_revealed(alert is not None)
        cards = data.get("sessions") or []
        if not cards:
            self._stack.set_visible_child_name(EMPTY)
            return
        self._stack.set_visible_child_name(LIST)
        self._list.show(cards)

    def _show_detail(self, data: dict) -> None:
        card = data["session"]
        self._open = card
        self._banner.set_revealed(False)
        self._title.set_title(card["name"])
        self._title.set_subtitle(_subtitle(card, ago(card.get("activity"))))
        self._conversation.show(data)

    def _open_session(self, card: dict) -> None:
        self._open = card
        self._conversation.reset()
        self._title.set_title(card["name"])
        self._title.set_subtitle(_subtitle(card))
        self._back.set_visible(True)
        self._stack.set_visible_child_name(CONVERSATION)
        self._loading = False
        self._refresh()
        self._conversation.focus()

    def _close(self) -> None:
        self._open = None
        self._back.set_visible(False)
        self._title.set_title("Claude")
        self._title.set_subtitle("")
        self._stack.set_visible_child_name(LIST if self._list.cards else EMPTY)
        self._loading = False
        self._refresh()

    def _send(self, text: str, follow: bool) -> None:
        if not self._open:
            self._conversation.sent(False)
            return
        session = self._open["id"]

        def work() -> None:
            try:
                result, ok = self._claude.reply(session, text, SOURCE, follow=follow)["message"], True
            except sessions.Refused as exc:
                result, ok = str(exc), False
            except Exception as exc:
                result, ok = f"Não mandei: {exc}", False
            GLib.idle_add(self._sent, result, ok)

        threading.Thread(target=work, daemon=True, name="claude-reply").start()

    def _sent(self, message: str, ok: bool) -> bool:
        self._conversation.sent(ok)
        self._toast(message)
        self._loading = False
        self._refresh()
        return GLib.SOURCE_REMOVE

    def _open_alerts(self) -> None:
        from mylinux.claude.alerts_page import AlertsDialog

        AlertsDialog(self._window).present(self._window)

    def _toast(self, message: str) -> None:
        if self._window is not None:
            self._window.toast(message)
