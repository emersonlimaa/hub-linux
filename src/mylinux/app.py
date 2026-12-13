from __future__ import annotations

import logging
import socket
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from mylinux import APP_ID, NAME  # noqa: E402
from mylinux.design import areas  # noqa: E402
from mylinux.design.components import Icon, box, button, children, dot, label, set_current, toggle_class  # noqa: E402
from mylinux.design.style import Visual  # noqa: E402
from mylinux.features import Feature, find  # noqa: E402
from mylinux.ui import add_css  # noqa: E402

log = logging.getLogger("mylinux")

WIDTH = 100_000
MARGIN = 16
NARROW = 1120
NARROW_CLASS = "narrow"
BAR_HEIGHT = 60
BAR_BOTTOM = 16
TOAST_GAP = 12
TOASTS_CSS = f"toastoverlay.ml-toasts > toast {{ margin-bottom: {BAR_HEIGHT + BAR_BOTTOM + TOAST_GAP}px; }}"
CONNECTIVITY_S = 30
SESSIONS_S = 15
MAX_SECTION_ICONS = 5
ASK = "ask"
CONNECTIVITY_TEXT = {
    Gio.NetworkConnectivity.FULL: "Na internet",
    Gio.NetworkConnectivity.LOCAL: "Sem internet",
}


