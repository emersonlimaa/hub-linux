from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango

from mylinux.claude.hook import VIA_RESUMED
from mylinux.claude.inbox import DELIVERED_STATE
from mylinux.claude.times import clock
from mylinux.claude.transcript import CLAUDE, FROM_MYLINUX, MAX_ITEMS, STEP, YOU

CSS = """
.ml-claude-dot { min-width: 8px; min-height: 8px; border-radius: 999px; background: alpha(currentColor, 0.35); }
.ml-claude-dot.on { background: @success_color; }
.ml-claude-who { font-weight: 600; }
.ml-claude-step { font-size: 0.9em; }
.ml-claude-reply textview { background: transparent; }
.ml-claude-reply { border-radius: 10px; background: alpha(currentColor, 0.06); padding: 6px 8px; }
"""

WHO = {YOU: "Você", FROM_MYLINUX: "Você, pelo MyLinux", CLAUDE: "Claude"}
STICK_US = 600_000
BOTTOM_SLACK = 40


def message_state(message: dict) -> str:
    if message.get("state") != DELIVERED_STATE:
        return "Esperando a sessão pegar"
    how = "numa rodada nova" if message.get("via") == VIA_RESUMED else "no Claude"
    return f"Entregue {how} às {clock(message.get('delivered'))}"


def _dot(on: bool) -> Gtk.Widget:
    dot = Gtk.Box(valign=Gtk.Align.CENTER)
    dot.add_css_class("ml-claude-dot")
    if on:
        dot.add_css_class("on")
    return dot


def _dim(label: Gtk.Label, *classes: str) -> Gtk.Label:
    label.add_css_class("dim-label")
    for css_class in classes:
        label.add_css_class(css_class)
    return label


def _step_line(item: dict) -> Gtk.Widget:
    line = Gtk.Box(spacing=8)
    icon = Gtk.Image(icon_name="utilities-terminal-symbolic", pixel_size=12)
    icon.add_css_class("dim-label")
    text = Gtk.Label(label=item.get("text", ""), xalign=0, ellipsize=Pango.EllipsizeMode.END, hexpand=True,
                     tooltip_text=item.get("text", ""))
    line.append(icon)
    line.append(_dim(text, "ml-claude-step"))
    line.append(_dim(Gtk.Label(label=clock(item.get("time"))), "caption"))
    return line


def _said(item: dict) -> list[Gtk.Widget]:
    head = Gtk.Box(spacing=8)
    who = Gtk.Label(label=WHO.get(item.get("type"), ""), xalign=0, hexpand=True)
    who.add_css_class("ml-claude-who")
    head.append(who)
    head.append(_dim(Gtk.Label(label=clock(item.get("time"))), "caption"))
    text = Gtk.Label(label=item.get("text", ""), xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                     selectable=True)
    return [head, text]


def item_row(item: dict) -> Gtk.ListBoxRow:
    step = item.get("type") == STEP
    margin = 4 if step else 8
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3, margin_top=margin, margin_bottom=margin,
                  margin_start=12, margin_end=12)
    for child in ([_step_line(item)] if step else _said(item)):
        box.append(child)
    return Gtk.ListBoxRow(activatable=False, selectable=False, child=box)


def _clear(listbox: Gtk.ListBox) -> None:
    while (child := listbox.get_first_child()) is not None:
        listbox.remove(child)


def _children(listbox: Gtk.ListBox) -> list[Gtk.Widget]:
    found = []
    child = listbox.get_first_child()
    while child is not None:
        found.append(child)
        child = child.get_next_sibling()
    return found


def _boxed_list() -> Gtk.ListBox:
    listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
    listbox.add_css_class("boxed-list")
    return listbox


