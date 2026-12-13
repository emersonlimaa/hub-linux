from __future__ import annotations

import math

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Adw, Gdk, Graphene, Gsk, Gtk, Pango  # noqa: E402

from mylinux.design import icons  # noqa: E402

HOT_FRACTION = 0.8
CURRENT = "current"


def _stroke(width: float) -> Gsk.Stroke:
    stroke = Gsk.Stroke.new(width)
    stroke.set_line_cap(Gsk.LineCap.ROUND)
    stroke.set_line_join(Gsk.LineJoin.ROUND)
    return stroke


class Icon(Gtk.Widget):
    __gtype_name__ = "MyLinuxIcon"

    def __init__(self, name: str, size: int = 20, **kwargs) -> None:
        super().__init__(**kwargs)
        self._name = name
        self._size = size
        self.add_css_class("ml-icon")
        self.set_valign(kwargs.get("valign", Gtk.Align.CENTER))
        self.set_halign(kwargs.get("halign", Gtk.Align.CENTER))

    def set_icon(self, name: str) -> None:
        if name != self._name:
            self._name = name
            self.queue_draw()

    def do_measure(self, _orientation, _for_size):
        return self._size, self._size, -1, -1

    def do_snapshot(self, snapshot) -> None:
        w, h = self.get_width(), self.get_height()
        side = min(w, h)
        if side <= 0:
            return
        color = self.get_color()
        snapshot.save()
        snapshot.translate(Graphene.Point().init((w - side) / 2, (h - side) / 2))
        snapshot.scale(side / icons.VIEWBOX, side / icons.VIEWBOX)
        stroke = _stroke(icons.STROKE_WIDTH)
        for path, fill in _gsk_shapes(self._name):
            if fill:
                snapshot.append_fill(path, Gsk.FillRule.WINDING, color)
            snapshot.append_stroke(path, stroke, color)
        snapshot.restore()


_PATHS: dict[str, list] = {}


def _gsk_path(ops) -> Gsk.Path:
    builder = Gsk.PathBuilder.new()
    for op in ops:
        if op[0] == "M":
            builder.move_to(op[1], op[2])
        elif op[0] == "L":
            builder.line_to(op[1], op[2])
        elif op[0] == "C":
            builder.cubic_to(*op[1:])
        else:
            builder.close()
    return builder.to_path()


def _gsk_shapes(name: str) -> list:
    if name not in _PATHS:
        _PATHS[name] = [(_gsk_path(ops), fill) for ops, fill in icons.shapes(name)]
    return _PATHS[name]


class RingDrawing(Gtk.Widget):
    __gtype_name__ = "MyLinuxRing"

    def __init__(self, size: int = 84, minimum: int = 56) -> None:
        super().__init__()
        self._size = size
        self._minimum = minimum
        self._value = 0.0
        self.add_css_class("ml-ring")

    def set_value(self, fraction: float) -> None:
        fraction = max(0.0, min(1.0, fraction))
        if abs(fraction - self._value) <= 0.001:
            return
        self._value = fraction
        if fraction >= HOT_FRACTION:
            self.add_css_class("hot")
        else:
            self.remove_css_class("hot")
        self.queue_draw()

    def do_measure(self, _orientation, _for_size):
        return self._minimum, self._size, -1, -1

    def do_snapshot(self, snapshot) -> None:
        w, h = self.get_width(), self.get_height()
        side = min(w, h)
        if side <= 0:
            return
        scale = side / 72
        cx, cy, r = w / 2, h / 2, 30 * scale
        stroke = Gsk.Stroke.new(7 * scale)
        stroke.set_line_cap(Gsk.LineCap.ROUND)
        track = Gdk.RGBA()
        track.parse("rgba(255,255,255,0.09)" if Adw.StyleManager.get_default().get_dark() else "rgba(15,23,42,0.08)")
        builder = Gsk.PathBuilder.new()
        builder.add_circle(Graphene.Point().init(cx, cy), r)
        snapshot.append_stroke(builder.to_path(), stroke, track)
        if self._value > 0.002:
            snapshot.append_stroke(self._value_path(cx, cy, r), stroke, self.get_color())

    def _value_path(self, cx: float, cy: float, r: float) -> Gsk.Path:
        builder = Gsk.PathBuilder.new()
        if self._value >= 0.9995:
            builder.add_circle(Graphene.Point().init(cx, cy), r)
        else:
            end = -math.pi / 2 + 2 * math.pi * self._value
            builder.move_to(cx, cy - r)
            builder.svg_arc_to(r, r, 0.0, self._value > 0.5, True, cx + r * math.cos(end), cy + r * math.sin(end))
        return builder.to_path()


