from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACE = {"city": "Lisboa", "lat": 38.7223, "lon": -9.1393}
DEMO_TASKS = (
    ("Regar as plantas", False),
    ("Separar o lixo reciclável", False),
    ("Ler um capítulo do livro", True),
    ("Comprar café", True),
)
DOCK_SCHEMA = "org.gnome.shell.extensions.dash-to-dock"
ISOLATED_VARIABLES = ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")
CLEAR_NOTIFICATIONS = "Main.messageTray.getSources().forEach(source => source.destroy())"
SETTLE_SECONDS = 4
WEATHER_SETTLE_SECONDS = 8
CLEARED_SETTLE_SECONDS = 1
JPEG_QUALITY = 86
START_HINT = (
    "rode dentro do Shell de teste:\n"
    "  LANG=pt_BR.UTF-8 MYLINUX_TEST_DIR=<pasta> tools/headless-shell.sh start\n"
    "  eval \"$(MYLINUX_TEST_DIR=<pasta> tools/headless-shell.sh env)\""
)


def inside_test_shell() -> bool:
    test_dir = os.environ.get("MYLINUX_TEST_DIR")
    if not test_dir or "mylinux-test" not in os.environ.get("XDG_RUNTIME_DIR", ""):
        return False
    root = Path(test_dir).resolve()
    return all(Path(os.environ.get(name, "/")).resolve().is_relative_to(root) for name in ISOLATED_VARIABLES)


def gdbus_call(destination: str, path: str, method: str, *args: str) -> None:
    subprocess.run(
        ["gdbus", "call", "--session", "--dest", destination, "--object-path", path, "--method", method, *args],
        check=True,
        capture_output=True,
    )


def clear_notifications() -> None:
    gdbus_call("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell.Eval", CLEAR_NOTIFICATIONS)


def shot(target: Path) -> None:
    gdbus_call(
        "org.gnome.Shell.Screenshot", "/org/gnome/Shell/Screenshot",
        "org.gnome.Shell.Screenshot.Screenshot", "false", "false", str(target),
    )


def prepare_demo_desktop() -> None:
    from gi.repository import Gio

    from mylinux.widgets import todo

    todo.save([{"id": f"demo{index}", "text": text, "done": done} for index, (text, done) in enumerate(DEMO_TASKS)])
    Gio.Settings.new(DOCK_SCHEMA).set_boolean("show-mounts", False)
    Gio.Settings.sync()


def save_preview(raw: Path, target: Path) -> None:
    from PIL import Image

    from mylinux.looks.preview import SIZE

    with Image.open(raw) as image:
        image.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS).save(target, quality=JPEG_QUALITY, optimize=True)


def render(wanted: set[str], workdir: Path) -> None:
    from mylinux.looks import apply as looks
    from mylinux.looks.catalog import BUILTIN
    from mylinux.looks.preview import PACKAGED

    PACKAGED.mkdir(parents=True, exist_ok=True)
    for look in BUILTIN:
        if wanted and look.id not in wanted:
            continue
        print(f"{look.name}: {', '.join(looks.apply(look, set(looks.PARTS), PLACE))}")
        time.sleep(WEATHER_SETTLE_SECONDS if look.has_weather else SETTLE_SECONDS)
        clear_notifications()
        time.sleep(CLEARED_SETTLE_SECONDS)
        raw = workdir / f"{look.id}.png"
        shot(raw)
        save_preview(raw, PACKAGED / f"{look.id}.jpg")


def main() -> int:
    if not inside_test_shell():
        print(START_HINT, file=sys.stderr)
        return 1
    sys.path.insert(0, str(ROOT / "src"))
    prepare_demo_desktop()
    with tempfile.TemporaryDirectory(dir=os.environ["XDG_CACHE_HOME"]) as workdir:
        render(set(sys.argv[1:]), Path(workdir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
