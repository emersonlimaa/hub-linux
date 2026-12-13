from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

CPU_SENSORS = ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz")
CLAUDE_USAGE_MAX_AGE_S = 300
SINK = "@DEFAULT_AUDIO_SINK@"
MAX_VOLUME_STEP = 50


def read_text(path: str | Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def cpu_temperature() -> float | None:
    best = None
    for hwmon in Path("/sys/class/hwmon").glob("hwmon*"):
        name = read_text(hwmon / "name").strip()
        if name in CPU_SENSORS and (best is None or CPU_SENSORS.index(name) < CPU_SENSORS.index(best[0])):
            best = (name, hwmon / "temp1_input")
    if best is None:
        return None
    try:
        return int(read_text(best[1]).strip()) / 1000
    except ValueError:
        return None


def meminfo() -> dict[str, int]:
    memory = {}
    for line in read_text("/proc/meminfo").splitlines():
        name, _, value = line.partition(":")
        if value:
            memory[name] = int(value.split()[0])
    return memory


def disk_usage(path: str = "/") -> dict | None:
    try:
        vfs = os.statvfs(path)
    except OSError:
        return None
    return {"used": (vfs.f_blocks - vfs.f_bfree) * vfs.f_frsize, "total": vfs.f_blocks * vfs.f_frsize}


def uptime_seconds() -> int | None:
    try:
        return int(float(read_text("/proc/uptime").split()[0]))
    except (IndexError, ValueError):
        return None


def claude_usage() -> dict | None:
    from mylinux.bar import claude

    try:
        data = json.loads(claude.OUTPUT.read_text(encoding="utf-8"))
        if time.time() - claude.OUTPUT.stat().st_mtime >= CLAUDE_USAGE_MAX_AGE_S:
            return None
    except (OSError, ValueError):
        return None
    return {"tokens": data.get("tokens", 0), "resetsAt": data.get("reset"), "sessions": data.get("sessions", 0)}


class CpuMeter:
    def __init__(self) -> None:
        self._last: tuple[int, int] | None = None
        self.percent = 0

    def sample(self) -> int:
        fields = read_text("/proc/stat").split("\n")[0].split()[1:]
        if len(fields) >= 5:
            numbers = [int(f) for f in fields]
            idle, total = numbers[3] + numbers[4], sum(numbers)
            if self._last is not None and total > self._last[1]:
                self.percent = round(100 * (1 - (idle - self._last[0]) / (total - self._last[1])))
            self._last = (idle, total)
        return max(0, min(100, self.percent))


def system_state(cpu: CpuMeter) -> dict:
    memory = meminfo()
    total_kb, free_kb = memory.get("MemTotal", 0), memory.get("MemAvailable", 0)
    temperature = cpu_temperature()
    return {
        "cpu": cpu.sample(),
        "ram": round(100 * (1 - free_kb / total_kb)) if total_kb else 0,
        "temperature": round(temperature) if temperature is not None else None,
        "claude": claude_usage(),
        "memory": {"used": (total_kb - free_kb) * 1024, "total": total_kb * 1024} if total_kb else None,
        "disk": disk_usage(),
        "uptime": uptime_seconds(),
    }


def volume() -> dict | None:
    try:
        out = subprocess.run(["wpctl", "get-volume", SINK], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    parts = out.split()
    if len(parts) < 2:
        return None
    try:
        return {"level": round(float(parts[1]), 2), "muted": "[MUTED]" in out}
    except ValueError:
        return None


def toggle_mute() -> None:
    subprocess.run(["wpctl", "set-mute", SINK, "toggle"], check=True, timeout=3)


def change_volume(step: int) -> None:
    step = max(-MAX_VOLUME_STEP, min(MAX_VOLUME_STEP, step))
    change = f"{abs(step)}%{'+' if step > 0 else '-'}"
    subprocess.run(["wpctl", "set-volume", "-l", "1.0", SINK, change], check=True, timeout=3)
