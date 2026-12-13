from __future__ import annotations

import os
import signal
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk, Pango  # noqa: E402

from ..core import sysinfo  # noqa: E402
from ..util import fmt_bytes, fmt_duration, fmt_int, fmt_pct  # noqa: E402
from . import widgets as w  # noqa: E402

PROCESS_ROWS = 6
PROCESS_COUNT_EVERY = 4
SLOW_READINGS_EVERY = 2
NETWORK_COLOR = "#4a7fc1"


@dataclass
class _DiskRow:
    row: Adw.PreferencesRow
    meter: w.BarMeter
    name: Gtk.Label
    detail: Gtk.Label
    free: Gtk.Label


class _ProcessRow:
    def __init__(self, ask_kill) -> None:
        self.row = Adw.ActionRow(use_markup=False, visible=False)
        self.cpu = w.value_label("—")
        self.cpu.set_size_request(64, -1)
        self.memory = w.value_label("—")
        self.memory.set_size_request(82, -1)
        self.kill = Gtk.Button(icon_name="window-close-symbolic", valign=Gtk.Align.CENTER,
                               tooltip_text="Encerrar este programa")
        self.kill.add_css_class("flat")
        self.kill.connect("clicked", lambda _b: ask_kill(self.process))
        for suffix in (self.cpu, self.memory, self.kill):
            self.row.add_suffix(suffix)
        self.process: sysinfo.Process | None = None

    def show(self, process: sysinfo.Process | None) -> None:
        self.process = process
        self.row.set_visible(process is not None)
        if process is None:
            return
        self.row.set_title(process.name)
        self.row.set_subtitle(process.cmdline[:110] if process.cmdline != process.name else f"PID {process.pid}")
        self.cpu.set_label(fmt_pct(process.cpu, 1))
        self.memory.set_label(fmt_bytes(process.rss))
        self.kill.set_visible(process.own)


def _frequency(mhz: float) -> str:
    return f"{mhz / 1000:.1f} GHz".replace(".", ",") if mhz else "—"


