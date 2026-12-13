from __future__ import annotations

import threading
from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from mylinux.design.components import box, button, clear, label  # noqa: E402

WIDTH = 400
FOCUS_DELAY_MS = 120
ASK_REFRESH_MS = 1000
ASK_HISTORY = 10
SUGGESTIONS = 4


class Panel:
    def __init__(self, overlay: Gtk.Overlay) -> None:
        self.veil = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.CROSSFADE, transition_duration=200,
                                 visible=False)
        backdrop = Gtk.Box(css_classes=["ml-scrim"], hexpand=True, vexpand=True)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: self.close())
        backdrop.add_controller(click)
        self.veil.set_child(backdrop)
        self.veil.connect("notify::child-revealed", lambda *_: self._hide_when_closed(self.veil))
        overlay.add_overlay(self.veil)

        self.side = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_LEFT, transition_duration=260,
                                 halign=Gtk.Align.END, valign=Gtk.Align.FILL, visible=False)
        self.box = box(True, 0, "ml-panel")
        self.box.set_size_request(WIDTH, -1)
        self.side.set_child(self.box)
        self.side.connect("notify::child-revealed", lambda *_: self._hide_when_closed(self.side))
        overlay.add_overlay(self.side)
        self.name: str | None = None
        self._on_close = None
        self.scroller: Gtk.ScrolledWindow | None = None

    @property
    def is_open(self) -> bool:
        return self.name is not None

    def open(self, name: str, title: str, body: Gtk.Widget, footer: Gtk.Widget | None = None, on_close=None,
             focus: Gtk.Widget | None = None) -> None:
        if self._on_close is not None:
            self._on_close()
        self.name = name
        self._on_close = on_close
        clear(self.box)
        head = box(False, 10, "ml-panel-header")
        head.append(label(title, "ml-panel-title", hexpand=True))
        head.append(button(None, "x", "ml-icon-button", on_click=self.close, hint="Fechar (Esc)"))
        self.box.append(head)
        self.box.append(self._scroll(body))
        if footer is not None:
            footer.add_css_class("ml-panel-footer")
            self.box.append(footer)
        for revealer in (self.veil, self.side):
            revealer.set_visible(True)
            revealer.set_reveal_child(True)
        if focus is not None:
            GLib.timeout_add(FOCUS_DELAY_MS, lambda: (focus.grab_focus(), GLib.SOURCE_REMOVE)[1])

    def _scroll(self, body: Gtk.Widget) -> Gtk.ScrolledWindow:
        if self.scroller is not None:
            self.scroller.set_child(None)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                                      propagate_natural_height=False)
        body.add_css_class("ml-panel-body")
        if isinstance(body.get_parent(), Gtk.Viewport):
            body.get_parent().set_child(None)
        scroller.set_child(Gtk.Viewport(child=body, vscroll_policy=Gtk.ScrollablePolicy.NATURAL))
        self.scroller = scroller
        return scroller

    def close(self) -> None:
        if self.name is None:
            return
        self.name = None
        if self._on_close is not None:
            self._on_close()
            self._on_close = None
        self.veil.set_reveal_child(False)
        self.side.set_reveal_child(False)

    def _hide_when_closed(self, revealer: Gtk.Revealer) -> None:
        if not revealer.get_child_revealed() and self.name is None:
            revealer.set_visible(False)

    def scroll_to_end(self) -> None:
        def scroll() -> bool:
            if self.scroller is not None:
                adjustment = self.scroller.get_vadjustment()
                adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())
            return GLib.SOURCE_REMOVE

        GLib.timeout_add(80, scroll)
        GLib.timeout_add(300, scroll)


def run_in_background(work, then=None) -> None:
    def run() -> None:
        result = work()
        if then is not None:
            GLib.idle_add(lambda: (then(result), GLib.SOURCE_REMOVE)[1])

    threading.Thread(target=run, daemon=True).start()


SERVERS = "servers"


def open_server(window, server_id: str) -> None:
    window.show_page(SERVERS)
    page = window.feature_page(SERVERS)
    if page is not None:
        page.open_server(server_id)


def _clock(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000).strftime("%H:%M") if ms else ""