class Conversation(Gtk.Box):
    def __init__(self, on_send) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._on_send = on_send
        self.generation = ""
        self.last = 0
        self._stick_until = 0
        self.append(self._build_history())
        self.append(Gtk.Separator())
        self.append(Adw.Clamp(child=self._build_reply_box(), maximum_size=900))
        self._sync_buttons()

    def _build_history(self) -> Gtk.Widget:
        self._items = _boxed_list()
        placeholder = Gtk.Label(label="Nada para mostrar ainda.", margin_top=14, margin_bottom=14)
        placeholder.add_css_class("dim-label")
        self._items.set_placeholder(placeholder)
        self._messages = _boxed_list()
        self._messages_title = Gtk.Label(label="Suas mensagens pelo MyLinux", xalign=0, margin_top=18, margin_bottom=6)
        self._messages_title.add_css_class("heading")
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=12, margin_bottom=12, margin_start=12,
                         margin_end=12)
        column.append(self._items)
        column.append(self._messages_title)
        column.append(self._messages)
        self._scroll = Gtk.ScrolledWindow(child=Adw.Clamp(child=column, maximum_size=900), vexpand=True,
                                          hscrollbar_policy=Gtk.PolicyType.NEVER)
        self._scroll.get_vadjustment().connect("changed", self._on_height)
        return self._scroll

    def _build_reply_box(self) -> Gtk.Widget:
        self._note = _dim(Gtk.Label(xalign=0, wrap=True), "caption")
        self._text = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, top_margin=2, bottom_margin=2, accepts_tab=False)
        self._text.get_buffer().connect("changed", lambda *_: self._sync_buttons())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self._text.add_controller(keys)
        typing = Gtk.ScrolledWindow(child=self._text, min_content_height=48, max_content_height=96,
                                    propagate_natural_height=True, hexpand=True)
        typing.add_css_class("ml-claude-reply")
        self._reply = Gtk.Button(label="Responder", tooltip_text="Ctrl+Enter")
        self._reply.add_css_class("suggested-action")
        self._reply.connect("clicked", lambda *_: self._send(follow=False))
        self._follow = Gtk.Button(label="Mandar seguir para outra coisa",
                                  tooltip_text="Pede para deixar o que está fazendo e passar para o que você escreveu")
        self._follow.connect("clicked", lambda *_: self._send(follow=True))
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        buttons.append(self._follow)
        buttons.append(self._reply)
        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=8, margin_bottom=10,
                         margin_start=12, margin_end=12)
        bottom.append(self._note)
        bottom.append(typing)
        bottom.append(buttons)
        return bottom

    def reset(self) -> None:
        self.generation, self.last = "", 0
        _clear(self._items)
        _clear(self._messages)
        self._messages_title.set_visible(False)

    def focus(self) -> None:
        self._text.grab_focus()

    def _at_bottom(self) -> bool:
        adjustment = self._scroll.get_vadjustment()
        return adjustment.get_value() + adjustment.get_page_size() >= adjustment.get_upper() - BOTTOM_SLACK

    def _show_items(self, items: list[dict], partial: bool) -> None:
        if not partial:
            _clear(self._items)
        for item in items:
            self._items.append(item_row(item))
        rows = _children(self._items)
        for row in rows[:-MAX_ITEMS] if len(rows) > MAX_ITEMS else []:
            self._items.remove(row)
        if items:
            self.last = items[-1]["n"]
        elif not partial:
            self.last = 0

    def _show_messages(self, messages: list[dict]) -> None:
        _clear(self._messages)
        self._messages_title.set_visible(bool(messages))
        for message in messages:
            row = Adw.ActionRow(title=GLib.markup_escape_text(message["text"]), subtitle=message_state(message),
                                title_lines=4)
            row.add_prefix(_dot(message.get("state") != DELIVERED_STATE))
            self._messages.append(row)

    def show(self, data: dict) -> None:
        self._note.set_label(data.get("delivery") or "")
        follow_bottom = self._at_bottom() or not self.last
        items = data.get("items") or []
        partial = bool(data.get("partial"))
        self._show_items(items, partial)
        self.generation = data.get("generation") or ""
        messages = data.get("messages") or []
        self._show_messages(messages)
        if follow_bottom and (items or messages or not partial):
            self._stick_until = GLib.get_monotonic_time() + STICK_US
            self._on_height(self._scroll.get_vadjustment())

    def _on_height(self, adjustment: Gtk.Adjustment) -> None:
        if GLib.get_monotonic_time() < self._stick_until:
            adjustment.set_value(adjustment.get_upper() - adjustment.get_page_size())

    def typed(self) -> str:
        buffer = self._text.get_buffer()
        return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False).strip()

    def _sync_buttons(self) -> None:
        has_text = bool(self.typed())
        self._reply.set_sensitive(has_text)
        self._follow.set_sensitive(has_text)

    def _on_key(self, _controller, keyval, _keycode, state) -> bool:
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and state & Gdk.ModifierType.CONTROL_MASK:
            self._send(follow=False)
            return True
        return False

    def _send(self, follow: bool) -> None:
        text = self.typed()
        if not text:
            return
        self._reply.set_sensitive(False)
        self._follow.set_sensitive(False)
        self._on_send(text, follow)

    def sent(self, ok: bool) -> None:
        if ok:
            self._text.get_buffer().set_text("")
        self._sync_buttons()
