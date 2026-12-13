from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from mylinux.monitor.resources.ui.apps import AppsPage  # noqa: E402
from mylinux.monitor.resources.ui.cleanup import CleanupPage  # noqa: E402
from mylinux.monitor.resources.ui.dashboard import DashboardPage  # noqa: E402
from mylinux.monitor.resources.ui.hardware import HardwarePage  # noqa: E402
from mylinux.monitor.resources.ui.privileged_task import run_privileged  # noqa: E402
from mylinux.monitor.resources.ui.storage import StoragePage  # noqa: E402
from mylinux.ui import add_css  # noqa: E402

REFRESH_MS = 1500

RESOURCES = "resources"
HARDWARE = "hardware"
APPS = "apps"
STORAGE = "storage"
CLEANUP = "cleanup"
LOADED_ON_FIRST_VISIT = (HARDWARE, APPS, CLEANUP)

CSS = """
.ml-monitor-tag {
  font-size: 0.76em;
  font-weight: 700;
  padding: 1px 8px;
  border-radius: 999px;
  background-color: alpha(currentColor, 0.13);
}
.ml-monitor-app-list {
  background: transparent;
}
.ml-monitor-app-list > row {
  padding: 0;
  background: transparent;
}
.ml-monitor-progress-body {
  min-width: 320px;
}
"""


class MonitorPage(Adw.NavigationPage):
    def __init__(self, window) -> None:
        super().__init__(title="Monitor", tag="monitor")
        add_css(CSS)
        self._window = window
        self._visited: set[str] = set()
        self._timer = 0

        self.dashboard = DashboardPage(self)
        self.hardware = HardwarePage(self)
        self.apps = AppsPage(self)
        self.storage = StoragePage(self)
        self.cleanup = CleanupPage(self)
        self._refreshers = {
            RESOURCES: self.dashboard.refresh,
            HARDWARE: self.hardware.reload,
            APPS: self.apps.reload,
            STORAGE: self.storage.rescan,
            CLEANUP: self.cleanup.reload,
        }

        self.stack = Adw.ViewStack()
        for page, name, title, icon in (
            (self.dashboard, RESOURCES, "Recursos", "speedometer-symbolic"),
            (self.hardware, HARDWARE, "Componentes", "computer-symbolic"),
            (self.apps, APPS, "Aplicativos", "view-grid-symbolic"),
            (self.storage, STORAGE, "Disco", "drive-harddisk-symbolic"),
            (self.cleanup, CLEANUP, "Limpeza", "user-trash-symbolic"),
        ):
            self.stack.add_titled_with_icon(page, name, title, icon)
        self.stack.connect("notify::visible-child-name", self._on_page_changed)

        self.set_child(self._build_layout())
        self.add_controller(self._build_shortcuts())
        self.connect("map", lambda *_: self._watch(True))
        self.connect("unmap", lambda *_: self._watch(False))

    def _build_layout(self) -> Gtk.Widget:
        header = Adw.HeaderBar()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text="Atualizar (F5)")
        refresh.connect("clicked", lambda *_: self.refresh_current())
        header.pack_end(refresh)

        view = Adw.ToolbarView()
        view.add_top_bar(header)
        view.set_content(self.stack)
        bottom_switcher = Adw.ViewSwitcherBar(stack=self.stack)
        view.add_bottom_bar(bottom_switcher)

        holder = Adw.BreakpointBin(child=view, width_request=360, height_request=300)
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 700sp"))
        narrow.add_setter(bottom_switcher, "reveal", True)
        narrow.add_setter(switcher, "visible", False)
        holder.add_breakpoint(narrow)
        return holder

    def _build_shortcuts(self) -> Gtk.ShortcutController:
        keys = Gtk.ShortcutController(scope=Gtk.ShortcutScope.MANAGED)
        keys.add_shortcut(Gtk.Shortcut(
            trigger=Gtk.ShortcutTrigger.parse_string("F5|<Primary>r"),
            action=Gtk.CallbackAction.new(lambda *_: (self.refresh_current(), True)[1]),
        ))
        return keys

    def toast(self, message: str) -> None:
        self._window.toast(message)

    def analyze_path(self, path: str) -> None:
        self.stack.set_visible_child_name(STORAGE)
        self.storage.start_scan(path)

    def run_privileged(self, args: list[str], **options) -> None:
        run_privileged(self, args, **options)

    def refresh_current(self) -> None:
        refresh = self._refreshers.get(self.stack.get_visible_child_name())
        if refresh:
            refresh()

    def _on_page_changed(self, *_args) -> None:
        name = self.stack.get_visible_child_name()
        if name in self._visited:
            return
        self._visited.add(name)
        if name in LOADED_ON_FIRST_VISIT:
            self.refresh_current()

    def _watch(self, visible: bool) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if visible:
            self.dashboard.refresh()
            self._timer = GLib.timeout_add(REFRESH_MS, self._tick)

    def _tick(self) -> bool:
        if self.stack.get_visible_child_name() == RESOURCES:
            self.dashboard.refresh()
        return GLib.SOURCE_CONTINUE
