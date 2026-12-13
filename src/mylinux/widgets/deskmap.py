from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gdk, GdkPixbuf, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

from mylinux.mural.layout import Monitor, bounding_box
from mylinux.widgets import model

DRAG_THRESHOLD = 3
MARGIN = 24
SNAP_PX = 10
MIN_HIT_WIDTH, MIN_HIT_HEIGHT = 22, 18
WALLPAPER_PREVIEW_WIDTH = 1280
VERTICAL, HORIZONTAL = "v", "h"


@dataclass
class Drop:
    connector: str
    x: int
    y: int
    guides: tuple[tuple[str, float], ...]


def monitor_name(monitor: Monitor) -> str:
    return " ".join(p for p in (monitor.vendor, monitor.product) if p) or monitor.connector


def _rgba(spec: str, alpha: float | None = None) -> Gdk.RGBA:
    color = Gdk.RGBA()
    color.parse(spec)
    if alpha is not None:
        color.alpha = alpha
    return color


def _rect(x: float, y: float, w: float, h: float) -> Graphene.Rect:
    rect = Graphene.Rect()
    rect.init(x, y, w, h)
    return rect


def _rounded(x: float, y: float, w: float, h: float, r: float) -> Gsk.RoundedRect:
    rounded = Gsk.RoundedRect()
    rounded.init_from_rect(_rect(x, y, w, h), min(r, w / 2, h / 2))
    return rounded


def _point(x: float, y: float) -> Graphene.Point:
    point = Graphene.Point()
    point.init(x, y)
    return point


