from __future__ import annotations

import math

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, Graphene, Gsk, Gtk, Pango  # noqa: E402

OK_COLOR = "#3a9a74"
WARN_COLOR = "#c88a2e"
CRIT_COLOR = "#c4475b"
WARN_FROM = 0.75
CRIT_FROM = 0.90
FALLBACK_ACCENT = "#3584e4"
FALLBACK_ICON = "application-x-executable-symbolic"
TRACK_ALPHA = 0.13


def rgba(color: str, alpha: float = 1.0) -> Gdk.RGBA:
    parsed = Gdk.RGBA()
    parsed.parse(color)
    parsed.alpha = alpha
    return parsed


def fade(color: Gdk.RGBA, alpha: float) -> Gdk.RGBA:
    faded = color.copy()
    faded.alpha = alpha
    return faded


def usage_color(frac: float) -> str:
    if frac >= CRIT_FROM:
        return CRIT_COLOR
    if frac >= WARN_FROM:
        return WARN_COLOR
    return OK_COLOR


def accent() -> Gdk.RGBA:
    try:
        return Adw.StyleManager.get_default().get_accent_color_rgba()
    except Exception:
        return rgba(FALLBACK_ACCENT)


def _color_or_accent(color: str | None) -> Gdk.RGBA:
    return rgba(color) if color else accent()


def _rect(x: float, y: float, w: float, h: float) -> Graphene.Rect:
    return Graphene.Rect().init(x, y, max(w, 0), max(h, 0))


def _rounded_path(x: float, y: float, w: float, h: float, r: float,
                  left: bool = True, right: bool = True) -> Gsk.Path:
    builder = Gsk.PathBuilder.new()
    if w <= 0 or h <= 0:
        return builder.to_path()
    r = max(min(r, w / 2, h / 2), 0.0)
    if r < 0.6:
        builder.add_rect(_rect(x, y, w, h))
        return builder.to_path()
    rl = r if left else 0.0
    rr = r if right else 0.0
    builder.move_to(x + rl, y)
    builder.line_to(x + w - rr, y)
    if rr:
        builder.svg_arc_to(rr, rr, 0.0, False, True, x + w, y + rr)
    builder.line_to(x + w, y + h - rr)
    if rr:
        builder.svg_arc_to(rr, rr, 0.0, False, True, x + w - rr, y + h)
    builder.line_to(x + rl, y + h)
    if rl:
        builder.svg_arc_to(rl, rl, 0.0, False, True, x, y + h - rl)
    builder.line_to(x, y + rl)
    if rl:
        builder.svg_arc_to(rl, rl, 0.0, False, True, x + rl, y)
    builder.close()
    return builder.to_path()


def _fill_rounded(snapshot: Gtk.Snapshot, x: float, y: float, w: float, h: float, r: float,
                  color: Gdk.RGBA, left: bool = True, right: bool = True) -> None:
    if w > 0 and h > 0:
        snapshot.append_fill(_rounded_path(x, y, w, h, r, left, right), Gsk.FillRule.WINDING, color)


def _arc_path(cx: float, cy: float, radius: float, value: float) -> Gsk.Path:
    builder = Gsk.PathBuilder.new()
    if value >= 0.9995:
        builder.add_circle(Graphene.Point().init(cx, cy), radius)
        return builder.to_path()
    end = -math.pi / 2 + 2 * math.pi * value
    builder.move_to(cx, cy - radius)
    builder.svg_arc_to(radius, radius, 0.0, value > 0.5, True,
                       cx + radius * math.cos(end), cy + radius * math.sin(end))
    return builder.to_path()


def _draw_centered_text(widget: Gtk.Widget, snapshot: Gtk.Snapshot, text: str,
                        size: float, cx: float, cy: float, color: Gdk.RGBA) -> None:
    layout = widget.create_pango_layout(text)
    layout.set_font_description(Pango.FontDescription(f"Bold {size:.0f}px"))
    width, height = layout.get_pixel_size()
    snapshot.save()
    snapshot.translate(Graphene.Point().init(cx - width / 2, cy - height / 2))
    snapshot.append_layout(layout, color)
    snapshot.restore()


class _SizedWidget(Gtk.Widget):
    __gtype_name__ = "MonitorSizedWidget"

    def __init__(self, min_width: int, height: int) -> None:
        super().__init__()
        self._min_width = min_width
        self._height = height

    def do_measure(self, orientation, _for_size):
        size = self._height if orientation == Gtk.Orientation.VERTICAL else self._min_width
        return size, size, -1, -1


