from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Graphene, Gtk  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images"
STAGE_FLAG = "--stage"
APP_ID = "io.github.emersonlimaa.MyLinux.DocsScreenshots"
WIDTH, HEIGHT = 1280, 800
FIRST_DISPLAY = 62
LAST_DISPLAY = 99
BROADWAY_PORT_BASE = 8080
SOCKET_WAIT_S = 10.0
STAGE_TIMEOUT_S = 600
GRADLE_TIMEOUT_S = 1800
LOG_TAIL = 4000
SETTLE_MS = 3000
STEP_MS = 1500
RETRY_MS = 500
RETRIES = 20
MAX_PNG_BYTES = 350_000
PHONE_SCALE = 0.5
BLANK_BAND_KEPT = 96
PHONE_SCREENS = ROOT / "android" / "app" / "build" / "mylinux-screens"
PHONE_TEST = "io.github.emersonlimaa.mylinux.MyLinuxScreensTest"
NO_NETWORK = "sem rede nas capturas da documentação"
CLAUDE_REPLY = "O plano do meio maior. Depois publique no servidor de testes."

Step = Callable[[Adw.ApplicationWindow], None]


def descendants(widget: Gtk.Widget) -> Iterator[Gtk.Widget]:
    child = widget.get_first_child()
    while child is not None:
        yield child
        yield from descendants(child)
        child = child.get_next_sibling()


def click(text: str) -> Step:
    def step(window: Adw.ApplicationWindow) -> None:
        for widget in descendants(window):
            if isinstance(widget, Gtk.Label) and widget.get_label() == text and widget.get_mapped():
                button = widget.get_ancestor(Gtk.Button)
                if button is not None:
                    button.emit("clicked")
                    return
        raise LookupError(f"botão não encontrado: {text}")

    return step


def choose(title: str, option: str) -> Step:
    def step(window: Adw.ApplicationWindow) -> None:
        for widget in descendants(window):
            if isinstance(widget, Adw.ComboRow) and widget.get_title() == title:
                model = widget.get_model()
                for index in range(model.get_n_items()):
                    if model.get_string(index) == option:
                        widget.set_selected(index)
                        return
        raise LookupError(f"opção não encontrada: {title} › {option}")

    return step


def type_text(text: str) -> Step:
    def step(window: Adw.ApplicationWindow) -> None:
        for widget in descendants(window):
            if isinstance(widget, Gtk.TextView) and widget.get_editable() and widget.get_mapped():
                widget.get_buffer().set_text(text)
                return
        raise LookupError("campo de texto não encontrado")

    return step


@dataclass(frozen=True)
class Shot:
    name: str
    page: str
    steps: tuple[Step, ...] = ()


@dataclass(frozen=True)
class PhoneShot:
    name: str
    capture: str
    test: str


SHOTS = (
    Shot("home", "home"),
    Shot("smarthome", "smarthome"),
    Shot("add-device", "smarthome", (click("Adicionar dispositivo"), choose("Tipo", "Home Assistant"))),
    Shot("servers", "servers", (click("nas"),)),
    Shot("downloads", "downloads"),
    Shot("today", "today"),
    Shot("claude", "claude", (click("Abrir a mais recente"), type_text(CLAUDE_REPLY))),
    Shot("wallpapers", "wallpapers"),
    Shot("themes", "looks"),
)
PHONE_SHOTS = (
    PhoneShot("phone-home", "mylinux-01-home.png", "home"),
    PhoneShot("phone-smarthome", "mylinux-16-smarthome.png", "areas"),
)


def hide_home(window: Gtk.Widget, home: Path) -> None:
    for widget in descendants(window):
        if isinstance(widget, Gtk.Label) and str(home) in widget.get_label():
            widget.set_label(widget.get_label().replace(str(home), "~"))


def save_png(window: Gtk.Window, target: Path) -> bool:
    width, height = window.get_width(), window.get_height()
    snapshot = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(window).snapshot(snapshot, width, height)
    node = snapshot.to_node()
    if node is None:
        return False
    window.get_renderer().render_texture(node, Graphene.Rect().init(0, 0, width, height)).save_to_png(str(target))
    return True