class Ring(Gtk.Box):
    def __init__(self, name: str, size: int = 84) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.FILL)
        self.drawing = RingDrawing(size)
        self.number = Gtk.Label(label="—", css_classes=["ml-ring-value", "ml-num"])
        overlay = Gtk.Overlay(child=self.drawing, halign=Gtk.Align.FILL)
        overlay.add_overlay(self.number)
        self.number.set_halign(Gtk.Align.CENTER)
        self.number.set_valign(Gtk.Align.CENTER)
        self.append(overlay)
        self.name = label(name, "ml-ring-label", xalign=0.5)
        self.append(self.name)
        self.detail = label("", "ml-ring-detail", xalign=0.5, visible=False)
        self.append(self.detail)

    def show(self, fraction: float | None, hint: str = "", detail: str | None = None) -> None:
        if fraction is None:
            self.number.set_label("—")
            self.drawing.set_value(0)
        else:
            self.number.set_label(f"{round(fraction * 100)}%")
            self.drawing.set_value(fraction)
        self.set_tooltip_text(hint or None)
        if detail is not None:
            self.detail.set_label(detail)
            self.detail.set_visible(bool(detail))


class Shrink(Gtk.Widget):
    __gtype_name__ = "MyLinuxShrink"

    def __init__(self, child: Gtk.Widget) -> None:
        super().__init__()
        self.child = child
        child.set_parent(self)
        self.set_overflow(Gtk.Overflow.HIDDEN)

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            _minimum, natural, _b, _c = self.child.measure(orientation, for_size)
            return 0, natural, -1, -1
        if for_size >= 0:
            for_size = max(for_size, self.child.measure(Gtk.Orientation.HORIZONTAL, -1)[0])
        minimum, natural, _b, _c = self.child.measure(orientation, for_size)
        return minimum, natural, -1, -1

    def do_size_allocate(self, width, height, baseline) -> None:
        minimum = self.child.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
        self.child.allocate(max(width, minimum), height, baseline, None)

    def do_dispose(self) -> None:
        if self.child is not None and self.child.get_parent() is self:
            self.child.unparent()
        self.child = None


def label(text: str = "", *classes: str, xalign: float = 0, lines: int = 1, wrap: bool = False, **props) -> Gtk.Label:
    widget = Gtk.Label(label=text, xalign=xalign, css_classes=list(classes), **props)
    widget.set_ellipsize(Pango.EllipsizeMode.END)
    if wrap:
        widget.set_wrap(True)
        widget.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        widget.set_lines(lines)
    else:
        widget.set_single_line_mode(True)
    return widget


def box(vertical: bool = False, spacing: int = 0, *classes: str, **kwargs) -> Gtk.Box:
    orientation = Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL
    return Gtk.Box(orientation=orientation, spacing=spacing, css_classes=list(classes), **kwargs)


def button(text: str | None = None, icon: str | None = None, *classes: str, on_click=None, hint: str | None = None,
           icon_size: int = 18) -> Gtk.Button:
    widget = Gtk.Button(css_classes=list(classes))
    if icon and text:
        content = box(False, 8, halign=Gtk.Align.CENTER)
        content.append(Icon(icon, icon_size))
        content.append(Gtk.Label(label=text))
        widget.set_child(content)
    elif icon:
        widget.set_child(Icon(icon, icon_size))
    else:
        widget.set_label(text or "")
    if hint:
        widget.set_tooltip_text(hint)
    if on_click is not None:
        widget.connect("clicked", lambda *_: on_click())
    return widget


def tag(text: str, tone: str = "") -> Gtk.Label:
    return Gtk.Label(label=text, css_classes=["ml-tag"] + ([tone] if tone else []), valign=Gtk.Align.CENTER)


def dot(state: str = "") -> Gtk.Box:
    return Gtk.Box(css_classes=["ml-dot"] + ([state] if state else []), valign=Gtk.Align.CENTER,
                   halign=Gtk.Align.CENTER)


def info(text: str) -> Gtk.MenuButton:
    bubble = Gtk.Label(label=text, wrap=True, max_width_chars=36, xalign=0, margin_top=6, margin_bottom=6,
                       margin_start=8, margin_end=8)
    widget = Gtk.MenuButton(popover=Gtk.Popover(child=bubble), css_classes=["ml-info"], valign=Gtk.Align.CENTER,
                            tooltip_text="Saber mais")
    widget.set_child(Icon("info", 16))
    return widget


def set_current(widget: Gtk.Widget, current: bool) -> None:
    if current:
        widget.add_css_class(CURRENT)
    else:
        widget.remove_css_class(CURRENT)