class AreaPage(Gtk.Stack):
    def __init__(self, window: "Window", area: areas.Area) -> None:
        super().__init__(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=180, vexpand=True,
                         hexpand=True, css_classes=["ml-area"])
        self.area = area
        self.pages: dict[str, Gtk.Widget] = {}
        self.inner: dict[str, Gtk.Stack] = {}
        for section in area.sections:
            child = self._section_child(window, section)
            if child is not None:
                self.add_named(child, section.id)
        for feature_id, page in self.pages.items():
            _trim_headers(page)
            _widen(page)
            section = areas.section_of(area, feature_id)
            if section is not None and section.inner:
                _add_inner_switcher(page, section, self.inner[section.id])
        self.connect("notify::visible-child-name", lambda *_: window.section_changed(self))

    def _section_child(self, window: "Window", section: areas.Section) -> Gtk.Widget | None:
        feature = find(section.id)
        if feature is None:
            return None
        page = self._create(window, feature)
        if not section.inner:
            return page
        inner = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=200)
        inner.add_named(page, section.id)
        for inner_id, _label in section.inner:
            other = find(inner_id)
            if other is not None:
                inner.add_named(self._create(window, other), inner_id)
        self.inner[section.id] = inner
        return inner

    def _create(self, window: "Window", feature: Feature) -> Gtk.Widget:
        page = feature.load().create_page(window)
        self.pages[feature.id] = page
        return page

    def show(self, section: str, inner: str | None) -> None:
        if self.get_child_by_name(section) is not None:
            self.set_visible_child_name(section)
        if section in self.inner:
            self.inner[section].set_visible_child_name(inner or section)


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, start: str | None = None) -> None:
        super().__init__(application=app, title=NAME)
        self.set_default_size(1440, 900)
        self.set_size_request(760, 560)
        self.visual = Visual(self)
        self.narrow = False
        self._areas: dict[str, Gtk.Widget] = {}
        self._current_area: areas.Area | None = None
        self._waiting_sessions = 0
        self._tabs: dict[str, Gtk.Button] = {}
        self._tab_names: dict[str, Gtk.Widget] = {}
        self._section_buttons: dict[str, Gtk.Button] = {}

        self._bar = self._area_bar()
        main = box(True, 0, hexpand=True)
        main.append(Gtk.WindowHandle(child=self._top()))
        self._stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=160,
                                vexpand=True, margin_bottom=BAR_HEIGHT + BAR_BOTTOM + 8)
        main.append(self._stack)
        overlay = Gtk.Overlay(child=main)
        overlay.add_overlay(self._bar)
        from mylinux.design.dashboard import AskPanel, Panel

        self.panel = Panel(overlay)
        self.ask_panel = AskPanel(self)
        add_css(TOASTS_CSS)
        self._toasts = Adw.ToastOverlay(child=overlay, css_classes=["ml-toasts"])
        self.set_content(self._toasts)

        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(f"max-width: {NARROW - 1}px"))
        narrow.connect("apply", lambda *_: self._set_narrow(True))
        narrow.connect("unapply", lambda *_: self._set_narrow(False))
        self.add_breakpoint(narrow)
        self.add_controller(self._shortcuts())

        self._show_connectivity()
        Gio.NetworkMonitor.get_default().connect("network-changed", lambda *_: self._show_connectivity())
        GLib.timeout_add_seconds(CONNECTIVITY_S, lambda: (self._show_connectivity(), True)[1])
        self._count_waiting_sessions()
        GLib.timeout_add_seconds(SESSIONS_S, lambda: (self._count_waiting_sessions(), True)[1])
        self.show_page(start or areas.HOME)

    def _area_bar(self) -> Gtk.Box:
        bar = box(False, 2, "ml-navbar", halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=BAR_BOTTOM,
                  hexpand=False, vexpand=False)
        for area in areas.AREAS:
            bar.append(self._tab_button(area))
        bar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL, css_classes=["ml-navbar-separator"]))
        bar.append(self._tab_button(areas.SETTINGS))
        return bar

    def _top(self) -> Gtk.Box:
        top = box(False, 16, "ml-top")
        top.append(Gtk.WindowControls(side=Gtk.PackType.START, css_classes=["ml-window-buttons"],
                                      valign=Gtk.Align.CENTER))
        self._title = label("", "ml-title")
        self._title.set_ellipsize(0)
        top.append(self._title)
        self._sections = box(False, 2, "ml-sections", valign=Gtk.Align.CENTER)
        self._sections_scroller = Gtk.ScrolledWindow(child=self._sections, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                                     hscrollbar_policy=Gtk.PolicyType.EXTERNAL,
                                                     propagate_natural_width=True, min_content_width=80,
                                                     valign=Gtk.Align.CENTER, hexpand=False)
        top.append(self._sections_scroller)
        self._edit = button("Editar", "pencil", "ml-button", "small", on_click=lambda: self.edit_home(True),
                            hint="Mudar o tamanho dos cartões", icon_size=16)
        self._reset = button("Voltar ao padrão", None, "ml-button", "small", "text", on_click=self._reset_home_sizes)
        self._done = button("Pronto", None, "ml-button", "small", "primary", on_click=lambda: self.edit_home(False))
        for widget in (self._edit, self._reset, self._done):
            widget.set_valign(Gtk.Align.CENTER)
            top.append(widget)
        top.append(Gtk.Box(hexpand=True))
        top.append(self._chip_button())
        top.append(self._ask_button())
        top.append(Gtk.WindowControls(side=Gtk.PackType.END, css_classes=["ml-window-buttons"],
                                      valign=Gtk.Align.CENTER))
        return top

    def _chip_button(self) -> Gtk.Button:
        self._chip = Gtk.Button(css_classes=["ml-chip"], valign=Gtk.Align.CENTER, tooltip_text="O PC agora (Status)")
        content = box(False, 8)
        self._chip_dot = dot()
        content.append(self._chip_dot)
        self._chip_text = Gtk.Label(label="")
        content.append(self._chip_text)
        self._chip.set_child(content)
        self._chip.connect("clicked", lambda *_: self.show_page("status"))
        return self._chip

    def _ask_button(self) -> Gtk.Button:
        self._ask = Gtk.Button(css_classes=["ml-command-mini"], valign=Gtk.Align.CENTER, hexpand=False,
                               tooltip_text="Pedir ao PC (Ctrl+K)")
        content = box(False, 10)
        content.append(Icon("search", 18))
        self._ask_text = Gtk.Label(label="Pedir…", xalign=0, hexpand=True)
        content.append(self._ask_text)
        content.append(Gtk.Label(label="Ctrl K", css_classes=["ml-kbd"], valign=Gtk.Align.CENTER))
        self._ask.set_child(content)
        self._ask.connect("clicked", lambda *_: self.open_ask())
        return self._ask

    def _shortcuts(self) -> Gtk.ShortcutController:
        shortcuts = Gtk.ShortcutController(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        shortcuts.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("<Control>k"),
                                            action=Gtk.CallbackAction.new(lambda *_: (self.open_ask(), True)[1])))
        shortcuts.add_shortcut(Gtk.Shortcut(trigger=Gtk.ShortcutTrigger.parse_string("Escape"),
                                            action=Gtk.CallbackAction.new(self._on_escape)))
        return shortcuts

    def _tab_button(self, area: areas.Area) -> Gtk.Button:
        tab = Gtk.Button(css_classes=["ml-tab"], tooltip_text=area.title)
        content = box(False, 8, halign=Gtk.Align.CENTER)
        content.append(Icon(area.icon, 20))
        name = label(area.title)
        content.append(name)
        self._tab_names[area.id] = name
        if area.id == "work":
            self._count = Gtk.Label(css_classes=["ml-badge"], visible=False, valign=Gtk.Align.CENTER)
            content.append(self._count)
        tab.set_child(content)
        tab.connect("clicked", lambda *_: self.show_page(area.section_ids[0] if area.sections else area.id))
        self._tabs[area.id] = tab
        return tab

    def _show_tab_names(self) -> None:
        current = self._current_area.id if self._current_area is not None else None
        for area_id, name in self._tab_names.items():
            name.set_visible(not self.narrow or area_id == current)

    def _set_narrow(self, narrow: bool) -> None:
        self.narrow = narrow
        toggle_class(self._bar, NARROW_CLASS, narrow)
        toggle_class(self._ask, NARROW_CLASS, narrow)
        self._ask_text.set_visible(not narrow)
        self._chip.set_visible(not narrow)
        self._show_tab_names()
        self._show_count()
        for area_page in self._areas.values():
            for page in getattr(area_page, "pages", {}).values():
                if hasattr(page, "set_narrow"):
                    page.set_narrow(narrow)
        settings = self._areas.get(areas.SETTINGS.id)
        if settings is not None:
            settings.set_narrow(narrow)

    def _show_connectivity(self) -> None:
        from mylinux.home import readings
        from mylinux.home.format import short_duration

        connectivity = Gio.NetworkMonitor.get_default().get_connectivity()
        online = connectivity == Gio.NetworkConnectivity.FULL
        self._chip_text.set_label(CONNECTIVITY_TEXT.get(connectivity, "Internet limitada"))
        self._chip.set_tooltip_text(f"{socket.gethostname()} · ligado há {short_duration(readings.uptime())} "
                                    "(abre o Status)")
        toggle_class(self._chip_dot, "warning", not online)

    def _count_waiting_sessions(self) -> None:
        def read() -> None:
            from mylinux.home import readings

            count = readings.waiting_claude_sessions()
            GLib.idle_add(lambda: (self._show_count(count), GLib.SOURCE_REMOVE)[1])

        threading.Thread(target=read, daemon=True).start()

    def _show_count(self, count: int | None = None) -> None:
        if count is not None:
            self._waiting_sessions = count
        count = self._waiting_sessions
        self._count.set_label(str(count))
        self._count.set_visible(bool(count) and not self.narrow)
        waiting = "sessão espera" if count == 1 else "sessões esperam"
        self._tabs["work"].set_tooltip_text(f"Trabalho: {count} {waiting} você" if count else "Trabalho")

    def _area_page(self, area: areas.Area) -> Gtk.Widget:
        page = self._areas.get(area.id)
        if page is not None:
            return page
        if area.id == areas.SETTINGS.id:
            from mylinux.design.settings import SettingsPage

            page = SettingsPage(self)
            page.set_narrow(self.narrow)
        else:
            page = AreaPage(self, area)
            home = page.pages.get(areas.HOME)
            if home is not None:
                home.on_editing_changed = lambda _editing: self._show_home_buttons()
            for section_page in page.pages.values():
                if hasattr(section_page, "set_narrow"):
                    section_page.set_narrow(self.narrow)
        self._areas[area.id] = page
        self._stack.add_named(page, area.id)
        return page

    def show_page(self, feature_id: str) -> None:
        area, section, inner = areas.place(feature_id) or areas.place(areas.HOME)
        if self.panel.is_open:
            self.panel.close()
        page = self._area_page(area)
        if isinstance(page, AreaPage):
            page.show(section, inner)
        changed = self._current_area is not area
        self._current_area = area
        self._stack.set_visible_child(page)
        for area_id, tab in self._tabs.items():
            set_current(tab, area_id == area.id)
        self._show_tab_names()
        if changed:
            self._build_section_buttons(area)
            home = self.home_if_open()
            if home is not None and area.id != areas.HOME and home.editing:
                home.set_editing(False)
        self.section_changed(page)
        if changed and area.id == areas.HOME:
            self._animate_entry(self.home_if_open())

    def _build_section_buttons(self, area: areas.Area) -> None:
        for child in list(children(self._sections)):
            self._sections.remove(child)
        self._section_buttons = {}
        with_icons = len(area.sections) <= MAX_SECTION_ICONS
        for section in area.sections if len(area.sections) > 1 else ():
            widget = button(section.label, section.icon if with_icons else None,
                            on_click=lambda s=section.id: self.show_page(s))
            self._section_buttons[section.id] = widget
            self._sections.append(widget)
        self._sections_scroller.set_visible(bool(self._section_buttons))

    def section_changed(self, page: Gtk.Widget) -> None:
        if page is not self._stack.get_visible_child():
            return
        area = self._current_area
        current = page.get_visible_child_name() if isinstance(page, AreaPage) else None
        for section_id, widget in self._section_buttons.items():
            set_current(widget, section_id == current)
        on_home = area is not None and area.id == areas.HOME
        if on_home:
            from mylinux.home.format import greeting

            self._title.set_label(greeting())
        elif area is not None:
            self._title.set_label(area.title)
        self.set_title(NAME if area is None or on_home else f"{NAME} · {area.title}")
        self._show_home_buttons()

    def _animate_entry(self, home) -> None:
        if home is None:
            return
        home.grid.remove_css_class("ml-enter")
        GLib.timeout_add(16, lambda: (home.grid.add_css_class("ml-enter"), GLib.SOURCE_REMOVE)[1])

    def feature_page(self, feature_id: str):
        place = areas.place(feature_id)
        page = self._areas.get(place[0].id) if place else None
        return page.pages.get(feature_id) if isinstance(page, AreaPage) else None

    def home_if_open(self):
        return self.feature_page(areas.HOME)

    def edit_home(self, editing: bool) -> None:
        home = self.home_if_open()
        if home is not None:
            home.set_editing(editing)

    def _reset_home_sizes(self) -> None:
        home = self.home_if_open()
        if home is not None:
            home.reset_sizes()

    def _show_home_buttons(self) -> None:
        home = self.home_if_open()
        on_home = self._current_area is not None and self._current_area.id == areas.HOME and home is not None
        editing = on_home and home.editing
        self._edit.set_visible(on_home and not editing)
        self._reset.set_visible(editing)
        self._done.set_visible(editing)
        if editing:
            self._reset.set_sensitive(home.sizes.changed())

    def refresh_home(self) -> None:
        home = self.home_if_open()
        if home is not None:
            home.refresh()

    def open_ask(self) -> None:
        if self.panel.name == ASK:
            self.ask_panel.entry.grab_focus()
            return
        self.ask_panel.open()

    def _on_escape(self, *_args) -> bool:
        if self.panel.is_open:
            self.panel.close()
            return True
        home = self.home_if_open()
        if home is not None and home.editing:
            home.set_editing(False)
            return True
        return False

    def forget_pages(self, keep: str) -> None:
        place = areas.place(keep)
        kept = place[0].id if place else None
        for area_id in [i for i in self._areas if i != kept]:
            page = self._areas.pop(area_id)
            if page is self._stack.get_visible_child():
                self._areas[area_id] = page
                continue
            self._stack.remove(page)

    def toast(self, message: str) -> None:
        self._toasts.add_toast(Adw.Toast(title=message, timeout=3))