class DesktopMap(Gtk.Widget):
    def __init__(self, on_select, on_move, on_hint, on_focus) -> None:
        super().__init__()
        self._on_select = on_select
        self._on_move = on_move
        self._on_hint = on_hint
        self._on_focus = on_focus

        self.monitors: list[Monitor] = []
        self._textures: dict[str, Gdk.Texture] = {}
        self._widgets: list[model.Widget] = []
        self._sizes: dict[str, tuple[int, int]] = {}
        self._selected: str | None = None
        self._focus: str | None = None
        self._hover: str | None = None

        self._scale = 1.0
        self._offset = (0.0, 0.0)
        self._origin = (0, 0)
        self._dragging: str | None = None
        self._drop: Drop | None = None

        self.set_has_tooltip(True)
        self.connect("query-tooltip", self._tooltip)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", self._drag_end)
        self.add_controller(drag)

        double = Gtk.GestureClick()
        double.connect("pressed", self._clicked)
        self.add_controller(double)

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._motion)
        motion.connect("leave", lambda *_: self._set_hover(None))
        self.add_controller(motion)

        Adw.StyleManager.get_default().connect("notify::accent-color", lambda *_: self.queue_draw())

    def set_monitors(self, monitors: list[Monitor], wallpapers: dict[str, str]) -> None:
        self.monitors = monitors
        if self._focus not in {m.connector for m in monitors}:
            self._focus = None
        self.queue_resize()

        def load() -> None:
            for monitor in monitors:
                source = wallpapers.get(monitor.connector)
                if not source or not Path(source).is_file():
                    continue
                try:
                    pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(source, WALLPAPER_PREVIEW_WIDTH, -1, True)
                except GLib.Error:
                    continue
                GLib.idle_add(self._set_texture, monitor.connector, pixbuf)

        threading.Thread(target=load, daemon=True).start()

    def _set_texture(self, connector: str, pixbuf: GdkPixbuf.Pixbuf) -> bool:
        memory = Gdk.MemoryFormat.R8G8B8A8 if pixbuf.get_has_alpha() else Gdk.MemoryFormat.R8G8B8
        self._textures[connector] = Gdk.MemoryTexture.new(
            pixbuf.get_width(), pixbuf.get_height(), memory, pixbuf.read_pixel_bytes(), pixbuf.get_rowstride()
        )
        self.queue_draw()
        return GLib.SOURCE_REMOVE

    def set_widgets(self, widgets: list[model.Widget], sizes: dict, selected: str | None) -> None:
        self._widgets = list(widgets)
        self._sizes = sizes
        self._selected = selected
        self.queue_draw()

    def set_focus(self, connector: str | None) -> None:
        self._focus = connector
        self.queue_resize()

    @property
    def focus(self) -> str | None:
        return self._focus

    def _visible(self) -> list[Monitor]:
        if self._focus:
            return [m for m in self.monitors if m.connector == self._focus] or self.monitors
        return self.monitors

    def do_get_request_mode(self) -> Gtk.SizeRequestMode:
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            return (320, 1100, -1, -1)
        if not self.monitors or for_size <= 0:
            return (180, 320, -1, -1)
        _x, _y, box_w, box_h = bounding_box(self._visible())
        height = round(min(max(for_size * box_h / box_w, 160), 560))
        return (height, height, -1, -1)

    def _fit(self) -> None:
        width, height = self.get_width(), self.get_height()
        origin_x, origin_y, box_w, box_h = bounding_box(self._visible())
        self._scale = min(width / box_w, height / box_h) if box_w and box_h else 1.0
        self._offset = ((width - box_w * self._scale) / 2, (height - box_h * self._scale) / 2)
        self._origin = (origin_x, origin_y)

    def _to_map(self, x: float, y: float) -> tuple[float, float]:
        return (
            self._offset[0] + (x - self._origin[0]) * self._scale,
            self._offset[1] + (y - self._origin[1]) * self._scale,
        )

    def _monitor(self, connector: str) -> Monitor:
        return next((m for m in self.monitors if m.connector == connector), None) or next(
            (m for m in self.monitors if m.primary), self.monitors[0]
        )

    def _place(self, widget: model.Widget) -> tuple[Monitor, int, int]:
        if widget.id == self._dragging and self._drop is not None:
            return self._monitor(self._drop.connector), self._drop.x, self._drop.y
        return self._saved_place(widget)

    def _saved_place(self, widget: model.Widget) -> tuple[Monitor, int, int]:
        monitor = self._monitor(widget.monitor)
        width, height = model.size_of(widget, self._sizes)
        x, y = model.clamp(widget.x, widget.y, width, height, monitor.width, monitor.height)
        return monitor, x, y

    def _widget_rect(self, widget: model.Widget, saved: bool = False) -> tuple[float, float, float, float]:
        monitor, x, y = self._saved_place(widget) if saved else self._place(widget)
        width, height = model.size_of(widget, self._sizes)
        mx, my = self._to_map(monitor.x + x, monitor.y + y)
        return mx, my, max(width * self._scale, MIN_HIT_WIDTH), max(height * self._scale, MIN_HIT_HEIGHT)

    def _shown(self) -> list[model.Widget]:
        connectors = {m.connector for m in self._visible()}
        return [w for w in self._widgets if self._monitor(w.monitor).connector in connectors]

    def _hit(self, x: float, y: float) -> str | None:
        for widget in reversed(self._shown()):
            bx, by, bw, bh = self._widget_rect(widget)
            if bx <= x <= bx + bw and by <= y <= by + bh:
                return widget.id
        return None

    def _monitor_at(self, x: float, y: float) -> Monitor | None:
        for monitor in self._visible():
            mx, my = self._to_map(monitor.x, monitor.y)
            if mx <= x <= mx + monitor.width * self._scale and my <= y <= my + monitor.height * self._scale:
                return monitor
        return None

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        if not self.monitors:
            return
        self._fit()
        accent = Adw.StyleManager.get_default().get_accent_color_rgba()
        target = self._drop.connector if self._drop is not None else None

        for monitor in self._visible():
            self._draw_monitor(snapshot, monitor, accent, monitor.connector == target)

        if self._drop is not None:
            monitor = self._monitor(self._drop.connector)
            mx, my = self._to_map(monitor.x, monitor.y)
            for kind, value in self._drop.guides:
                self._draw_guide(snapshot, accent, monitor, kind, value)

        for widget in self._shown():
            if widget.id == self._dragging and self._drop is not None:
                ox, oy, ow, oh = self._widget_rect(widget, saved=True)
                snapshot.append_border(
                    _rounded(ox, oy, ow, oh, 5), [1, 1, 1, 1], [_rgba("white", 0.45)] * 4
                )
            self._draw_widget(snapshot, widget, accent)

    def _draw_guide(self, snapshot: Gtk.Snapshot, accent: Gdk.RGBA, monitor: Monitor, kind: str, value: float) -> None:
        mx, my = self._to_map(monitor.x, monitor.y)
        if kind == VERTICAL:
            snapshot.append_color(accent, _rect(mx + value * self._scale - 0.5, my, 1, monitor.height * self._scale))
        else:
            snapshot.append_color(accent, _rect(mx, my + value * self._scale - 0.5, monitor.width * self._scale, 1))

    def _draw_monitor(self, snapshot: Gtk.Snapshot, monitor: Monitor, accent: Gdk.RGBA, target: bool) -> None:
        x, y = self._to_map(monitor.x, monitor.y)
        w, h = monitor.width * self._scale, monitor.height * self._scale
        shape = _rounded(x, y, w, h, 8)

        snapshot.push_rounded_clip(shape)
        texture = self._textures.get(monitor.connector)
        if texture is not None:
            tw, th = texture.get_width(), texture.get_height()
            cover = max(w / tw, h / th)
            dw, dh = tw * cover, th * cover
            snapshot.append_texture(texture, _rect(x + (w - dw) / 2, y + (h - dh) / 2, dw, dh))
            snapshot.append_color(_rgba("black", 0.18), _rect(x, y, w, h))
        else:
            snapshot.append_color(_rgba("#3d3846"), _rect(x, y, w, h))
        snapshot.pop()

        border = accent if target else _rgba("white", 0.28)
        width = 3 if target else 1
        snapshot.append_border(shape, [width] * 4, [border] * 4)

        big = self._focus is not None
        text = ("★ " if monitor.primary else "") + monitor_name(monitor)
        if big or w > 150:
            text += f"  ·  {monitor.width}×{monitor.height}"
        background = accent if target else _rgba("black", 0.62)
        self._chip(snapshot, text, x + 8, y + 8, w - 16, background, bold=True, size=10 if big else 8.5)

    def _draw_widget(self, snapshot: Gtk.Snapshot, widget: model.Widget, accent: Gdk.RGBA) -> None:
        x, y, w, h = self._widget_rect(widget)
        selected = widget.id == self._selected or widget.id == self._dragging
        hover = widget.id == self._hover
        shape = _rounded(x, y, w, h, 6)

        fill = _rgba("black", 0.58)
        if selected:
            fill = Gdk.RGBA()
            fill.red, fill.green, fill.blue, fill.alpha = accent.red, accent.green, accent.blue, 0.88
        snapshot.push_rounded_clip(shape)
        snapshot.append_color(fill, _rect(x, y, w, h))
        snapshot.pop()
        line = 2 if selected or hover else 1
        snapshot.append_border(shape, [line] * 4, [_rgba("white", 0.95 if selected or hover else 0.5)] * 4)

        icon = 16 if h >= 30 and w >= 30 else 12
        show_text = w >= icon + 40
        icon_x = x + 7 if show_text else x + (w - icon) / 2
        icon_y = y + (h - icon) / 2 if h < 46 else y + 7
        self._icon(snapshot, model.ICONS[widget.type], icon_x, icon_y, icon)
        if show_text:
            layout = self._layout(widget.title, w - icon - 18, bold=selected, size=9)
            _tw, th = layout.get_pixel_size()
            snapshot.save()
            snapshot.translate(_point(icon_x + icon + 5, icon_y + (icon - th) / 2))
            snapshot.append_layout(layout, _rgba("white"))
            snapshot.restore()

    def _layout(self, text: str, max_width: float, bold: bool = False, size: float = 9) -> Pango.Layout:
        layout = self.create_pango_layout(text)
        font = Pango.FontDescription()
        font.set_size(int(size * Pango.SCALE))
        font.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
        layout.set_font_description(font)
        layout.set_width(max(1, int(max_width * Pango.SCALE)))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
        return layout

    def _chip(
        self, snapshot, text: str, x: float, y: float, max_width: float, background: Gdk.RGBA, bold=False, size=8.5
    ) -> None:
        if max_width < 24:
            return
        layout = self._layout(text, max_width - 12, bold=bold, size=size)
        tw, th = layout.get_pixel_size()
        snapshot.push_rounded_clip(_rounded(x, y, tw + 12, th + 4, 5))
        snapshot.append_color(background, _rect(x, y, tw + 12, th + 4))
        snapshot.pop()
        snapshot.save()
        snapshot.translate(_point(x + 6, y + 2))
        snapshot.append_layout(layout, _rgba("white"))
        snapshot.restore()

    def _icon(self, snapshot, name: str, x: float, y: float, size: int) -> None:
        theme = Gtk.IconTheme.get_for_display(self.get_display())
        paintable = theme.lookup_icon(name, None, size, self.get_scale_factor(), Gtk.TextDirection.NONE, 0)
        snapshot.save()
        snapshot.translate(_point(x, y))
        paintable.snapshot_symbolic(snapshot, size, size, [_rgba("white")])
        snapshot.restore()

    def _drag_begin(self, gesture, x, y) -> None:
        self._dragging = self._hit(x, y)
        self._drop = None
        if self._dragging is None:
            gesture.set_state(Gtk.EventSequenceState.DENIED)
            return
        self.set_cursor_from_name("grabbing")

    def _drag_update(self, gesture, dx, dy) -> None:
        if self._dragging is None or (abs(dx) <= DRAG_THRESHOLD and abs(dy) <= DRAG_THRESHOLD and self._drop is None):
            return
        widget = next(w for w in self._widgets if w.id == self._dragging)
        width, height = model.size_of(widget, self._sizes)
        monitor, x, y = self._saved_place(widget)

        abs_x = monitor.x + x + dx / self._scale
        abs_y = monitor.y + y + dy / self._scale
        center = (abs_x + width / 2, abs_y + height / 2)
        if self._focus:
            target = self._monitor(self._focus)
        else:
            target = next(
                (m for m in self.monitors if m.x <= center[0] < m.x + m.width and m.y <= center[1] < m.y + m.height),
                min(self.monitors, key=lambda m: _distance(center, m)),
            )
        rel_x, rel_y = model.clamp(
            round(abs_x - target.x), round(abs_y - target.y), width, height, target.width, target.height
        )
        rel_x, rel_y, guides = _snap(rel_x, rel_y, width, height, target, SNAP_PX / self._scale)
        self._drop = Drop(target.connector, rel_x, rel_y, guides)
        where = model.region(rel_x, rel_y, width, height, target.width, target.height)
        self._on_hint(f"Solte para ficar em {monitor_name(target)}, {where}")
        self.queue_draw()

    def _drag_end(self, _gesture, _dx, _dy) -> None:
        item_id, drop = self._dragging, self._drop
        self._dragging = None
        self._drop = None
        self.set_cursor_from_name("grab" if self._hover else None)
        if item_id is None:
            return
        self.queue_draw()
        if drop is None:
            self._on_select(item_id)
        else:
            self._on_move(item_id, drop.connector, drop.x, drop.y)

    def _clicked(self, gesture, n_press, x, y) -> None:
        if n_press != 2 or self._hit(x, y) is not None:
            return
        monitor = self._monitor_at(x, y)
        if monitor is not None:
            self._on_focus(None if self._focus else monitor.connector)

    def _motion(self, _controller, x, y) -> None:
        if self._dragging is None:
            self._set_hover(self._hit(x, y))

    def _set_hover(self, item_id: str | None) -> None:
        if item_id == self._hover:
            return
        self._hover = item_id
        if self._dragging is None:
            self.set_cursor_from_name("grab" if item_id else None)
        self.queue_draw()

    def _tooltip(self, _widget, x, y, _keyboard, tooltip) -> bool:
        item_id = self._hit(x, y)
        if item_id is None or self._dragging is not None:
            return False
        widget = next(w for w in self._widgets if w.id == item_id)
        monitor, rx, ry = self._place(widget)
        width, height = model.size_of(widget, self._sizes)
        where = model.region(rx, ry, width, height, monitor.width, monitor.height)
        tooltip.set_text(f"{widget.title}\n{monitor_name(monitor)}, {where}")
        return True


def _distance(point: tuple[float, float], monitor: Monitor) -> float:
    cx = min(max(point[0], monitor.x), monitor.x + monitor.width)
    cy = min(max(point[1], monitor.y), monitor.y + monitor.height)
    return (point[0] - cx) ** 2 + (point[1] - cy) ** 2


def _snap_spots(size: int, span: int) -> dict[int, float]:
    return {MARGIN: MARGIN, (span - size) // 2: span / 2, span - size - MARGIN: span - MARGIN}


def _snap_axis(value: int, spots: dict[int, float], reach: float) -> tuple[int, float | None]:
    for spot, line in spots.items():
        if spot >= 0 and abs(value - spot) <= reach:
            return spot, line
    return value, None


def _snap(x: int, y: int, width: int, height: int, monitor: Monitor, reach: float):
    x, line_x = _snap_axis(x, _snap_spots(width, monitor.width), reach)
    y, line_y = _snap_axis(y, _snap_spots(height, monitor.height), reach)
    guides = [(VERTICAL, line_x)] if line_x is not None else []
    if line_y is not None:
        guides.append((HORIZONTAL, line_y))
    return x, y, tuple(guides)
