from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

Say = Callable[[str], object]

MISSING_UV = "falta o uv (o instalador de Python): instale e rode de novo"


def uv_binary() -> str | None:
    found = shutil.which("uv")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / "uv"
    return str(local) if local.exists() else None


def python_of(venv: Path) -> Path:
    return venv / "bin" / "python"


def has_modules(venv: Path, *modules: str) -> bool:
    return python_of(venv).exists() and all(any(venv.glob(f"lib/python*/site-packages/{m}")) for m in modules)


def last_line(result: subprocess.CompletedProcess | subprocess.CalledProcessError) -> str:
    lines = (result.stderr or result.stdout or "").strip().splitlines()
    return lines[-1][:200] if lines else "?"


def _create(uv: str, venv: Path, python: str, purpose: str, say: Say) -> None:
    if python_of(venv).exists():
        return
    say(f"criando o ambiente {purpose} (Python {python})…")
    subprocess.run([uv, "venv", "--python", python, str(venv)], check=True, capture_output=True, text=True)


def _install(uv: str, venv: Path, packages: tuple[str, ...], name: str, offline: bool, say: Say) -> None:
    say(f"instalando {name}" + (" (do cache)" if offline else " (da internet)") + "…")
    command = [uv, "pip", "install", "--python", str(python_of(venv)), *packages, *(["--offline"] if offline else [])]
    subprocess.run(command, check=True, capture_output=True, text=True)


def prepare(uv: str, venv: Path, python: str, purpose: str, packages: tuple[str, ...], name: str, say: Say) -> bool:
    venv.parent.mkdir(parents=True, exist_ok=True)
    for offline in (True, False):
        try:
            _create(uv, venv, python, purpose, say)
            _install(uv, venv, packages, name, offline, say)
            return True
        except subprocess.CalledProcessError as exc:
            if not offline:
                say(f"não deu: {last_line(exc)}")
    return False
