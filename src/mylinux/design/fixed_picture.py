from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402


class FixedPicture(Gtk.Picture):
    __gtype_name__ = "MyLinuxFixedPicture"

    def __init__(self, width: int, height: int, **properties) -> None:
        super().__init__(content_fit=Gtk.ContentFit.COVER, **properties)
        self._width = width
        self._height = height

    def do_measure(self, orientation, _for_size):
        size = self._width if orientation == Gtk.Orientation.HORIZONTAL else self._height
        return size, size, -1, -1
