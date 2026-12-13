from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_windows import MONITORS, ROOT, SHELL, WORK, Shell, test_env  # noqa: E402

WINDOW = """
import sys, gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib
app_id, title, delay = sys.argv[1], sys.argv[2], float(sys.argv[3])
app = Gtk.Application(application_id=app_id)
def show():
    Gtk.ApplicationWindow(application=app, title=title, default_width=500, default_height=400).present()
    return False
def activate(app):
    app.hold()
    GLib.timeout_add(int(delay * 1000), show)
app.connect("activate", activate)
app.run([])
"""

BROWSER = """
import sys, gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk
app = Gtk.Application(application_id="test.Browser", flags=Gio.ApplicationFlags.NON_UNIQUE)
args = sys.argv[1:]
app.connect("activate", lambda a: Gtk.ApplicationWindow(application=a, title="Browser: " + " ".join(args),
                                                        default_width=600, default_height=400).present())
app.run([])
"""

EDITOR = """
import sys, gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk, GLib
app = Gtk.Application(application_id="test.Editor", flags=Gio.ApplicationFlags.HANDLES_OPEN)
def window(name):
    win = Gtk.ApplicationWindow(application=app, title="Editor", default_width=500, default_height=400)
    win.present()
    GLib.timeout_add(1500, lambda: (win.set_title(name + " - Editor"), False)[1])
app.connect("open", lambda a, files, n, hint: [window(f.get_basename()) for f in files])
app.connect("activate", lambda a: window("empty"))
app.run(sys.argv)
"""

QUARTERS = {"top-left": [0, 0, 0.5, 0.5], "top-right": [0.5, 0, 0.5, 0.5], "bottom-left": [0, 0.5, 0.5, 0.5],
            "bottom-right": [0.5, 0.5, 0.5, 0.5]}
CONFIG = WORK / "config" / "mylinux"


def _write_editor_apps(apps: Path, marker: Path) -> Path:
    editor = WORK / "editor.py"
    editor.write_text(EDITOR)
    (apps / "test.Editor.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Editor\nExec={sys.executable} {editor} %F\n")
    (apps / "test.Claude.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Claude\nNoDisplay=true\nMimeType=x-scheme-handler/testclaude;\n"
        f"Exec=sh -c 'echo $1 >> {marker}' sh %u\n"
    )
    (WORK / "config" / "mimeapps.list").write_text(
        "[Default Applications]\nx-scheme-handler/testclaude=test.Claude.desktop\n")
    return editor


def _add_queue_routine(folders: dict[str, Path], quarters: dict[str, str]) -> None:
    routines = json.loads((CONFIG / "routines.json").read_text())
    routines["routines"].append({"id": "queue", "name": "Queue", "items": [
        {"kind": "app", "app": "test.Editor.desktop", "open": str(folders[name]), "then": f"testclaude://{name}",
         "monitor": "Meta-1", "place": quarter}
        for name, quarter in quarters.items()
    ]})
    (CONFIG / "routines.json").write_text(json.dumps(routines))


