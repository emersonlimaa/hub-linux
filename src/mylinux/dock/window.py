from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, Gtk, Pango  # noqa: E402

from mylinux import APP_ID
from mylinux.dock import folders


class FolderWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, folder: folders.Folder) -> None:
        super().__init__(application=app, title=folder.name)
        self.set_default_size(460, -1)

        grid = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            max_children_per_line=4,
            min_children_per_line=3,
            homogeneous=True,
            column_spacing=6,
            row_spacing=6,
            margin_top=12,
            margin_bottom=18,
            margin_start=12,
            margin_end=12,
        )
        for app_id in folder.apps:
            info = folders.desktop_app(app_id)
            if info is None:
                continue
            grid.append(self._button(info))

        content = Adw.ToolbarView()
        content.add_top_bar(Adw.HeaderBar())
        content.set_content(grid)
        self.set_content(content)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    def _on_key(self, _controller, keyval: int, _code: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _button(self, info: Gio.DesktopAppInfo) -> Gtk.Button:
        icon = Gtk.Image(gicon=info.get_icon(), pixel_size=48)
        label = Gtk.Label(label=info.get_name(), ellipsize=Pango.EllipsizeMode.END, max_width_chars=12)
        label.add_css_class("caption")

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=6, margin_bottom=6)
        box.append(icon)
        box.append(label)

        button = Gtk.Button(child=box, tooltip_text=info.get_name())
        button.add_css_class("flat")
        button.connect("clicked", self._launch, info)
        return button

    def _launch(self, _button, info: Gio.DesktopAppInfo) -> None:
        context = self.get_display().get_app_launch_context()
        info.launch([], context)
        self.close()


def run(folder_id: str) -> int:
    folder = folders.find(folder_id)
    if folder is None:
        print(f"erro: a pasta {folder_id} não existe")
        return 1

    app = Adw.Application(
        application_id=f"{APP_ID}.Folder", flags=Gio.ApplicationFlags.NON_UNIQUE
    )
    app.connect("activate", lambda a: FolderWindow(a, folder).present())
    return app.run([])
