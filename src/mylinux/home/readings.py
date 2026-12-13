from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

MIB = 1024 * 1024
GPU_QUERY = "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu"
UNKNOWN_VALUES = ("", "[N/A]")
STOPPED = "stopped"


@dataclass
class Gpu:
    name: str
    usage: float
    memory_used: int
    memory_total: int
    temperature: float | None


def parse_gpu(text: str) -> Gpu | None:
    line = next((row for row in text.strip().splitlines() if row.strip()), "")
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 5:
        return None
    try:
        return Gpu(parts[0], float(parts[1]) / 100, int(float(parts[2])) * MIB, int(float(parts[3])) * MIB,
                   float(parts[4]) if parts[4] not in UNKNOWN_VALUES else None)
    except ValueError:
        return None


def has_gpu_reader(which=shutil.which) -> bool:
    return which("nvidia-smi") is not None


def gpu() -> Gpu | None:
    if not has_gpu_reader():
        return None
    try:
        result = subprocess.run(["nvidia-smi", GPU_QUERY, "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_gpu(result.stdout) if result.returncode == 0 else None


def uptime(text: str | None = None) -> float:
    try:
        return float((text if text is not None else Path("/proc/uptime").read_text()).split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def waiting_claude_sessions() -> int:
    try:
        from mylinux.claude import sessions

        found = sessions.shared().sessions().get("sessions", [])
    except Exception:  # noqa: BLE001
        return 0
    return sum(1 for s in found if s.get("state") == STOPPED)