class _RingArea(_SizedWidget):
    __gtype_name__ = "MonitorRingArea"

    def __init__(self, size: int) -> None:
        super().__init__(size, size)
        self.value = 0.0
        self.center = "—"
        self.color: str | None = None

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        radius = min(width, height) / 2
        thickness = max(8.0, radius * 0.22)
        ring = radius - thickness / 2 - 1
        if width <= 0 or height <= 0 or ring <= 0:
            return
        fg = self.get_color()
        cx, cy = width / 2, height / 2
        stroke = Gsk.Stroke.new(thickness)
        stroke.set_line_cap(Gsk.LineCap.ROUND)
        snapshot.append_stroke(_arc_path(cx, cy, ring, 1.0), stroke, fade(fg, TRACK_ALPHA))
        if self.value > 0.002:
            snapshot.append_stroke(_arc_path(cx, cy, ring, self.value), stroke, _color_or_accent(self.color))
        _draw_centered_text(self, snapshot, self.center, radius * 0.44, cx, cy, fg)


class RingGauge(Gtk.Box):
    def __init__(self, title: str, *, size: int = 116, subtitle: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.set_halign(Gtk.Align.CENTER)
        self.area = _RingArea(size)
        self.append(self.area)

        label = Gtk.Label(label=title)
        label.add_css_class("heading")
        self.append(label)

        self.sub = Gtk.Label(label=subtitle)
        self.sub.add_css_class("caption")
        self.sub.add_css_class("dim-label")
        self.sub.set_wrap(True)
        self.sub.set_justify(Gtk.Justification.CENTER)
        self.sub.set_max_width_chars(18)
        self.append(self.sub)

    def update(self, value: float, center: str, subtitle: str = "", color: str | None = None) -> None:
        self.area.value = max(0.0, min(1.0, value or 0.0))
        self.area.center = center
        self.area.color = color
        if subtitle:
            self.sub.set_label(subtitle)
        self.area.queue_draw()


class BarMeter(_SizedWidget):
    __gtype_name__ = "MonitorBarMeter"

    def __init__(self, height: int = 10, *, color: str | None = None, radius: float = 6.0) -> None:
        super().__init__(40, height)
        self.set_hexpand(True)
        self.set_valign(Gtk.Align.CENTER)
        self._value = 0.0
        self._color = color
        self._radius = radius

    def update(self, value: float, color: str | None = None) -> None:
        self._value = max(0.0, min(1.0, value or 0.0))
        if color:
            self._color = color
        self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        if width <= 0 or height <= 0:
            return
        _fill_rounded(snapshot, 0, 0, width, height, self._radius, fade(self.get_color(), TRACK_ALPHA))
        if self._value > 0:
            filled = max(width * self._value, min(height * 0.9, width))
            _fill_rounded(snapshot, 0, 0, filled, height, self._radius, _color_or_accent(self._color))


class StackedBar(_SizedWidget):
    __gtype_name__ = "MonitorStackedBar"

    GAP = 1.5

    def __init__(self, height: int = 26) -> None:
        super().__init__(80, height)
        self.set_hexpand(True)
        self._parts: list[tuple[float, str]] = []

    def set_parts(self, parts: list[tuple[float, str]]) -> None:
        self._parts = [(frac, color) for frac, color in parts if frac > 0]
        self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        if width <= 0 or height <= 0:
            return
        radius = height / 2
        _fill_rounded(snapshot, 0, 0, width, height, radius, fade(self.get_color(), 0.10))
        x = 0.0
        last = len(self._parts) - 1
        for index, (frac, color) in enumerate(self._parts):
            part = width * frac
            segment = max(part - self.GAP, 0.8) if index < last else max(part, 0.8)
            _fill_rounded(snapshot, x, 0, min(segment, width - x), height, radius, rgba(color),
                          left=index == 0, right=index == last)
            x += part


class Sparkline(_SizedWidget):
    __gtype_name__ = "MonitorSparkline"

    def __init__(self, points: int = 60, height: int = 42, color: str | None = None, fill: bool = True) -> None:
        super().__init__(80, height)
        self.set_hexpand(True)
        self._points = points
        self._values: list[float] = [0.0] * points
        self._color = color
        self._fill = fill

    def push(self, value: float) -> None:
        self._values.append(max(0.0, value))
        del self._values[:-self._points]
        self.queue_draw()

    def _line_points(self, width: float, height: float) -> list[tuple[float, float]]:
        peak = max(max(self._values), 0.0001)
        step = width / max(self._points - 1, 1)
        offset = width - step * (len(self._values) - 1)
        return [(offset + i * step, height - 2 - (v / peak) * (height - 5)) for i, v in enumerate(self._values)]

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        if width <= 0 or height <= 0:
            return
        snapshot.append_color(fade(self.get_color(), 0.08), _rect(0, height - 1, width, 1))
        if len(self._values) < 2:
            return
        color = _color_or_accent(self._color)
        points = self._line_points(width, height)
        if self._fill:
            area = Gsk.PathBuilder.new()
            area.move_to(points[0][0], height)
            for x, y in points:
                area.line_to(x, y)
            area.line_to(points[-1][0], height)
            area.close()
            snapshot.append_fill(area.to_path(), Gsk.FillRule.WINDING, fade(color, 0.16))
        line = Gsk.PathBuilder.new()
        line.move_to(*points[0])
        for x, y in points[1:]:
            line.line_to(x, y)
        stroke = Gsk.Stroke.new(1.8)
        stroke.set_line_join(Gsk.LineJoin.ROUND)
        stroke.set_line_cap(Gsk.LineCap.ROUND)
        snapshot.append_stroke(line.to_path(), stroke, color)


class CoreBars(_SizedWidget):
    __gtype_name__ = "MonitorCoreBars"

    def __init__(self, height: int = 54) -> None:
        super().__init__(80, height)
        self.set_hexpand(True)
        self._values: list[float] = []

    def update(self, values: list[float]) -> None:
        self._values = values
        self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        count = len(self._values)
        if count == 0 or width <= 0 or height <= 0:
            return
        track = fade(self.get_color(), TRACK_ALPHA)
        gap = 3.0 if count <= 32 else 2.0
        bar = max((width - gap * (count - 1)) / count, 1.5)
        radius = min(bar / 2, 3)
        for index, value in enumerate(self._values):
            x = index * (bar + gap)
            _fill_rounded(snapshot, x, 0, bar, height, radius, track)
            filled = max(height * max(0.0, min(1.0, value)), 2.0)
            _fill_rounded(snapshot, x, height - filled, bar, filled, radius, rgba(usage_color(value)))


class Swatch(_SizedWidget):
    __gtype_name__ = "MonitorSwatch"

    def __init__(self, color: str, size: int = 12) -> None:
        super().__init__(size, size)
        self.set_valign(Gtk.Align.CENTER)
        self._color = color

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        _fill_rounded(snapshot, 0, 0, self.get_width(), self.get_height(), 3, rgba(self._color))


def set_margins(widget: Gtk.Widget, margin: int) -> None:
    widget.set_margin_top(margin)
    widget.set_margin_bottom(margin)
    widget.set_margin_start(margin)
    widget.set_margin_end(margin)


def card(child: Gtk.Widget, *, padding: int = 14) -> Gtk.Widget:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.add_css_class("card")
    set_margins(child, padding)
    box.append(child)
    return box


def page_box(spacing: int = 16, top: int = 16) -> Gtk.Box:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    box.set_margin_top(top)
    box.set_margin_bottom(28)
    box.set_margin_start(14)
    box.set_margin_end(14)
    return box


def clear(box: Gtk.Box) -> None:
    child = box.get_first_child()
    while child is not None:
        following = child.get_next_sibling()
        box.remove(child)
        child = following


def tag(text: str) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.add_css_class("ml-monitor-tag")
    label.set_valign(Gtk.Align.CENTER)
    return label


def heading(text: str, level: int = 4) -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=0)
    label.add_css_class(f"title-{level}")
    return label


