from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def proc_start(proc: Path, pid: int) -> str | None:
    try:
        with open(proc / str(pid) / "stat", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return None
    fields = text[text.rfind(")") + 2:].split()
    return fields[19] if len(fields) > 19 else None


def option(argv: list[str], *names: str) -> str | None:
    for index, arg in enumerate(argv):
        for name in names:
            if arg == name and index + 1 < len(argv):
                return argv[index + 1]
            if name.startswith("--") and arg.startswith(name + "="):
                return arg[len(name) + 1:]
    return None


@dataclass
class Headless:
    pid: int
    session: str | None
    name: str | None
    cwd: str


def _is_headless_claude(argv: list[str]) -> bool:
    is_claude = any(os.path.basename(a) == "claude" or "claude-code" in a for a in argv[:2])
    return is_claude and ("-p" in argv or "--print" in argv)


def _own_argv(base: Path, uid: int) -> list[str] | None:
    try:
        if base.stat().st_uid != uid:
            return None
        with open(base / "cmdline", "rb") as handle:
            return [a.decode("utf-8", "replace") for a in handle.read().split(b"\0") if a]
    except OSError:
        return None


def headless_processes(proc: Path) -> list[Headless]:
    try:
        entries = [e for e in os.listdir(proc) if e.isdigit()]
    except OSError:
        return []
    uid = os.getuid()
    found = []
    for entry in entries:
        base = proc / entry
        argv = _own_argv(base, uid)
        if not argv or not _is_headless_claude(argv):
            continue
        try:
            cwd = os.readlink(base / "cwd")
        except OSError:
            cwd = ""
        session = option(argv, "--resume", "-r", "--session-id")
        found.append(Headless(int(entry), session, option(argv, "--name", "-n"), cwd))
    return found
