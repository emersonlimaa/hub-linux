import pytest

from mylinux.design.data import AcMode
from mylinux.home import format as fmt
from mylinux.home import readings


def test_reads_the_gpu_from_nvidia_smi():
    gpu = readings.parse_gpu("NVIDIA GeForce RTX 5070, 12, 3499, 12227, 47\n")
    assert gpu.name == "NVIDIA GeForce RTX 5070"
    assert gpu.usage == 0.12
    assert gpu.memory_used == 3499 * 1024 * 1024 and gpu.memory_total == 12227 * 1024 * 1024
    assert gpu.temperature == 47
    assert readings.parse_gpu("") is None
    assert readings.parse_gpu("x, y") is None
    assert readings.parse_gpu("Card, 5, 100, 200, [N/A]").temperature is None


def test_uptime():
    assert readings.uptime("12345.67 999.0\n") == 12345.67
    assert readings.uptime("garbage") == 0.0


def test_waiting_claude_sessions(monkeypatch):
    from mylinux.claude import sessions

    class Claude:
        def sessions(self):
            return {"sessions": [{"state": "stopped"}, {"state": "working"}, {"state": "stopped"}]}

    monkeypatch.setattr(sessions, "shared", lambda: Claude())
    assert readings.waiting_claude_sessions() == 2

    def broken():
        raise RuntimeError("no D-Bus")

    monkeypatch.setattr(sessions, "shared", broken)
    assert readings.waiting_claude_sessions() == 0


def test_amount_under_each_ring():
    assert fmt.used_of(20.1 * fmt.GB, 32.8 * fmt.GB) == "20,1 de 32,8 GB"
    assert fmt.used_of(366 * fmt.GB, 982 * fmt.GB) == "366 de 982 GB"
    assert fmt.used_of(1.2 * fmt.TB, 4 * fmt.TB) == "1,2 de 4 TB"
    assert fmt.used_of(2 * fmt.GB, 12 * fmt.GB) == "2 de 12 GB"
    assert fmt.used_of(5, 0) == ""


def test_ring_amounts_use_the_same_units_as_the_monitor():
    from mylinux.monitor.resources.util import fmt_bytes

    total = 3_548_000_000
    assert fmt.used_of(total / 2, total).endswith(fmt_bytes(total))


def test_short_duration_and_greeting():
    assert fmt.short_duration(35 * 60) == "35 min"
    assert fmt.short_duration(9 * 3600 + 5) == "9 h"
    assert fmt.short_duration(38 * 3600) == "1 d 14 h"
    assert fmt.short_duration(10) == "1 min"
    assert [fmt.greeting(h) for h in (3, 8, 14, 20)] == ["Boa noite", "Bom dia", "Boa tarde", "Boa noite"]


def test_mode_label():
    cool = AcMode("AC.ACMode", "Modo", "ACMode.cool", [("ACMode.cool", "Frio")])
    fan = AcMode("AC.FanMode", "Ventilação", "auto", [("auto", "Auto")])
    assert fmt.mode_label(cool) == "Frio"
    assert fmt.mode_label(fan) == "Ventilação Auto"
    assert fmt.mode_label(AcMode("AC.FanMode", "Ventilação", None, [("auto", "Auto")])) == "Ventilação"
    assert fmt.mode_label(AcMode("x", "", None, [])) == "Modo"


def test_cpu_model(tmp_path):
    cpuinfo = tmp_path / "cpuinfo"
    cpuinfo.write_text("processor\t: 0\nmodel name\t: AMD Ryzen(TM) 7 Processor\n")
    assert fmt.cpu_model(cpuinfo) == "AMD Ryzen 7 Processor"
    assert fmt.cpu_model(tmp_path / "missing") == "Processador"


def test_power_actions_on_the_pc_card():
    from mylinux import power
    from mylinux.home.pc_card import LOCK, POWER_ACTIONS

    ids = [a.id for a in POWER_ACTIONS]
    assert ids == ["lock", "suspend", "restart", "turn_off"]
    assert set(ids) - {LOCK} == set(power.ACTIONS)


def test_gpu_ring_only_where_nvidia_smi_exists(monkeypatch):
    gi = pytest.importorskip("gi")
    gi.require_version("Adw", "1")
    from gi.repository import Adw

    Adw.init()
    from mylinux.home.pc_card import PcCard

    assert readings.has_gpu_reader(which=lambda name: "/usr/bin/nvidia-smi")
    monkeypatch.setattr(readings, "has_gpu_reader", lambda: False)
    assert not PcCard(None).gpu_ring.get_visible()
    monkeypatch.setattr(readings, "has_gpu_reader", lambda: True)
    assert PcCard(None).gpu_ring.get_visible()
