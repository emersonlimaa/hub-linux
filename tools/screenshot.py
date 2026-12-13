from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Graphene, Gtk  # noqa: E402

from mylinux.app import Window  # noqa: E402


def main() -> int:
    page, out = sys.argv[1], sys.argv[2]
    width, height = (int(v) for v in sys.argv[3:5]) if len(sys.argv) >= 5 else (1000, 720)
    wait = int(sys.argv[5]) if len(sys.argv) >= 6 else 1500

    app = Adw.Application(
        application_id="io.github.emersonlimaa.MyLinux.Screenshot",
        flags=Gio.ApplicationFlags.NON_UNIQUE,
    )

    def shot(window: Gtk.Window) -> bool:
        w, h = window.get_width(), window.get_height()
        snapshot = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(window).snapshot(snapshot, w, h)
        node = snapshot.to_node()
        bounds = Graphene.Rect().init(0, 0, w, h)
        window.get_renderer().render_texture(node, bounds).save_to_png(out)
        app.quit()
        return GLib.SOURCE_REMOVE

    def activate(application: Adw.Application) -> None:
        window = Window(application, page)
        window.set_default_size(width, height)
        window.present()
        GLib.timeout_add(wait, shot, window)

    app.connect("activate", activate)
    return app.run([])


if __name__ == "__main__":
    raise SystemExit(main())