class Studio:
    def __init__(self, raw: Path, names: list[str], home: Path) -> None:
        self.raw = raw
        self.home = home
        self.queue = [shot for shot in SHOTS if shot.name in names]
        self.failed: list[str] = []
        self.app = Adw.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.app.connect("activate", self._started)

    def run(self) -> int:
        self.app.run([])
        if self.failed:
            print(f"Falharam: {', '.join(self.failed)}", file=sys.stderr)
        return 1 if self.failed else 0

    def _started(self, _app: Adw.Application) -> None:
        self.app.hold()
        self.next()

    def next(self) -> bool:
        if not self.queue:
            self.app.release()
            self.app.quit()
            return GLib.SOURCE_REMOVE
        shot = self.queue.pop(0)
        try:
            window = self.open(shot.page)
        except Exception:
            traceback.print_exc()
            self.failed.append(shot.name)
            GLib.idle_add(self.next)
            return GLib.SOURCE_REMOVE
        GLib.timeout_add(SETTLE_MS, self.play, shot, window, list(shot.steps))
        return GLib.SOURCE_REMOVE

    def open(self, page: str) -> Adw.ApplicationWindow:
        from mylinux.app import Window

        window = Window(self.app, page)
        window.set_size_request(WIDTH, HEIGHT)
        window.set_default_size(WIDTH, HEIGHT)
        window.present()
        return window

    def play(self, shot: Shot, window: Adw.ApplicationWindow, steps: list[Step]) -> bool:
        if not steps:
            GLib.timeout_add(RETRY_MS, self.capture, shot, window, RETRIES)
            return GLib.SOURCE_REMOVE
        try:
            steps.pop(0)(window)
        except Exception:
            traceback.print_exc()
            return self.finish(shot, window, ok=False)
        GLib.timeout_add(STEP_MS, self.play, shot, window, steps)
        return GLib.SOURCE_REMOVE

    def capture(self, shot: Shot, window: Adw.ApplicationWindow, attempts: int) -> bool:
        hide_home(window, self.home)
        try:
            saved = save_png(window, self.raw / f"{shot.name}.png")
        except Exception:
            traceback.print_exc()
            return self.finish(shot, window, ok=False)
        if saved:
            return self.finish(shot, window, ok=True)
        if attempts <= 1:
            return self.finish(shot, window, ok=False)
        GLib.timeout_add(RETRY_MS, self.capture, shot, window, attempts - 1)
        return GLib.SOURCE_REMOVE

    def finish(self, shot: Shot, window: Adw.ApplicationWindow, ok: bool) -> bool:
        if not ok:
            self.failed.append(shot.name)
        window.destroy()
        GLib.idle_add(self.next)
        return GLib.SOURCE_REMOVE


def block_network() -> None:
    original_connect = socket.socket.connect

    def connect(sock: socket.socket, address) -> None:
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            raise ConnectionRefusedError(NO_NETWORK)
        original_connect(sock, address)

    def refuse(*_args, **_kwargs):
        raise ConnectionRefusedError(NO_NETWORK)

    def no_lookup(*_args, **_kwargs):
        raise socket.gaierror(NO_NETWORK)

    socket.socket.connect = connect
    socket.create_connection = refuse
    socket.getaddrinfo = no_lookup


def stage(raw: Path, names: list[str]) -> int:
    sys.path.insert(0, str(ROOT / "src"))
    block_network()
    import docs_demo

    home, now = Path.home(), time.time()
    docs_demo.seed(home, now)
    docs_demo.patch(home, now)
    return Studio(raw, names, home).run()


def free_display() -> int:
    for display in range(FIRST_DISPLAY, LAST_DISPLAY + 1):
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", BROADWAY_PORT_BASE + display))
            except OSError:
                continue
        return display
    raise SystemExit("Nenhum display livre para o Broadway")


def isolated_env(runtime: Path, display: int) -> dict[str, str]:
    home = runtime / "home"
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_DATA_HOME": str(home / ".local" / "share"),
        "XDG_STATE_HOME": str(home / ".local" / "state"),
        "XDG_RUNTIME_DIR": str(runtime),
        "GSETTINGS_BACKEND": "memory",
        "GDK_BACKEND": "broadway",
        "BROADWAY_DISPLAY": f":{display}",
        "GDK_DEBUG": "no-portals",
        "ADW_DISABLE_PORTAL": "1",
        "GIO_USE_VFS": "local",
        "GTK_A11Y": "none",
        "NO_AT_BRIDGE": "1",
        "LANG": "pt_BR.UTF-8",
        "LANGUAGE": "pt_BR",
    }