def _message(text: str, mine: bool, meta: str) -> Gtk.Widget:
    message = box(True, 4, "ml-message", "mine" if mine else "pc", halign=Gtk.Align.END if mine else Gtk.Align.START)
    bubble = Gtk.Label(label=text, wrap=True, xalign=0, max_width_chars=34, css_classes=["ml-bubble"],
                       selectable=not mine)
    bubble.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    message.append(bubble)
    if meta:
        message.append(Gtk.Label(label=meta, css_classes=["ml-message-meta"], xalign=1 if mine else 0))
    return message


def _request_meta(request) -> str:
    origin = "Celular" if request.source == "phone" else "Este PC"
    return f"{origin}{', por voz' if request.voice else ''} · {_clock(request.created)}"


def _request_reply(request) -> str:
    if request.state == "thinking":
        return "Pensando…" if request.agent else "Abrindo…"
    return request.reply or ", ".join(request.opened) or "Feito."


def _suggestion_texts() -> list[str]:
    texts = ["Apaga as luzes"]
    try:
        from mylinux.routines import model

        routines = model.load()
        if routines:
            texts.append(f"Começa a rotina {routines[0].name}")
    except Exception:  # noqa: BLE001
        pass
    texts += ["Abre o YouTube", "Quanto falta o download?"]
    return texts[:SUGGESTIONS]


class AskPanel:
    def __init__(self, window) -> None:
        from mylinux.ask.launcher import shared

        self.window = window
        self.requests = shared()
        self.timer = 0
        self.seen = None

        self.body = box(True, 14)
        self.suggestions = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=SUGGESTIONS,
                                       column_spacing=8, row_spacing=8, homogeneous=False)
        self.body.append(self.suggestions)
        self.conversation = box(True, 14)
        self.body.append(self.conversation)

        self.footer = box(False, 8, "ml-composer")
        self.entry = Gtk.Entry(placeholder_text="Peça ao PC ou à casa…", hexpand=True)
        self.entry.connect("activate", lambda *_: self.send())
        self.footer.append(self.entry)
        self.mic = button(None, "mic", "ml-icon-button", on_click=self.listen, hint="Ouvir o microfone do PC")
        self.footer.append(self.mic)
        self.footer.append(button(None, "send", "ml-icon-button", "tinted", "primary", on_click=self.send, hint="Pedir"))

    def open(self) -> None:
        self._suggest()
        self._show(force=True)
        self.window.panel.open("ask", "Pedir", self.body, self.footer, on_close=self._stop, focus=self.entry)
        self.window.panel.scroll_to_end()
        if not self.timer:
            self.timer = GLib.timeout_add(ASK_REFRESH_MS, self._tick)

    def _stop(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def _tick(self) -> bool:
        self._show()
        return True

    def _suggest(self) -> None:
        clear(self.suggestions)
        for text in _suggestion_texts():
            self.suggestions.append(button(text, None, "ml-suggestion", on_click=lambda t=text: self.send(t)))

    def _show(self, force: bool = False) -> None:
        try:
            items = list(reversed(self.requests.store.items(ASK_HISTORY)))
        except Exception:  # noqa: BLE001
            items = []
        signature = [(r.id, r.state, r.reply, tuple(r.opened)) for r in items]
        if signature == self.seen and not force:
            return
        self.seen = signature
        clear(self.conversation)
        if not items:
            self.conversation.append(label("Peça o que quiser: abrir um site, acender a luz, começar uma rotina.",
                                           "ml-row-subtitle", lines=3, wrap=True))
        for request in items:
            self.conversation.append(_message(request.text, True, _request_meta(request)))
            self.conversation.append(_message(_request_reply(request), False, ""))
        if not force:
            self.window.panel.scroll_to_end()

    def send(self, text: str | None = None) -> None:
        text = (text if text is not None else self.entry.get_text()).strip()
        if not text:
            return
        self.entry.set_text("")
        try:
            self.requests.ask(text, "pc")
        except Exception as exc:  # noqa: BLE001
            self.window.toast(str(exc))
            return
        self._show(force=True)
        self.window.panel.scroll_to_end()

    def listen(self) -> None:
        try:
            from mylinux.ask import voice

            if not voice.ready():
                self.window.toast("A voz do PC não está preparada: veja Acesso › Pedir e voz")
                return
            on = bool(voice.summary().get("on"))
            voice.set_enabled(not on)
            self.window.toast("Parou de ouvir o microfone" if on else "Ouvindo o microfone do PC")
        except Exception as exc:  # noqa: BLE001
            self.window.toast(f"Não deu para ligar a voz ({exc})")