def _descendants(widget: Gtk.Widget):
    for child in children(widget):
        yield child
        yield from _descendants(child)


def _page_toolbar(page: Gtk.Widget) -> Adw.ToolbarView | None:
    toolbar = page.get_child() if isinstance(page, Adw.NavigationPage) else None
    if toolbar is not None and not isinstance(toolbar, Adw.ToolbarView):
        toolbar = next((w for w in _descendants(toolbar) if isinstance(w, Adw.ToolbarView)), None)
    return toolbar if isinstance(toolbar, Adw.ToolbarView) else None


_ACTION_WIDGETS = (Gtk.Button, Gtk.MenuButton, Gtk.ToggleButton, Gtk.Switch, Gtk.DropDown, Adw.SplitButton, Gtk.Entry,
                   Gtk.SearchEntry, Adw.ToggleGroup, Adw.InlineViewSwitcher, Adw.ViewSwitcher, Gtk.StackSwitcher,
                   Gtk.Spinner, Adw.Spinner)


def _outside(widget: Gtk.Widget, content: Gtk.Widget | None) -> bool:
    return content is None or not (widget is content or widget.is_ancestor(content))


def _trim_headers(page: Gtk.Widget) -> None:
    for header in _descendants(page):
        if isinstance(header, Adw.HeaderBar):
            header.set_show_start_title_buttons(False)
            header.set_show_end_title_buttons(False)
    toolbar = _page_toolbar(page)
    if toolbar is None:
        return
    content = toolbar.get_content()
    for header in _descendants(toolbar):
        if not isinstance(header, Adw.HeaderBar) or not _outside(header, content):
            continue
        title = header.get_title_widget()
        if title is None or isinstance(title, Adw.WindowTitle):
            header.set_show_title(False)
            has_action = any(isinstance(w, _ACTION_WIDGETS) and not _inside_window_controls(w, header)
                             for w in _descendants(header))
            if not has_action:
                header.set_visible(False)


