from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SHELL = ROOT / "tools" / "headless-shell.sh"
WORK = Path(os.environ.get("MYLINUX_TEST_DIR", Path.home() / ".cache" / os.environ.get("MYLINUX_TEST_NAME", "mylinux-test")))
MONITORS = "1920x1080,2560x1440,1920x1080"
EXTENSION_PATH = "/io/github/emersonlimaa/MyLinux"
EXTENSION_INTERFACE = "io.github.emersonlimaa.MyLinux"

WINDOW = """
import sys, gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
app_id, title, delay = sys.argv[1], sys.argv[2], float(sys.argv[3])
app = Gtk.Application(application_id=app_id)
def activate(app):
    win = Gtk.ApplicationWindow(application=app, title=title, default_width=500, default_height=400)
    win.present()
    if delay > 0:
        GLib.timeout_add(int(delay * 1000), lambda: (win.maximize(), False)[1])
app.connect("activate", activate)
app.run([])
"""


def test_env() -> dict:
    out = subprocess.run([str(SHELL), "env"], capture_output=True, text=True, check=True).stdout
    env = dict(os.environ)
    env.pop("DISPLAY", None)
    for line in out.splitlines():
        if line.startswith("export "):
            for pair in line.removeprefix("export ").split(" "):
                key, _, value = pair.partition("=")
                env[key] = value.strip("'")
    return env


class Shell:
    def __init__(self, env: dict) -> None:
        self.env = env
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        self.bus = Gio.DBusConnection.new_for_address_sync(env["DBUS_SESSION_BUS_ADDRESS"], flags, None, None)
        self.children: list[subprocess.Popen] = []

    def call(self, path: str, interface: str, method: str, args: GLib.Variant | None = None):
        result = self.bus.call_sync("org.gnome.Shell", path, interface, method, args, None, 0, 10_000, None)
        return result.unpack()[0] if result is not None and result.n_children() else None

    def call_extension(self, method: str, *args: str):
        variant = GLib.Variant(f"({'s' * len(args)})", args) if args else None
        return json.loads(self.call(EXTENSION_PATH, EXTENSION_INTERFACE, method, variant))

    def eval(self, js: str):
        ok, out = self.bus.call_sync("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell", "Eval",
                                     GLib.Variant("(s)", (js,)), None, 0, 10_000, None).unpack()
        if not ok:
            raise RuntimeError(out)
        return json.loads(out) if out else None

    def spawn(self, app_id: str, title: str, maximize_after: float = 0) -> None:
        script = WORK / "test-window.py"
        script.write_text(WINDOW)
        self.children.append(subprocess.Popen([sys.executable, str(script), app_id, title, str(maximize_after)],
                                              env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))

    def window(self, title: str) -> dict | None:
        return next((w for w in self.call_extension("ListWindows")["windows"] if w["title"] == title), None)

    def wait(self, check, timeout: float = 10.0, what: str = "") -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if check():
                return
            time.sleep(0.2)
        raise AssertionError(f"timed out waiting for: {what}")

    def expected(self, connector: str, rect: list[float]) -> tuple[int, int, int, int]:
        index = self.eval(f"global.backend.get_monitor_manager().get_monitor_for_connector('{connector}')")
        monitors = self.call_extension("ListWindows")["monitors"]
        x0, y0, w, h = next(m["work_area"] for m in monitors if m["index"] == index)
        fx, fy, fw, fh = rect
        x, y = x0 + round(fx * w), y0 + round(fy * h)
        return x, y, x0 + round((fx + fw) * w) - x, y0 + round((fy + fh) * h) - y

    def at(self, title: str, place: tuple[int, int, int, int]) -> bool:
        win = self.window(title)
        return bool(win) and (win["x"], win["y"], win["width"], win["height"]) == place and not win["maximized"]

    def placed(self, title: str, connector: str, rect: list[float]) -> bool:
        return self.at(title, self.expected(connector, rect))

    def settle(self) -> None:
        last, stable = None, 0
        while stable < 6:
            work_areas = [m["work_area"] for m in self.call_extension("ListWindows")["monitors"]]
            stable = stable + 1 if work_areas == last else 0
            last = work_areas
            time.sleep(0.25)

    def close(self) -> None:
        for child in self.children:
            child.terminate()


def arrange(shell: Shell, request: dict):
    return shell.call_extension("ArrangeWindows", json.dumps(request))


def check_side_by_side(shell: Shell) -> None:
    shell.spawn("test.One", "One", maximize_after=0.3)
    shell.spawn("test.Two", "Two")
    shell.wait(lambda: shell.window("One") and shell.window("Two"), what="windows One and Two")
    shell.wait(lambda: shell.window("One")["maximized"], what="One maximized")
    result = arrange(shell, {"hold": 2, "windows": [
        {"app": "test.One.desktop", "monitor": "Meta-1", "rect": [0, 0, 0.6, 1]},
        {"wm_class": "test.Two", "monitor": "Meta-1", "rect": [0.6, 0, 0.4, 1]},
    ]})
    assert result == ["placed", "placed"], result
    one, two = shell.expected("Meta-1", [0, 0, 0.6, 1]), shell.expected("Meta-1", [0.6, 0, 0.4, 1])
    shell.wait(lambda: shell.at("One", one) and shell.at("Two", two), what=f"One at {one} and Two at {two}")
    assert one[0] + one[2] == two[0], "the two halves touch"
    print("AC-1 ok: open windows side by side", one, two)