def dim(text: str, caption: bool = True) -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=0)
    label.add_css_class("dim-label")
    if caption:
        label.add_css_class("caption")
    label.set_wrap(True)
    label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    return label


def value_label(text: str) -> Gtk.Label:
    label = Gtk.Label(label=text, xalign=1)
    label.add_css_class("dim-label")
    label.add_css_class("numeric")
    return label


def set_icon(image: Gtk.Image, name: str) -> None:
    if name.startswith("/"):
        image.set_from_gicon(Gio.FileIcon.new(Gio.File.new_for_path(name)))
        return
    display = Gdk.Display.get_default()
    theme = Gtk.IconTheme.get_for_display(display) if display else None
    image.set_from_icon_name(name if name and theme and theme.has_icon(name) else FALLBACK_ICON)


def icon_image(name: str, size: int = 32) -> Gtk.Image:
    image = Gtk.Image()
    image.set_pixel_size(size)
    set_icon(image, name)
    return image


def bar_row(title: str, *, color: str | None = None) -> tuple[Gtk.Box, BarMeter, Gtk.Label]:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    name = Gtk.Label(label=title, xalign=0)
    name.add_css_class("body")
    name.set_hexpand(True)
    name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
    value = value_label("—")
    top.append(name)
    top.append(value)
    box.append(top)
    meter = BarMeter(color=color)
    box.append(meter)
    return box, meter, value


def group_row(child: Gtk.Widget, *, pad: int = 12) -> Adw.PreferencesRow:
    row = Adw.PreferencesRow(activatable=False, selectable=False)
    row.set_focusable(False)
    set_margins(child, pad)
    row.set_child(child)
    return row


def spinner_status_page(title: str, description: str) -> Adw.StatusPage:
    page = Adw.StatusPage(title=title, description=description)
    spinner = Gtk.Spinner(spinning=True)
    spinner.set_size_request(42, 42)
    page.set_child(spinner)
    return page