def _inside_window_controls(widget: Gtk.Widget, until: Gtk.Widget) -> bool:
    parent = widget.get_parent()
    while parent is not None and parent is not until:
        if isinstance(parent, Gtk.WindowControls) or parent.__gtype__.name == "AdwBackButton":
            return True
        parent = parent.get_parent()
    return False


def _add_inner_switcher(page: Gtk.Widget, section: areas.Section, inner: Gtk.Stack) -> None:
    toolbar = _page_toolbar(page)
    if toolbar is None:
        return
    switcher = Adw.ToggleGroup(homogeneous=False, can_shrink=False, halign=Gtk.Align.START,
                               css_classes=["ml-inline-selector"])
    switcher.add(Adw.Toggle(name=section.id, label=section.name))
    for inner_id, inner_label in section.inner:
        switcher.add(Adw.Toggle(name=inner_id, label=inner_label))
    inner.bind_property("visible-child-name", switcher, "active-name",
                        GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)
    clamp = Adw.Clamp(maximum_size=WIDTH, tightening_threshold=WIDTH, child=switcher)
    bars = _top_bars(toolbar)
    for bar in bars:
        toolbar.remove(bar)
    toolbar.add_top_bar(clamp)
    for bar in bars:
        toolbar.add_top_bar(bar)


