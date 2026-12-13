from __future__ import annotations

import os
import subprocess

_UNITS = ("B", "KB", "MB", "GB", "TB", "PB")


def _with_decimal_comma(text: str) -> str:
    return text.replace(".", ",")


def fmt_bytes(n: float) -> str:
    value = float(max(n or 0, 0))
    unit = 0
    while value >= 1024 and unit < len(_UNITS) - 1:
        value /= 1024.0
        unit += 1
    decimals = 0 if unit == 0 or value >= 100 else 1
    return _with_decimal_comma(f"{value:.{decimals}f}") + f" {_UNITS[unit]}"


def fmt_pct(frac: float, decimals: int = 0) -> str:
    return _with_decimal_comma(f"{frac * 100:.{decimals}f}") + "%"


def fmt_int(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def fmt_duration(seconds: float) -> str:
    rest = int(max(seconds, 0))
    days, rest = divmod(rest, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, rest = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h {minutes}min"
    if hours:
        return f"{hours}h {minutes}min"
    if minutes:
        return f"{minutes}min {rest}s"
    return f"{rest}s"


def fmt_elapsed(seconds: float) -> str:
    if seconds < 1:
        return f"{seconds * 1000:.0f} ms"
    return _with_decimal_comma(f"{seconds:.1f}") + " s"


def shorten_path(path: str, keep: int = 3) -> str:
    home = os.path.expanduser("~")
    if path == home:
        return "Pasta pessoal"
    if path.startswith(home + os.sep):
        path = "~" + path[len(home):]
    parts = path.split(os.sep)
    if len(parts) > keep + 1:
        return os.sep.join(["…"] + parts[-keep:])
    return path


def read_text(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return ""


def read_bytes(path: str) -> bytes:
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError:
        return b""


def plain_env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(LC_ALL="C", LANG="C", DEBIAN_FRONTEND="noninteractive")
    return env


def run(argv: list[str], timeout: int = 60) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=plain_env(),
            stdin=subprocess.DEVNULL,
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