def queue_scenario(shell, env, mylinux, apps: Path) -> None:
    marker = WORK / "claude-opened"
    marker.unlink(missing_ok=True)
    editor = _write_editor_apps(apps, marker)
    folders = {name: WORK / "folders" / name for name in ("Alpha", "Beta", "Gamma", "Delta")}
    for folder in folders.values():
        folder.mkdir(parents=True, exist_ok=True)

    shell.children.append(subprocess.Popen([sys.executable, str(editor), str(folders["Delta"])], env=env,
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    shell.wait(lambda: shell.window("Delta - Editor"), what="Delta open before the routine")

    quarters = {"Alpha": "top-left", "Beta": "top-right", "Gamma": "bottom-left", "Delta": "bottom-right"}
    _add_queue_routine(folders, quarters)
    mylinux("routine", "start", "queue")

    def near(title: str, rect: list[float]) -> bool:
        win = shell.window(title)
        if not win or win["maximized"]:
            return False
        want = shell.expected("Meta-1", rect)
        return all(abs(a - b) <= 2 for a, b in zip((win["x"], win["y"], win["width"], win["height"]), want))

    for name, quarter in quarters.items():
        shell.wait(lambda n=name, q=quarter: near(f"{n} - Editor", QUARTERS[q]), timeout=40,
                   what=f"{name} in the {quarter} quarter of Meta-1")
    editors = [w for w in shell.call_extension("ListWindows")["windows"] if w["title"].endswith("- Editor")]
    assert len(editors) == 4, [w["title"] for w in editors]
    assert marker.read_text().split() == ["testclaude://Alpha", "testclaude://Beta", "testclaude://Gamma"], \
        marker.read_text()
    print("ok: three folders in a queue, each in its quarter, the address after each; the open one only moved")


def _write_test_apps(apps: Path, window_script: Path, browser_script: Path) -> None:
    for app_id, name, delay in (("test.Alpha", "Alpha", 0), ("test.Slow", "Slow", 3), ("test.Beta", "Beta", 0)):
        (apps / f"{app_id}.desktop").write_text(
            f"[Desktop Entry]\nType=Application\nName={name}\nExec={sys.executable} {window_script} {app_id} {name} "
            f"{delay}\n"
        )
    (apps / "test.Browser.desktop").write_text(
        f"[Desktop Entry]\nType=Application\nName=Browser\nExec={sys.executable} {browser_script} %U\n"
        "MimeType=x-scheme-handler/https;\n"
    )


def _write_test_routine(marker: Path) -> None:
    CONFIG.mkdir(parents=True, exist_ok=True)
    (WORK / "data" / "mylinux" / "routine-active.json").unlink(missing_ok=True)
    (CONFIG / "routines.json").write_text(json.dumps({"version": 1, "routines": [{
        "id": "test", "name": "Test", "dnd": True, "power": "",
        "items": [
            {"kind": "app", "app": "test.Alpha.desktop", "monitor": "Meta-0", "place": "left"},
            {"kind": "app", "app": "test.Slow.desktop", "monitor": "Meta-0", "place": "right"},
            {"kind": "app", "app": "test.Beta.desktop", "monitor": "Meta-2", "place": "full"},
            {"kind": "sites", "urls": ["https://a.example/x", "https://b.example/y"],
             "browser": "test.Browser.desktop", "monitor": "Meta-1", "place": "top"},
            {"kind": "command", "command": f"touch {marker}"},
        ],
    }]}))


def main() -> int:
    apps = WORK / "data" / "applications"
    apps.mkdir(parents=True, exist_ok=True)
    window_script = WORK / "routine-window.py"
    window_script.write_text(WINDOW)
    browser_script = WORK / "browser.py"
    browser_script.write_text(BROWSER)
    marker = WORK / "command-ran"
    marker.unlink(missing_ok=True)
    _write_test_apps(apps, window_script, browser_script)
    _write_test_routine(marker)

    subprocess.run([str(SHELL), "start", MONITORS], check=True)
    env = test_env()
    env["PYTHONPATH"] = str(ROOT / "src")
    shell = Shell(env)

    def mylinux(*args: str) -> str:
        done = subprocess.run([sys.executable, "-m", "mylinux", *args], env=env, capture_output=True, text=True,
                              timeout=60)
        assert done.returncode == 0, done.stderr
        return done.stdout + done.stderr

    def banners() -> str:
        return subprocess.run(["gsettings", "get", "org.gnome.desktop.notifications", "show-banners"],
                              env=env, capture_output=True, text=True).stdout.strip()

    def titled(prefix: str) -> list[dict]:
        return [w for w in shell.call_extension("ListWindows")["windows"] if w["title"].startswith(prefix)]

    try:
        shell.settle()
        subprocess.run(["gsettings", "set", "org.gnome.desktop.notifications", "show-banners", "true"], env=env,
                       check=True)
        assert banners() == "true", banners()

        shell.children.append(subprocess.Popen([sys.executable, str(window_script), "test.Beta", "Beta", "0"], env=env,
                                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        shell.wait(lambda: shell.window("Beta"), what="Beta open before the routine")
        assert shell.window("Beta")["app"] == "test.Beta.desktop", shell.window("Beta")

        out = mylinux("routine", "start", "test")
        assert "Test começou" in out and "aviso" not in out, out
        print("ok: routine start without warnings")

        shell.wait(lambda: shell.placed("Alpha", "Meta-0", [0, 0, 0.5, 1]), timeout=10,
                   what="Alpha on the left half of Meta-0")
        shell.wait(lambda: shell.placed("Beta", "Meta-2", [0, 0, 1, 1]), timeout=10, what="Beta full screen on Meta-2")
        shell.wait(lambda: titled("Browser:"), timeout=10, what="browser window")
        [browser] = titled("Browser:")
        assert browser["title"] == "Browser: --new-window https://a.example/x https://b.example/y", browser["title"]
        shell.wait(lambda: shell.placed(browser["title"], "Meta-1", [0, 0, 1, 0.5]), timeout=10,
                   what="browser on the top half of Meta-1")
        shell.wait(lambda: shell.placed("Slow", "Meta-0", [0.5, 0, 0.5, 1]), timeout=15,
                   what="Slow (opens in 3 s) on the right half of Meta-0")
        print("ok: four windows on the requested monitors and places, including the slow one")

        time.sleep(1)
        assert len(titled("Beta")) == 1, "Beta, already open, opened another window"
        assert len(titled("Browser:")) == 1
        assert marker.exists(), "the command did not run"
        assert banners() == "false", banners()
        assert "* test" in mylinux("routine", "list")
        print("ok: nothing opened twice, the command ran and do-not-disturb turned on")

        assert "Test parou" in mylinux("routine", "stop")
        assert banners() == "true", banners()
        assert "* test" not in mylinux("routine", "list")
        assert "nenhuma rotina" in mylinux("routine", "stop")
        print("ok: stop restored the notifications")

        queue_scenario(shell, env, mylinux, apps)
    finally:
        subprocess.run(["pkill", "-f", f"^{sys.executable} {WORK}/(routine-window|browser|editor).py"], check=False)
        shell.close()
        subprocess.run([str(SHELL), "stop"], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
