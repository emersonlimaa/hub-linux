from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from mylinux.design import sizes  # noqa: E402
from mylinux.design.components import Block, Segments, Shrink, box, children, label  # noqa: E402

CONTENT = "content"
EDIT = "edit"


class Card:
    def __init__(self, card_sizes: sizes.CardSizes, card_id: str, block: Block, content: Gtk.Widget, name: str,
                 on_size) -> None:
        self.id = card_id
        self.block = block
        self.name = name
        self.choice: Segments | None = None
        self.current_label: Gtk.Label | None = None
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=150,
                               vexpand=True, interpolate_size=False)
        self.stack.add_named(content, CONTENT)
        self.stack.add_named(self._editor(card_sizes, on_size), EDIT)
        block.append(self.stack)
        self.root = Shrink(block)

    def _editor(self, card_sizes: sizes.CardSizes, on_size) -> Gtk.Box:
        editor = box(True, 8, valign=Gtk.Align.CENTER, halign=Gtk.Align.FILL, vexpand=True)
        fixed = sizes.is_fixed(self.id)
        if self.block.head is None or fixed:
            editor.append(label(self.name, "ml-sizes-name", xalign=0.5))
        if fixed:
            editor.append(label("Sempre na largura toda", "ml-sizes-current", xalign=0.5))
            return editor
        self.choice = Segments([(n, l) for n, l, _c in sizes.SIZES], card_sizes.current(self.id),
                               lambda size: on_size(self.id, size))
        editor.append(self._two_by_two(self.choice))
        self.current_label = label("", "ml-sizes-current", xalign=0.5)
        editor.append(self.current_label)
        self.refresh_selection(card_sizes)
        return editor

    @staticmethod
    def _two_by_two(segments: Segments) -> Gtk.Grid:
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=2, row_spacing=2,
                        halign=Gtk.Align.CENTER, css_classes=["ml-segments"])
        for i, option in enumerate(list(children(segments))):
            segments.remove(option)
            grid.attach(option, i % 2, i // 2, 1, 1)
        return grid

    def refresh_selection(self, card_sizes: sizes.CardSizes) -> None:
        if self.choice is None:
            return
        current = card_sizes.current(self.id)
        self.choice.select(current)
        default = "" if card_sizes.choice(self.id) else " · padrão"
        self.current_label.set_label(f"{sizes.label(current)} · {card_sizes.columns(self.id)} de "
                                     f"{sizes.COLUMNS}{default}")

    def set_editing(self, editing: bool) -> None:
        self.stack.set_visible_child_name(EDIT if editing else CONTENT)
        if self.block.action is not None:
            self.block.action.set_visible(not editing)
