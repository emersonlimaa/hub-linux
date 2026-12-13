import json
import os
import sys
import time

from gi.repository import Gio, GLib

UUID = "mylinux@emersonlimaa.github.io"
SCREENCAST = "org.gnome.Mutter.ScreenCast"
USAGE = """Abre compartilhamentos de tela de verdade no Shell de teste e confere o ScreenCastScanout da extensão.
O mutter só compartilha a tela com PipeWire; o Shell de teste não tem, então sobe um só para ele:

    tools/headless-shell.sh start && tools/headless-shell.sh update
    eval "$(tools/headless-shell.sh env)"
    pipewire & PW=$!; sleep 1.5
    python3 tools/test_screencast.py
    kill $PW; tools/headless-shell.sh stop
"""
RUNNING_CODE = f'Main.extensionManager.lookup("{UUID}").stateObj._current?.code'
SCANOUT_STATE = f"""(() => {{
    const scanout = {RUNNING_CODE}?._screencast;
    return scanout ? {{active: scanout.active, count: scanout.count}} : null;
}})()"""
RESTART_SCANOUT = f"""(() => {{
    const code = {RUNNING_CODE};
    code._screencast.destroy();
    code._screencast = new (code._screencast.constructor)();
    return "";
}})()"""


def on_real_session() -> bool:
    return os.environ.get("DBUS_SESSION_BUS_ADDRESS", "") in ("", f"unix:path=/run/user/{os.getuid()}/bus")


class HeadlessShell:
    def __init__(self) -> None:
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self.failures: list[str] = []

    def call(self, dest, path, iface, method, args=None, reply=None):
        return self.bus.call_sync(dest, path, iface, method, args, GLib.VariantType(reply) if reply else None,
                                  Gio.DBusCallFlags.NONE, 10000, None).unpack()

    def eval(self, js: str):
        ok, out = self.call("org.gnome.Shell", "/org/gnome/Shell", "org.gnome.Shell", "Eval",
                            GLib.Variant("(s)", (js,)), "(bs)")
        if not ok:
            raise RuntimeError(out)
        return json.loads(out) if out else None

    def scanout_state(self):
        return self.eval(SCANOUT_STATE)

    def restart_scanout(self) -> None:
        self.eval(RESTART_SCANOUT)

    def open_screencast(self) -> str:
        (session,) = self.call(SCREENCAST, "/org/gnome/Mutter/ScreenCast", SCREENCAST, "CreateSession",
                               GLib.Variant("(a{sv})", ({},)), "(o)")
        self.call(SCREENCAST, session, f"{SCREENCAST}.Session", "RecordMonitor", GLib.Variant("(sa{sv})", ("Meta-0", {})),
                  "(o)")
        self.call(SCREENCAST, session, f"{SCREENCAST}.Session", "Start")
        return session

    def close_screencast(self, session: str) -> None:
        self.call(SCREENCAST, session, f"{SCREENCAST}.Session", "Stop")

    def check(self, name: str, expected_active: bool, expected_count: int) -> None:
        found = self.scanout_state()
        expected = {"active": expected_active, "count": expected_count}
        print(f"{'ok' if found == expected else 'FALHOU'}: {name}: {found}")
        if found != expected:
            self.failures.append(name)


def pump(seconds: float) -> None:
    context = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        context.iteration(False)
        time.sleep(0.02)


def run(shell: HeadlessShell) -> None:
    shell.check("sem compartilhamento", False, 0)

    first = shell.open_screencast()
    pump(1)
    shell.check("um compartilhamento", True, 1)

    second = shell.open_screencast()
    pump(1)
    shell.check("dois compartilhamentos", True, 2)

    shell.close_screencast(first)
    pump(1)
    shell.check("fechou um, o outro segue", True, 1)

    shell.restart_scanout()
    shell.check("versão nova acha o que já estava aberto", True, 1)

    shell.close_screencast(second)
    pump(1)
    shell.check("fechou todos", False, 0)

    third = shell.open_screencast()
    pump(1)
    shell.restart_scanout()
    shell.check("desligar e ligar com um aberto", True, 1)
    shell.close_screencast(third)
    pump(1)
    shell.check("no fim", False, 0)


def main() -> int:
    if on_real_session():
        sys.exit(f"sem o D-Bus do Shell de teste\n\n{USAGE}")
    shell = HeadlessShell()
    run(shell)
    print("FALHAS:", shell.failures or "nenhuma")
    return 1 if shell.failures else 0


if __name__ == "__main__":
    sys.exit(main())