def _top_bars(toolbar: Adw.ToolbarView) -> list[Gtk.Widget]:
    content = toolbar.get_content()
    for widget in _descendants(toolbar):
        if _outside(widget, content) and isinstance(widget, (Adw.HeaderBar, Adw.Banner)):
            return list(children(widget.get_parent()))
    return []


def _widen(page: Gtk.Widget) -> None:
    for clamp in _descendants(page):
        if not isinstance(clamp, Adw.Clamp):
            continue
        clamp.set_maximum_size(WIDTH)
        clamp.set_tightening_threshold(WIDTH)
        child = clamp.get_child()
        if child is not None and child.has_css_class("ml-content"):
            continue
        if not _inside_clamp(clamp, page):
            clamp.set_margin_start(MARGIN)
            clamp.set_margin_end(MARGIN)


def _inside_clamp(widget: Gtk.Widget, until: Gtk.Widget) -> bool:
    parent = widget.get_parent()
    while parent is not None and parent is not until:
        if isinstance(parent, Adw.Clamp):
            return True
        parent = parent.get_parent()
    return False


class Application(Adw.Application):
    def __init__(self, start: str | None = None) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self._start = start

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        GLib.set_application_name(NAME)
        action = Gio.SimpleAction.new("show-page", GLib.VariantType.new("s"))
        action.connect("activate", self._on_show_page)
        self.add_action(action)

    def do_activate(self) -> None:
        window = self.props.active_window or Window(self, self._start)
        window.present()

    def _on_show_page(self, _action, parameter: GLib.Variant) -> None:
        self.activate()
        self.props.active_window.show_page(parameter.get_string())


def run(start: str | None = None) -> int:
    app = Application(start)
    app.register(None)
    if app.get_is_remote() and start:
        app.activate_action("show-page", GLib.Variant("s", start))
        return 0
    return app.run([])