def start_broadway(runtime: Path, display: int) -> subprocess.Popen:
    daemon = subprocess.Popen(["gtk4-broadwayd", "--address", "127.0.0.1", f":{display}"],
                              env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": str(runtime)},
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + SOCKET_WAIT_S
    while not (runtime / f"broadway{display + 1}.socket").exists():
        if daemon.poll() is not None or time.monotonic() > deadline:
            daemon.kill()
            raise SystemExit("O gtk4-broadwayd não abriu")
        time.sleep(0.1)
    return daemon


def run_logged(command: list[str], cwd: Path, timeout: float, failure: str, env: dict[str, str] | None = None) -> None:
    with tempfile.TemporaryFile("w+") as log:
        try:
            done = subprocess.run(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise SystemExit(f"{failure}: passou de {timeout:g} s") from None
        if done.returncode != 0:
            log.seek(0)
            print(log.read()[-LOG_TAIL:], file=sys.stderr)
            raise SystemExit(failure)


def render_pc(names: list[str]) -> list[Path]:
    if not names:
        return []
    missing = [program for program in ("gtk4-broadwayd", "dbus-run-session") if shutil.which(program) is None]
    if missing:
        raise SystemExit(f"Faltam programas: {', '.join(missing)}")
    runtime = Path(tempfile.mkdtemp(prefix="mlx.", dir=f"/run/user/{os.getuid()}"))
    try:
        raw = runtime / "raw"
        raw.mkdir()
        display = free_display()
        daemon = start_broadway(runtime, display)
        try:
            run_logged(["dbus-run-session", "--", sys.executable, str(Path(__file__).resolve()), STAGE_FLAG, str(raw),
                        *names], ROOT, STAGE_TIMEOUT_S, "As capturas do PC falharam", isolated_env(runtime, display))
        finally:
            daemon.terminate()
            daemon.wait()
        return [save_optimized(Image.open(raw / f"{name}.png"), OUT / f"{name}.png") for name in names]
    finally:
        shutil.rmtree(runtime, ignore_errors=True)


def save_optimized(image: Image.Image, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, optimize=True)
    if target.stat().st_size > MAX_PNG_BYTES:
        quantized = image.convert("RGBA").quantize(colors=256, method=Image.Quantize.FASTOCTREE,
                                                   dither=Image.Dither.FLOYDSTEINBERG)
        quantized.save(target, optimize=True)
    return target


def _plain_rows(image: Image.Image, background: tuple[int, ...]) -> list[bool]:
    plain = []
    for y in range(image.height):
        bounds = image.crop((0, y, image.width, y + 1)).getextrema()
        plain.append(all(low == high == value for (low, high), value in zip(bounds, background)))
    return plain


def _longest_run(flags: list[bool]) -> tuple[int, int]:
    best, start = (0, 0), None
    for index, flag in enumerate([*flags, False]):
        if flag and start is None:
            start = index
        elif not flag and start is not None:
            if index - start > best[1] - best[0]:
                best = (start, index)
            start = None
    return best


def collapse_blank_band(image: Image.Image) -> Image.Image:
    image = image.convert("RGB")
    first, last = _longest_run(_plain_rows(image, image.getpixel((0, 0))))
    if last - first <= BLANK_BAND_KEPT:
        return image
    cut = first + BLANK_BAND_KEPT
    out = Image.new("RGB", (image.width, image.height - (last - cut)))
    out.paste(image.crop((0, 0, image.width, cut)), (0, 0))
    out.paste(image.crop((0, last, image.width, image.height)), (0, cut))
    return out


def render_phone(shots: list[PhoneShot]) -> list[Path]:
    if not shots:
        return []
    tests = [arg for shot in shots for arg in ("--tests", f"{PHONE_TEST}.{shot.test}")]
    run_logged(["./gradlew", "--no-daemon", "-q", "-Dkotlin.compiler.execution.strategy=in-process",
                ":app:testDebugUnitTest", "--rerun", *tests], ROOT / "android", GRADLE_TIMEOUT_S,
               "Os testes de tela do Android falharam")
    saved = []
    for shot in shots:
        source = PHONE_SCREENS / shot.capture
        if not source.exists():
            raise SystemExit(f"O teste não gravou {source}")
        image = collapse_blank_band(Image.open(source))
        size = (round(image.width * PHONE_SCALE), round(image.height * PHONE_SCALE))
        saved.append(save_optimized(image.resize(size, Image.Resampling.LANCZOS), OUT / f"{shot.name}.png"))
    return saved


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == STAGE_FLAG:
        return stage(Path(sys.argv[2]), sys.argv[3:])
    pc_names = [shot.name for shot in SHOTS]
    phone_names = [shot.name for shot in PHONE_SHOTS]
    parser = argparse.ArgumentParser(description="Gera as imagens de docs/images com dados de demonstração.")
    parser.add_argument("images", nargs="*", metavar="imagem",
                        help=f"só estas imagens (padrão: todas): {', '.join(pc_names + phone_names)}")
    parser.add_argument("--pc", action="store_true", help="só as imagens do PC, sem os testes do Android")
    args = parser.parse_args()
    unknown = sorted(set(args.images) - set(pc_names + phone_names))
    if unknown:
        parser.error(f"imagem desconhecida: {', '.join(unknown)}")
    wanted = args.images or pc_names + ([] if args.pc else phone_names)
    saved = render_pc([name for name in pc_names if name in wanted])
    saved += render_phone([shot for shot in PHONE_SHOTS if shot.name in wanted])
    for path in saved:
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
