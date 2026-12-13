from __future__ import annotations

from mylinux.downloads.base import CANCELED, COMPLETED, FAILED, PAUSED, QUEUED, RUNNING, Download

KILO = 1000


def _decimal(value: float, places: int = 1) -> str:
    return f"{value:.{places}f}".replace(".", ",")


def size_text(value: float | None) -> str:
    if value is None:
        return ""
    if value < KILO:
        return f"{int(value)} B"
    if value < KILO**2:
        return f"{round(value / KILO)} KB"
    if value < KILO**3:
        return f"{_decimal(value / KILO**2)} MB"
    return f"{_decimal(value / KILO**3)} GB"


def speed_text(value: float | None) -> str:
    return f"{size_text(value)}/s" if value else ""


def clock_text(seconds: int | None) -> str:
    if seconds is None:
        return ""
    hours, rest = divmod(int(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def amount_text(download: Download) -> str:
    if download.downloaded is not None and download.total:
        return f"{size_text(download.downloaded)} de {size_text(download.total)}"
    if download.downloaded is not None:
        return size_text(download.downloaded)
    if download.fraction is not None:
        return f"{round(download.fraction * 100)}%"
    return ""


def _running_parts(download: Download) -> list[str]:
    parts = [amount_text(download) or "Começando…"]
    if download.speed:
        parts.append(speed_text(download.speed))
        if download.eta is not None:
            parts.append(f"falta {clock_text(download.eta)}")
    if download.message:
        parts.append(download.message)
    return parts


def progress_line(download: Download) -> str:
    if download.state == RUNNING:
        parts = _running_parts(download)
    elif download.state == QUEUED:
        parts = ["Na fila", size_text(download.total)]
    elif download.state == PAUSED:
        parts = ["Pausado", amount_text(download)]
    elif download.state == COMPLETED:
        parts = [download.message or "Concluído", size_text(download.total)]
    elif download.state == FAILED:
        parts = [download.message or "Deu erro"]
    elif download.state == CANCELED:
        parts = ["Cancelado"]
    else:
        parts = []
    return " · ".join(part for part in parts if part)