class DashboardPage(Gtk.ScrolledWindow):
    def __init__(self, host) -> None:
        super().__init__(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.host = host
        self.cpu = sysinfo.CpuMonitor()
        self.net = sysinfo.NetMonitor()
        self.processes = sysinfo.ProcessMonitor()
        self._disk_rows: dict[str, _DiskRow] = {}
        self._tick = 0
        self._counts = (0, 0)

        box = w.page_box(spacing=18, top=18)
        for build in (self._build_gauges, self._build_cpu, self._build_memory, self._build_disks,
                      self._build_network, self._build_processes, self._build_system):
            box.append(build())
        self.set_child(Adw.Clamp(maximum_size=1000, tightening_threshold=860, child=box))
        self.refresh()

    def _build_gauges(self) -> Gtk.Widget:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, homogeneous=True)
        self.cpu_gauge = w.RingGauge("Processador")
        self.memory_gauge = w.RingGauge("Memória")
        self.disk_gauge = w.RingGauge("Disco do sistema")
        self.swap_gauge = w.RingGauge("Memória virtual")
        for gauge in (self.cpu_gauge, self.memory_gauge, self.disk_gauge, self.swap_gauge):
            row.append(gauge)
        return w.card(row, padding=16)

    def _build_cpu(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Processador")
        self.cpu_row = Adw.ActionRow(title=self.cpu.model, subtitle="—")
        self.cpu_row.add_prefix(w.icon_image("computer-symbolic", 24))
        group.add(self.cpu_row)

        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        label = w.dim("Uso por núcleo")
        label.set_hexpand(True)
        self.temperature_label = w.value_label("—")
        head.append(label)
        head.append(self.temperature_label)
        inner.append(head)
        self.core_bars = w.CoreBars()
        inner.append(self.core_bars)
        self.cpu_history = w.Sparkline(points=90, height=46)
        inner.append(self.cpu_history)
        group.add(w.group_row(inner))
        return group

    def _build_memory(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Memória")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        memory_box, self.memory_bar, self.memory_value = w.bar_row("Memória em uso")
        inner.append(memory_box)
        swap_box, self.swap_bar, self.swap_value = w.bar_row("Memória virtual (swap)")
        inner.append(swap_box)
        self.memory_detail = w.dim("—")
        inner.append(self.memory_detail)
        group.add(w.group_row(inner))
        return group

    def _build_disks(self) -> Gtk.Widget:
        self.disks_group = Adw.PreferencesGroup(
            title="Discos", description="Clique em analisar para ver o que ocupa o espaço")
        return self.disks_group

    def _disk_row(self, disk: sysinfo.Disk) -> _DiskRow:
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        icon = w.icon_image("drive-removable-media-symbolic" if disk.removable else "drive-harddisk-symbolic", 26)
        icon.set_valign(Gtk.Align.CENTER)
        top.append(icon)

        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True, valign=Gtk.Align.CENTER)
        name = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        name.add_css_class("heading")
        texts.append(name)
        detail = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
        detail.add_css_class("caption")
        detail.add_css_class("dim-label")
        texts.append(detail)
        top.append(texts)

        free = Gtk.Label(xalign=1, valign=Gtk.Align.CENTER)
        free.add_css_class("numeric")
        top.append(free)

        analyze = Gtk.Button(icon_name="edit-find-symbolic", valign=Gtk.Align.CENTER,
                             tooltip_text="Ver o que ocupa espaço neste disco")
        analyze.add_css_class("flat")
        analyze.connect("clicked", lambda _b, path=disk.mountpoint: self.host.analyze_path(path))
        top.append(analyze)
        inner.append(top)

        meter = w.BarMeter(height=9)
        inner.append(meter)
        return _DiskRow(w.group_row(inner, pad=12), meter, name, detail, free)

    def _build_network(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Rede")
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)
        self.download_label = Gtk.Label(label="↓ —", xalign=0)
        self.download_label.add_css_class("numeric")
        self.upload_label = Gtk.Label(label="↑ —", xalign=0)
        self.upload_label.add_css_class("numeric")
        self.interfaces_label = w.dim("—")
        self.interfaces_label.set_hexpand(True)
        self.interfaces_label.set_xalign(1)
        for label in (self.download_label, self.upload_label, self.interfaces_label):
            top.append(label)
        inner.append(top)
        self.network_history = w.Sparkline(points=90, height=40, color=NETWORK_COLOR)
        inner.append(self.network_history)
        group.add(w.group_row(inner))
        return group

    def _build_processes(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Quem está consumindo agora",
                                     description="Atualiza a cada poucos segundos")
        self.process_rows = [_ProcessRow(self._ask_kill) for _ in range(PROCESS_ROWS)]
        for process_row in self.process_rows:
            group.add(process_row.row)
        return group

    def _ask_kill(self, process: sysinfo.Process | None) -> None:
        if process is None:
            return
        pid, name = process.pid, process.name
        dialog = Adw.AlertDialog(
            heading=f"Encerrar “{name}”?",
            body="O programa será fechado. Trabalhos não salvos podem ser perdidos.")
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("kill", "Encerrar")
        dialog.set_response_appearance("kill", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")

        def done(_dialog, response) -> None:
            if dialog.choose_finish(response) != "kill":
                return
            try:
                os.kill(pid, signal.SIGTERM)
                self.host.toast(f"“{name}” foi encerrado.")
            except OSError:
                self.host.toast("Não foi possível encerrar o programa.")

        dialog.choose(self.host, None, done)

    def _build_system(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(title="Sistema")
        self.uptime_row = Adw.ActionRow(title="Ligado há", subtitle="—")
        self.battery_row = Adw.ActionRow(title="Bateria", subtitle="—", visible=False)
        rows = (
            (Adw.ActionRow(title="Sistema", subtitle=sysinfo.distro()), "emblem-system-symbolic"),
            (self.uptime_row, "alarm-symbolic"),
            (Adw.ActionRow(title="Núcleo e ambiente", subtitle=f"Linux {sysinfo.kernel()} · {sysinfo.desktop()}"),
             "application-x-firmware-symbolic"),
            (self.battery_row, "battery-symbolic"),
        )
        for row, icon in rows:
            row.add_prefix(w.icon_image(icon, 24))
            group.add(row)
        return group

    def refresh(self) -> None:
        self._tick += 1
        slow_turn = self._tick % SLOW_READINGS_EVERY == 1
        self._refresh_cpu()
        self._refresh_memory()
        if slow_turn:
            self._refresh_disks()
        self._refresh_network()
        if slow_turn:
            self._refresh_processes()
        self._refresh_system()

    def _refresh_cpu(self) -> None:
        sample = self.cpu.sample()
        self.cpu_gauge.update(sample.total, fmt_pct(sample.total),
                              f"{self.cpu.cores} núcleos · {self.cpu.threads} threads", w.usage_color(sample.total))
        self.core_bars.update(sample.per_core)
        self.cpu_history.push(sample.total)
        if self._tick % PROCESS_COUNT_EVERY == 1:
            self._counts = sysinfo.process_count()
        processes, threads = self._counts
        load = sysinfo.load_average()[0]
        self.cpu_row.set_subtitle(f"{_frequency(sample.freq_mhz)} · carga {load:.2f} · "
                                  f"{fmt_int(processes)} processos · {fmt_int(threads)} threads")
        temperature = sysinfo.cpu_temperature()
        self.temperature_label.set_label(f"{temperature:.0f} °C" if temperature else "—")

    def _refresh_memory(self) -> None:
        mem = sysinfo.memory()
        color = w.usage_color(mem.frac)
        self.memory_gauge.update(mem.frac, fmt_pct(mem.frac), f"{fmt_bytes(mem.used)} de {fmt_bytes(mem.total)}",
                                 color)
        self.memory_bar.update(mem.frac, color)
        self.memory_value.set_label(f"{fmt_bytes(mem.used)} / {fmt_bytes(mem.total)}")
        swap_color = w.usage_color(mem.swap_frac)
        self.swap_bar.update(mem.swap_frac, swap_color)
        if mem.swap_total:
            self.swap_value.set_label(f"{fmt_bytes(mem.swap_used)} / {fmt_bytes(mem.swap_total)}")
            self.swap_gauge.update(mem.swap_frac, fmt_pct(mem.swap_frac), fmt_bytes(mem.swap_used), swap_color)
        else:
            self.swap_value.set_label("não configurada")
            self.swap_gauge.update(mem.swap_frac, "—", "sem swap", swap_color)
        self.memory_detail.set_label(f"Disponível {fmt_bytes(mem.available)} · em cache "
                                     f"{fmt_bytes(mem.cache_total)} · livre {fmt_bytes(mem.free)}")

    def _refresh_disks(self) -> None:
        disks = sysinfo.disks()
        mounted = {disk.mountpoint for disk in disks}
        for mountpoint in [m for m in self._disk_rows if m not in mounted]:
            self.disks_group.remove(self._disk_rows.pop(mountpoint).row)
        for disk in disks:
            row = self._disk_rows.get(disk.mountpoint)
            if row is None:
                row = self._disk_rows[disk.mountpoint] = self._disk_row(disk)
                self.disks_group.add(row.row)
            color = w.usage_color(disk.frac)
            row.name.set_label(disk.title)
            row.detail.set_label(f"{disk.kind} · {disk.fs_label} · {disk.mountpoint}")
            row.free.set_label(f"{fmt_bytes(disk.free)} livres de {fmt_bytes(disk.total)}")
            row.meter.update(disk.frac, color)
            if disk.mountpoint == "/":
                self.disk_gauge.update(disk.frac, fmt_pct(disk.frac), f"{fmt_bytes(disk.free)} livres", color)

    def _refresh_network(self) -> None:
        net = self.net.sample()
        self.download_label.set_label(f"↓ {fmt_bytes(net.rx_rate)}/s")
        self.upload_label.set_label(f"↑ {fmt_bytes(net.tx_rate)}/s")
        self.interfaces_label.set_label(f"{', '.join(net.interfaces[:3]) or 'sem conexão'} · "
                                        f"total {fmt_bytes(net.rx_total)} recebidos")
        self.network_history.push(net.rx_rate + net.tx_rate)

    def _refresh_processes(self) -> None:
        processes = self.processes.sample(limit=PROCESS_ROWS)
        for index, process_row in enumerate(self.process_rows):
            process_row.show(processes[index] if index < len(processes) else None)

    def _refresh_system(self) -> None:
        self.uptime_row.set_subtitle(fmt_duration(sysinfo.uptime_seconds()))
        battery = sysinfo.battery()
        if battery:
            left = f" · {fmt_duration(battery.time_left)} restantes" if battery.time_left else ""
            self.battery_row.set_visible(True)
            self.battery_row.set_subtitle(f"{fmt_pct(battery.percent)} · {battery.status}{left}")
