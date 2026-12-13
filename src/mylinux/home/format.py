from __future__ import annotations

import time
from pathlib import Path

from mylinux.design.data import AC_MODE, AcMode

GB = 1024 ** 3
TB = 1024 * GB
TB_FROM = 2000 * GB


def short_duration(seconds: float) -> str:
    minutes = int(seconds // 60)
    days, minutes = divmod(minutes, 60 * 24)
    hours, minutes = divmod(minutes, 60)
    if days:
        return f"{days} d {hours} h"
    return f"{hours} h" if hours else f"{max(1, minutes)} min"


def used_of(used: float, total: float) -> str:
    if not total:
        return ""
    unit, base = ("TB", TB) if total >= TB_FROM else ("GB", GB)
    decimals = 1 if total / base < 100 else 0

    def number(value: float) -> str:
        return f"{value / base:.{decimals}f}".replace(".", ",").removesuffix(",0")

    return f"{number(used)} de {number(total)} {unit}"


def greeting(hour: int | None = None) -> str:
    h = time.localtime().tm_hour if hour is None else hour
    if h < 5:
        return "Boa noite"
    if h < 12:
        return "Bom dia"
    return "Boa tarde" if h < 18 else "Boa noite"


def mode_label(mode: AcMode) -> str:
    current = mode.current_name
    if not current:
        return mode.name or "Modo"
    if mode.instance == AC_MODE or not mode.name:
        return current
    return f"{mode.name} {current}"


def cpu_model(cpuinfo: Path = Path("/proc/cpuinfo")) -> str:
    try:
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip().replace("(R)", "").replace("(TM)", "")
    except OSError:
        pass
    return "Processador"
