from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from mylinux.smarthome import colors  # noqa: E402
from mylinux.smarthome.providers.base import COLOR, WHITE  # noqa: E402

_css_done = False


def css() -> None:
    global _css_done
    if _css_done:
        return
    rules = [".ml-smarthome-dot { min-width: 26px; min-height: 26px; padding: 0; border-radius: 999px; "
             "border: 1px solid alpha(currentColor, 0.25); }",
             ".ml-smarthome-dot.chosen { outline: 2px solid currentColor; outline-offset: 2px; }",
             ".ml-smarthome-choice-title { font-size: 0.9em; }"]
    rules += [f".ml-smarthome-color-{ident} {{ background: {hex_color}; }}" for ident, _name, hex_color in colors.PALETTE]
    rules += [f".ml-smarthome-white-{ident} {{ background: {hex_color}; }}" for ident, _n, _k, hex_color in colors.WHITES]
    provider = Gtk.CssProvider()
    provider.load_from_string("\n".join(rules))
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                              Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    _css_done = True


class _Circle(Gtk.DrawingArea):
    def __init__(self, size: int = 24) -> None:
        super().__init__(content_width=size, content_height=size)
        self._rgba = Gdk.RGBA()
        self._rgba.parse("#ffffff")
        self.set_draw_func(self._draw)

    def set_color(self, hex_color: str) -> None:
        self._rgba.parse(hex_color)
        self.queue_draw()

    def _draw(self, _area, cr, width: int, height: int) -> None:
        cr.arc(width / 2, height / 2, min(width, height) / 2, 0, 6.2832)
        cr.set_source_rgba(self._rgba.red, self._rgba.green, self._rgba.blue, 1)
        cr.fill()


def _title(text: str) -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=0)
    label.add_css_class("dim-label")
    label.add_css_class("ml-smarthome-choice-title")
    return label


def _dot(tooltip: str, css_class: str) -> Gtk.Button:
    button = Gtk.Button(tooltip_text=tooltip, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
    button.add_css_class("ml-smarthome-dot")
    button.add_css_class(css_class)
    return button


def _describe(value: str) -> tuple[str, str]:
    if value.startswith("#"):
        return value, f"{colors.label(colors.nearest(value))} ({value})"
    return colors.dot(value), f"{colors.label(value)} ({value.replace('_', ' ')})"


class ColorPicker(Gtk.Box):
    def __init__(self, on_pick, color: bool = True, white: bool = True) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=10, margin_bottom=12,
                         margin_start=12, margin_end=12)
        css()
        self._on_pick = on_pick
        self._buttons: dict[tuple[str, str], Gtk.Widget] = {}
        self._other_value: str | None = None
        self._other: Gtk.Button | None = None
        if color:
            self.append(_title("Cor"))
            self.append(self._color_flow())
        if white:
            self.append(_title("Branco"))
            self.append(self._white_box())

    def _color_flow(self) -> Gtk.FlowBox:
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, column_spacing=8, row_spacing=8,
                           min_children_per_line=6, max_children_per_line=12, homogeneous=True)
        for ident, name, _hex in colors.PALETTE:
            button = _dot(name, f"ml-smarthome-color-{ident}")
            button.connect("clicked", lambda *_a, v=ident: self._pick(COLOR, v))
            flow.append(button)
            self._buttons[(COLOR, ident)] = button
        self._other_circle = _Circle(24)
        self._other = Gtk.Button(child=self._other_circle, valign=Gtk.Align.CENTER, halign=Gtk.Align.CENTER)
        self._other.add_css_class("ml-smarthome-dot")
        self._other.connect("clicked", lambda *_a: self._other_value and self._pick(COLOR, self._other_value))
        flow.append(self._other)
        self._other_slot = self._other.get_parent()
        self._other_slot.set_visible(False)
        more = Gtk.Button(icon_name="color-select-symbolic", tooltip_text="Outra cor…", valign=Gtk.Align.CENTER,
                          halign=Gtk.Align.CENTER)
        more.add_css_class("circular")
        more.connect("clicked", lambda *_a: self._open_dialog())
        flow.append(more)
        return flow

    def _white_box(self) -> Gtk.Box:
        box = Gtk.Box(spacing=8)
        for ident, name, kelvin, _hex in colors.WHITES:
            button = _dot(f"{name} ({kelvin} K)", f"ml-smarthome-white-{ident}")
            button.connect("clicked", lambda *_a, v=ident: self._pick(WHITE, v))
            box.append(button)
            self._buttons[(WHITE, ident)] = button
        return box

    def _pick(self, action: str, value: str) -> None:
        self.select(action, value)
        self._on_pick(action, value)

    def _open_dialog(self) -> None:
        dialog = Gtk.ColorDialog(title="Outra cor", with_alpha=False)
        initial = Gdk.RGBA()
        initial.parse(_describe(self._other_value)[0] if self._other_value else "#40e0d0")

        def chosen(source, result) -> None:
            try:
                rgba = source.choose_rgba_finish(result)
            except Exception:  # noqa: BLE001
                return
            self._pick(COLOR, colors.hex_from_rgb(rgba.red * 255, rgba.green * 255, rgba.blue * 255))

        dialog.choose_rgba(self.get_root(), initial, None, chosen)

    def select(self, action: str | None, value: str | None) -> None:
        outside = action == COLOR and bool(value) and (COLOR, value) not in self._buttons
        if self._other is not None:
            self._show_other(value if outside else None)
        for key, button in self._buttons.items():
            if key == (action, value):
                button.add_css_class("chosen")
            else:
                button.remove_css_class("chosen")

    def _show_other(self, value: str | None) -> None:
        if value:
            self._other_value = value
            dot, tooltip = _describe(value)
            self._other_circle.set_color(dot)
            self._other.set_tooltip_text(tooltip)
            self._other.add_css_class("chosen")
        else:
            self._other.remove_css_class("chosen")
        self._other.set_visible(bool(self._other_value))
        self._other_slot.set_visible(bool(self._other_value))
