from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from mylinux.design.components import Ring, box, button, dot, label  # noqa: E402
from mylinux.home import readings  # noqa: E402
from mylinux.home.format import cpu_model, short_duration, used_of  # noqa: E402
from mylinux.monitor.resources.core import sysinfo  # noqa: E402
from mylinux.monitor.resources.util import fmt_bytes  # noqa: E402

LOCK = "lock"
CONFIRM_S = 4.0
CONFIRM_CLASS = "confirm"


@dataclass(frozen=True)
class PowerAction:
    id: str
    icon: str
    hint: str
    verb: str


POWER_ACTIONS = (
    PowerAction(LOCK, "lock", "Bloquear a tela", "bloquear"),
    PowerAction("suspend", "moon", "Suspender (acorda no teclado)", "suspender"),
    PowerAction("restart", "restart", "Reiniciar (clique duas vezes)", "reiniciar"),
    PowerAction("turn_off", "power", "Desligar (clique duas vezes)", "desligar"),
)


def allowed_power_actions() -> list[str] | None:
    from mylinux import power

    try:
        return power.Session().available()
    except power.PowerError:
        return None


def _with_temperature(text: str, temperature: float | None) -> str:
    return text + (f" · {temperature:.0f} °C" if temperature is not None else "")


class PcCard:
    def __init__(self, window) -> None:
        self._window = window
        self._cpu = sysinfo.CpuMonitor()
        self._cpu_name = cpu_model()
        self._booted_at = time.time() - readings.uptime()
        self._pending: tuple[str, float] | None = None
        self.content = box(True, 12, vexpand=True, valign=Gtk.Align.CENTER)
        rings = box(False, 8, homogeneous=True)
        self.cpu_ring, self.gpu_ring = Ring("Processador"), Ring("Placa")
        self.memory_ring, self.disk_ring = Ring("Memória"), Ring("Armazenamento")
        for ring in (self.cpu_ring, self.gpu_ring, self.memory_ring, self.disk_ring):
            rings.append(ring)
        self.gpu_ring.set_visible(readings.has_gpu_reader())
        self.content.append(rings)
        self.content.append(self._footer())
        self.cpu_ring.set_tooltip_text(self._cpu_name)

    def _footer(self) -> Gtk.Box:
        footer = box(False, 8, halign=Gtk.Align.CENTER)
        footer.append(dot())
        self.uptime = label("", "ml-footer")
        footer.append(self.uptime)
        self.routine = label("", "ml-footer-strong")
        footer.append(self.routine)
        actions = box(False, 2, margin_start=10)
        self._power_buttons: dict[str, Gtk.Button] = {}
        for action in POWER_ACTIONS:
            widget = button(None, action.icon, "ml-icon-button", "power", hint=action.hint, icon_size=16)
            widget.connect("clicked", lambda _b, a=action: self._tapped(a))
            self._power_buttons[action.id] = widget
            actions.append(widget)
        footer.append(actions)
        return footer

    def refresh_fast(self) -> None:
        sample = self._cpu.sample()
        cores = _with_temperature(f"{self._cpu.cores} núcleos", sysinfo.cpu_temperature())
        self.cpu_ring.show(sample.total, f"{self._cpu_name} · {cores}", cores)
        memory = sysinfo.memory()
        used = memory.total - memory.available
        self.memory_ring.show(memory.total and used / memory.total, f"{fmt_bytes(used)} de {fmt_bytes(memory.total)}",
                              used_of(used, memory.total))
        self.uptime.set_label(f"Ligado há {short_duration(time.time() - self._booted_at)}")

    def show_gpu(self, gpu: readings.Gpu | None) -> None:
        if gpu is None:
            self.gpu_ring.show(None, "Sem placa NVIDIA lida agora", "")
            return
        hint = _with_temperature(f"{gpu.name} · {fmt_bytes(gpu.memory_used)} de {fmt_bytes(gpu.memory_total)}",
                                 gpu.temperature)
        self.gpu_ring.show(gpu.usage, hint, used_of(gpu.memory_used, gpu.memory_total))

    def show_disk(self, disk) -> None:
        if disk is None:
            self.disk_ring.show(None, "Não li o disco do sistema agora", "")
            return
        self.disk_ring.show(disk.frac, f"{disk.title} ({disk.kind}) · {fmt_bytes(disk.used)} de {fmt_bytes(disk.total)}"
                                       f" · {fmt_bytes(disk.free)} livres", used_of(disk.used, disk.total))

    def show_power(self, allowed: list[str] | None) -> None:
        if allowed is None:
            return
        for action_id, widget in self._power_buttons.items():
            widget.set_visible(action_id == LOCK or action_id in allowed)

    def show_routine(self, name: str) -> None:
        self.routine.set_label(name)

    def _tapped(self, action: PowerAction) -> None:
        if action.id == LOCK:
            self._run(action)
            return
        now = time.monotonic()
        pending = self._pending
        for widget in self._power_buttons.values():
            widget.remove_css_class(CONFIRM_CLASS)
        if pending is not None and pending[0] == action.id and now - pending[1] < CONFIRM_S:
            self._pending = None
            self._run(action)
            return
        self._pending = (action.id, now)
        self._power_buttons[action.id].add_css_class(CONFIRM_CLASS)
        self._window.toast(f"Clique de novo para {action.verb} o PC")
        GLib.timeout_add(int(CONFIRM_S * 1000), lambda: self._forget(action.id, now))

    def _forget(self, action_id: str, tapped_at: float) -> bool:
        if self._pending == (action_id, tapped_at):
            self._pending = None
            self._power_buttons[action_id].remove_css_class(CONFIRM_CLASS)
        return GLib.SOURCE_REMOVE

    def _run(self, action: PowerAction) -> None:
        from mylinux import power

        def work() -> None:
            try:
                session = power.Session()
                if action.id == LOCK:
                    session.lock()
                else:
                    session.run(action.id)
            except power.PowerError as exc:
                GLib.idle_add(self._window.toast, f"Não deu para {action.verb}: {exc}")

        threading.Thread(target=work, name=f"power-{action.id}", daemon=True).start()