def check_new_window(shell: Shell) -> None:
    result = arrange(shell, {"wait": 15, "hold": 6, "windows": [
        {"title": "Three", "new": True, "monitor": "Meta-2", "rect": [0.5, 0, 0.5, 1]},
    ]})
    assert result == ["waiting"], result
    shell.spawn("test.Three", "Three", maximize_after=1.5)
    three = shell.expected("Meta-2", [0.5, 0, 0.5, 1])
    shell.wait(lambda: shell.at("Three", three), what=f"Three at {three}")
    time.sleep(2.5)
    assert shell.at("Three", three), shell.window("Three")
    print("AC-2 ok: new window placed, even after maximizing itself", three)


def check_work_area_change(shell: Shell) -> None:
    arrange(shell, {"hold": 10, "windows": [{"title": "Two", "monitor": "Meta-1", "rect": [0.6, 0, 0.4, 1]}]})
    shell.wait(lambda: shell.placed("Two", "Meta-1", [0.6, 0, 0.4, 1]), what="Two back in place")
    before = shell.expected("Meta-1", [0.6, 0, 0.4, 1])
    shell.eval("imports.gi.Gio.Settings.new('org.gnome.shell.extensions.dash-to-dock')"
               ".set_int('dash-max-icon-size', 24); true")
    shell.wait(lambda: shell.expected("Meta-1", [0.6, 0, 0.4, 1]) != before, what="larger work area")
    shell.settle()
    shell.wait(lambda: shell.placed("Two", "Meta-1", [0.6, 0, 0.4, 1]), what="Two following the work area")
    print("ok: work area changed and the window followed", before, "→", shell.expected("Meta-1", [0.6, 0, 0.4, 1]))


def check_user_grab(shell: Shell) -> None:
    shell.spawn("test.Four", "Four", maximize_after=3)
    shell.wait(lambda: shell.window("Four"), what="window Four")
    arrange(shell, {"hold": 20, "windows": [{"title": "Four", "monitor": "Meta-0", "rect": [0, 0, 0.5, 0.5]}]})
    four = shell.expected("Meta-0", [0, 0, 0.5, 0.5])
    shell.wait(lambda: shell.at("Four", four), what=f"Four at {four}")
    shell.eval("const w = global.display.get_tab_list(imports.gi.Meta.TabList.NORMAL_ALL, null)"
               ".find(w => w.get_title() === 'Four');"
               "global.display.emit('grab-op-begin', w, imports.gi.Meta.GrabOp.MOVING); true")
    shell.wait(lambda: shell.window("Four")["maximized"], timeout=6, what="Four maximized by the app, not moved back")
    time.sleep(1)
    assert shell.window("Four")["maximized"], shell.window("Four")
    print("AC-3 ok: the user grabbed the window and the extension let go")


def check_x11_window(shell: Shell) -> None:
    display = shell.eval("imports.gi.GLib.getenv('DISPLAY')")
    cookie = shell.eval("imports.gi.GLib.getenv('XAUTHORITY')")
    x11 = dict(shell.env, DISPLAY=display, XAUTHORITY=cookie)
    shell.children.append(subprocess.Popen(["xmessage", "-title", "Five", "X11 window"], env=x11))
    shell.wait(lambda: shell.window("Five"), what="X11 window Five")
    result = arrange(shell, {"hold": 2, "windows": [{"wm_class": "xmessage", "monitor": "Meta-2",
                                                     "rect": [0, 0.5, 0.5, 0.5]}]})
    assert result == ["placed"], result
    five = shell.expected("Meta-2", [0, 0.5, 0.5, 0.5])
    shell.wait(lambda: shell.at("Five", five), what=f"Five at {five}")
    print("ok: X11 window placed", five)


def check_bad_requests(shell: Shell) -> None:
    assert arrange(shell, {"windows": [{"monitor": "Meta-0"}]}) == ["invalid"]
    assert arrange(shell, {"wait": 0, "windows": [{"title": "Nobody"}]}) == ["missing"]
    print("ok: bad requests")


def main() -> int:
    apps = WORK / "data" / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    for app_id, name in (("test.One", "One"), ("test.Two", "Two")):
        (apps / f"{app_id}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec=true\n")

    subprocess.run([str(SHELL), "start", MONITORS], check=True)
    shell = Shell(test_env())
    try:
        assert shell.eval("global.display.get_n_monitors()") == 3
        shell.settle()
        check_side_by_side(shell)
        check_new_window(shell)
        check_work_area_change(shell)
        check_user_grab(shell)
        if os.environ.get("MYLINUX_TEST_X11") == "1":
            check_x11_window(shell)
        check_bad_requests(shell)
    finally:
        shell.close()
        subprocess.run([str(SHELL), "stop"], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