def toggle_class(widget: Gtk.Widget, css_class: str, on: bool) -> None:
    if on:
        widget.add_css_class(css_class)
    else:
        widget.remove_css_class(css_class)


def _tap_controller(on_tap) -> Gtk.GestureClick:
    click = Gtk.GestureClick()
    click.connect("released", on_tap)
    return click


class Block(Gtk.Box):
    def __init__(self, title: str = "", icon: str = "", action: tuple[str, object] | None = None, explains: str = "",
                 on_tap=None, classes: tuple[str, ...] = ()) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12, css_classes=["ml-block", *classes])
        self.set_valign(Gtk.Align.FILL)
        self.head: Gtk.Box | None = None
        self.action: Gtk.Button | None = None
        if title:
            self.head = self._head(title, icon, action, explains)
            self.append(self.head)
        if on_tap is not None:
            self.add_css_class("tappable")
            self.set_cursor_from_name("pointer")
            self.add_controller(_tap_controller(lambda _g, _n, x, y: self._tapped(x, y, on_tap)))

    def _head(self, title: str, icon: str, action, explains: str) -> Gtk.Box:
        head = box(False, 8)
        head.set_size_request(-1, 24)
        if icon:
            head.append(Icon(icon, 18, css_classes=["ml-icon", "ml-dim"]))
        self.title = label(title, "ml-block-title")
        head.append(self.title)
        if explains:
            head.append(info(explains))
        head.append(Gtk.Box(hexpand=True))
        if action:
            self.action = button(action[0], None, "ml-action", on_click=action[1])
            self.action.set_valign(Gtk.Align.CENTER)
            head.append(self.action)
        return head

    def _tapped(self, x: float, y: float, on_tap) -> None:
        target = self.pick(x, y, Gtk.PickFlags.DEFAULT)
        while target is not None and target is not self:
            if isinstance(target, (Gtk.Button, Gtk.Scale, Gtk.Switch, Gtk.MenuButton)):
                return
            target = target.get_parent()
        on_tap()


class ListRow(Gtk.Box):
    def __init__(self, name: str, sub: str = "", data: Gtk.Widget | str | None = None, stripe: str | None = None,
                 icon: str = "", arrow: bool = False, on_tap=None, sub_lines: int = 1) -> None:
        super().__init__(spacing=12, css_classes=["ml-row"])
        if stripe is not None:
            self.append(Gtk.Box(css_classes=["ml-stripe"] + ([stripe] if stripe else [])))
        if icon:
            self.append(Icon(icon, 20, css_classes=["ml-icon", "ml-dim"]))
        texts = box(True, 2, hexpand=True, valign=Gtk.Align.CENTER)
        self.name = label(name, "ml-row-name", lines=2, wrap=True)
        texts.append(self.name)
        self.sub = label(sub, "ml-row-subtitle", lines=sub_lines, wrap=sub_lines > 1)
        self.sub.set_visible(bool(sub))
        texts.append(self.sub)
        self.append(texts)
        if isinstance(data, str):
            data = label(data, "ml-row-data")
        if data is not None:
            data.set_valign(Gtk.Align.CENTER)
            self.append(data)
        if arrow:
            self.append(Icon("arrow", 18, css_classes=["ml-icon", "ml-faint"]))
        if on_tap is not None:
            self.set_cursor_from_name("pointer")
            self.add_css_class("tappable")
            self.add_controller(_tap_controller(lambda *_: on_tap()))


def list_box(rows: list[Gtk.Widget]) -> Gtk.Box:
    container = box(True, 0, "ml-list")
    for row in rows:
        container.append(row)
    return container


class Segments(Gtk.Box):
    def __init__(self, options: list[tuple[str, str]], current: str | None, on_choose,
                 homogeneous: bool = False) -> None:
        super().__init__(spacing=2, css_classes=["ml-segments"], valign=Gtk.Align.CENTER, homogeneous=homogeneous)
        self._buttons: dict[str, Gtk.Button] = {}
        for value, text in options:
            widget = Gtk.Button(label=text)
            widget.connect("clicked", lambda _b, v=value: on_choose(v))
            self._buttons[value] = widget
            self.append(widget)
        self.select(current)

    def select(self, current: str | None) -> None:
        for value, widget in self._buttons.items():
            set_current(widget, value == current)


def children(widget: Gtk.Widget):
    child = widget.get_first_child()
    while child is not None:
        following = child.get_next_sibling()
        yield child
        child = following


def clear(container: Gtk.Widget) -> None:
    for child in list(children(container)):
        if isinstance(container, (Gtk.Box, Gtk.FlowBox)):
            container.remove(child)
        else:
            child.unparent()
