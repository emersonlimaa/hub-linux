from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

from mylinux.servers.health import ON, Container, ServerStatus, Usage, decimal_text, down, uptime_text
from mylinux.servers.registry import SshServer

TIMEOUT_S = 15
SEPARATOR = "@@"
SECTIONS = 5
REMOTE_SCRIPT = (
    f"cat /proc/loadavg; echo {SEPARATOR}; "
    f"cat /proc/meminfo; echo {SEPARATOR}; "
    f"df -kP /; echo {SEPARATOR}; "
    f"cat /proc/uptime; echo {SEPARATOR}; "
    "docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}' 2>/dev/null || true"
)
KNOWN_FAILURES = (
    ("Host key verification failed", "Chave do servidor desconhecida: conecte uma vez pelo terminal para aceitá-la."),
    ("Permission denied", "Acesso negado: o servidor precisa aceitar login por chave, sem senha."),
    ("Could not resolve hostname", "Endereço não encontrado"),
    ("Connection refused", "Conexão recusada"),
    ("timed out", "Sem resposta"),
    ("No route to host", "Sem resposta"),
)

Run = Callable[..., subprocess.CompletedProcess]


def ssh_command(server: SshServer) -> list[str]:
    command = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-p", str(server.port)]
    if server.user:
        command += ["-l", server.user]
    if server.key_path:
        command += ["-i", str(Path(server.key_path).expanduser())]
    return [*command, "--", server.host.strip("[]"), REMOTE_SCRIPT]


def split_sections(output: str) -> list[list[str]]:
    sections: list[list[str]] = [[]]
    for line in output.splitlines():
        if line.strip() == SEPARATOR:
            sections.append([])
        else:
            sections[-1].append(line)
    return sections + [[] for _ in range(SECTIONS - len(sections))]


def parse_load(lines: list[str]) -> float | None:
    try:
        return float(lines[0].split()[0])
    except (IndexError, ValueError):
        return None


def parse_memory(lines: list[str]) -> Usage | None:
    values: dict[str, int] = {}
    for line in lines:
        name, _, rest = line.partition(":")
        words = rest.split()
        if words and words[0].isdigit():
            values[name.strip()] = int(words[0]) * 1024
    total, available = values.get("MemTotal"), values.get("MemAvailable")
    if not total or available is None:
        return None
    return Usage(total - available, total)


def parse_disk(lines: list[str]) -> Usage | None:
    try:
        columns = lines[1].split()
        return Usage(int(columns[2]) * 1024, int(columns[1]) * 1024)
    except (IndexError, ValueError):
        return None


def parse_uptime(lines: list[str]) -> int | None:
    try:
        return int(float(lines[0].split()[0]))
    except (IndexError, ValueError):
        return None


def parse_containers(lines: list[str]) -> tuple[Container, ...]:
    parts = (line.split("\t") for line in lines)
    return tuple(Container(*p) for p in parts if len(p) == 3)


def status_text(uptime: int | None, load: float | None, containers: tuple[Container, ...]) -> str:
    parts = []
    if uptime is not None:
        parts.append(f"Ligado há {uptime_text(uptime)}")
    if load is not None:
        parts.append(f"carga {decimal_text(load)}")
    if containers:
        parts.append(f"{len(containers)} contêiner{'es' if len(containers) != 1 else ''}")
    return " · ".join(parts) or "No ar"


def status_from_report(output: str) -> ServerStatus:
    load_lines, memory_lines, disk_lines, uptime_lines, container_lines = split_sections(output)[:SECTIONS]
    load, uptime = parse_load(load_lines), parse_uptime(uptime_lines)
    containers = parse_containers(container_lines)
    return ServerStatus(ON, status_text(uptime, load, containers), memory=parse_memory(memory_lines),
                        disk=parse_disk(disk_lines), uptime=uptime, load=load, containers=containers)


def failure_text(stderr: str, returncode: int) -> str:
    for marker, text in KNOWN_FAILURES:
        if marker in stderr:
            return text
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return lines[-1] if lines else f"O ssh saiu com o código {returncode}"


def check_ssh(server: SshServer, run: Run = subprocess.run) -> ServerStatus:
    try:
        done = run(ssh_command(server), capture_output=True, text=True, timeout=TIMEOUT_S, stdin=subprocess.DEVNULL)
    except FileNotFoundError:
        return down("O comando ssh não está instalado neste PC.")
    except subprocess.TimeoutExpired:
        return down(f"Sem resposta em {TIMEOUT_S} s")
    if done.returncode != 0:
        return down(failure_text(done.stderr or "", done.returncode))
    return status_from_report(done.stdout or "")
