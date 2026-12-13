#!/usr/bin/python3 -I
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

if not __package__:
    _script = Path(__file__).resolve()
    _library = _script.with_name("lib")
    sys.path.insert(0, str(_library if _library.is_dir() else _script.parents[4]))

from mylinux.monitor.resources.core import hardware, packages, scanner  # noqa: E402
from mylinux.monitor.resources.core.privileged import ERROR, FINISH, PROGRESS, RESULT, STATUS  # noqa: E402
from mylinux.monitor.resources.util import run  # noqa: E402

DRY_RUN_FLAG = "--dry-run"
SAFE_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
APT_NAME = re.compile(r"^[a-z0-9][a-z0-9+._-]*(:[a-z0-9-]+)?$")
SNAP_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FLATPAK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
CLEANABLE_ROOTS = ("/var/cache/", "/var/tmp/", "/var/log/journal/", "/var/lib/snapd/cache/",
                   "/var/crash/", "/root/.cache/")
JOURNAL_LIMIT = "200M"
SCAN_STATUS_INTERVAL = 0.25

_APT_MESSAGES = (
    (re.compile(r"^Removing ([^ ]+)"), "Removendo {0}…"),
    (re.compile(r"^Purging configuration files for ([^ ]+)"), "Apagando configurações de {0}…"),
    (re.compile(r"^Unpacking ([^ ]+)"), "Preparando {0}…"),
    (re.compile(r"^Setting up ([^ ]+)"), "Configurando {0}…"),
    (re.compile(r"^Processing triggers for ([^ ]+)"), "Atualizando {0}…"),
    (re.compile(r"^\(Reading database"), "Lendo a lista de arquivos…"),
    (re.compile(r"^Del(?:eting)? "), "Apagando arquivos baixados…"),
)
_APT_STATUS_OPTIONS = ["-o", "APT::Status-Fd=1", "-o", "Dpkg::Use-Pty=0"]
_TRIMMED_LINE = re.compile(r"^(\S+).*\(([\d,.]+ [KMGT]?i?B)\)")


class HelperError(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


def emit(kind: str, text: str = "") -> None:
    sys.stdout.write(f"{kind}|{text}\n")
    sys.stdout.flush()


def status(text: str) -> None:
    emit(STATUS, text)


def progress(value: float) -> None:
    emit(PROGRESS, f"{value:.4f}")


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(LC_ALL="C", LANG="C", DEBIAN_FRONTEND="noninteractive", DEBIAN_PRIORITY="critical", PATH=SAFE_PATH)
    return env


def _stdout_of(argv: list[str]) -> str:
    return subprocess.run(argv, capture_output=True, text=True, env=_env(), errors="replace").stdout


def translate_apt(line: str) -> str:
    for pattern, template in _APT_MESSAGES:
        found = pattern.match(line)
        if found:
            return template.format(*found.groups())
    return ""


class AptReporter:
    def __init__(self, expected_steps: int = 0) -> None:
        self.expected_steps = expected_steps
        self.steps = 0

    def __call__(self, line: str) -> None:
        if line.startswith(("pmstatus:", "dlstatus:")):
            self._status_fd_line(line)
        elif line.startswith(("E:", "dpkg: error")):
            emit(ERROR, line.split(":", 1)[-1].strip())
        elif message := translate_apt(line):
            self.steps += 1
            if self.expected_steps:
                progress(min(0.98, self.steps / self.expected_steps))
            status(message)

    @staticmethod
    def _status_fd_line(line: str) -> None:
        parts = line.split(":", 3)
        if len(parts) != 4:
            return
        try:
            progress(max(0.0, min(1.0, float(parts[2]) / 100.0)))
        except ValueError:
            pass
        text = parts[3].strip()
        message = translate_apt(text)
        if message:
            status(message)
        elif text and not text.startswith(("Running", "Installing")):
            status(text if text.endswith("…") else f"{text}…")


def _ignore(_line: str) -> None:
    pass


def validated_apt_names(names: list[str]) -> list[str]:
    installed = packages.apt_packages()
    valid = []
    for raw in names:
        name = raw.strip()
        if not APT_NAME.match(name):
            raise HelperError("Nome de pacote inválido.")
        base = packages.base_name(name)
        if packages.is_protected_apt(base):
            raise HelperError(f"“{base}” faz parte do sistema e não pode ser removido.")
        info = installed.get(base)
        if info is None:
            raise HelperError(f"“{base}” não está instalado.")
        if info.essential or info.priority in packages.REQUIRED_PRIORITIES:
            raise HelperError(f"“{base}” é essencial para o sistema e foi mantido.")
        valid.append(base)
    return valid


def is_cleanable_folder(path: str) -> bool:
    return any(path == root.rstrip("/") or path.startswith(root) for root in CLEANABLE_ROOTS)


def _empty_folder(path: str) -> None:
    for entry in os.scandir(path):
        try:
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.path, ignore_errors=True)
            else:
                os.unlink(entry.path)
        except OSError:
            pass


class Helper:
    def __init__(self, dry_run: bool) -> None:
        self.dry_run = dry_run

    def run(self, args: list[str]) -> int:
        if not args:
            raise HelperError("Operação não informada.")
        command = COMMANDS.get(args[0])
        if command is None:
            raise HelperError("Operação desconhecida.")
        return command(self, args[1:])

    def _stream(self, argv: list[str], on_line: Callable[[str], None]) -> int:
        if self.dry_run:
            status("Modo de simulação: nada será alterado.")
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, text=True, bufsize=1, errors="replace", env=_env())
        except OSError as exc:
            raise HelperError(f"Não foi possível iniciar a operação ({exc.strerror}).") from exc
        for line in proc.stdout:
            on_line(line.rstrip("\n"))
        return proc.wait()

    def _simulated(self, argv: list[str]) -> list[str]:
        return [argv[0], "-s", *argv[1:]] if self.dry_run else argv

    def _skip_when_dry(self, message: str = "") -> bool:
        if not self.dry_run:
            return False
        if message:
            status(message)
        progress(1.0)
        return True

    def remove_apt(self, args: list[str]) -> int:
        requested = validated_apt_names(args)
        status("Verificando o que será removido…")
        progress(-1)
        _code, simulation = run(["apt-get", "-s", "remove", "--purge", "--auto-remove", *requested], timeout=120)
        removals = packages.only_this_removal(packages.apt_removals(simulation), requested,
                                              packages.leftovers_before())
        for name in removals:
            if not APT_NAME.match(name):
                raise HelperError("O apt respondeu um nome de pacote inválido.")
            if packages.is_protected_apt(name):
                raise HelperError(f"A remoção foi cancelada: ela levaria “{name}”, que o sistema precisa.")
        if not removals:
            raise HelperError("Nada a remover.")
        extras = [name for name in removals if name not in requested]
        status(f"Removendo {len(removals)} item(ns)…")
        argv = ["apt-get", "-y", "--purge", *_APT_STATUS_OPTIONS, "-o", "Dpkg::Options::=--force-confdef",
                "remove", *requested, *extras]
        code = self._stream(self._simulated(argv), AptReporter(len(removals)))
        if code != 0:
            raise HelperError("A remoção não foi concluída.", code)
        progress(1.0)
        status("Concluído.")
        return 0

    def autoremove(self, _args: list[str]) -> int:
        status("Procurando dependências sem uso…")
        progress(-1)
        argv = ["apt-get", "-y", "--purge", *_APT_STATUS_OPTIONS, "autoremove"]
        code = self._stream(self._simulated(argv), AptReporter())
        if code != 0:
            raise HelperError("Não foi possível concluir a limpeza.", code)
        progress(1.0)
        return 0

    def clean_apt_cache(self, _args: list[str]) -> int:
        status("Apagando pacotes baixados…")
        progress(-1)
        if self._skip_when_dry("Simulação: o cache seria apagado."):
            return 0
        code = self._stream(["apt-get", "clean"], AptReporter())
        progress(1.0)
        return code

    def remove_snap(self, args: list[str]) -> int:
        if len(args) != 1 or not SNAP_NAME.match(args[0]):
            raise HelperError("Nome de snap inválido.")
        name = args[0]
        if packages.is_protected_snap(name):
            raise HelperError(f"“{name}” é um componente de base do sistema e foi mantido.")
        status(f"Removendo {name}…")
        progress(-1)
        if self._skip_when_dry("Simulação: o snap seria removido."):
            return 0

        def on_line(line: str) -> None:
            if line.startswith("error:"):
                emit(ERROR, line[len("error:"):].strip())
            elif line.strip():
                status(f"{name}: preparando remoção…")

        code = self._stream(["snap", "remove", "--purge", name], on_line)
        if code != 0:
            raise HelperError("O snap não pôde ser removido.", code)
        progress(1.0)
        return 0

    def clean_old_snaps(self, _args: list[str]) -> int:
        status("Procurando versões antigas…")
        progress(-1)
        old = []
        for line in _stdout_of(["snap", "list", "--all"]).splitlines()[1:]:
            parts = line.split()
            if (len(parts) >= 6 and "disabled" in parts[-1] and SNAP_NAME.match(parts[0])
                    and parts[2].isdigit()):
                old.append((parts[0], parts[2]))
        if not old:
            status("Nenhuma versão antiga encontrada.")
        for index, (name, revision) in enumerate(old, 1):
            status(f"Apagando versão antiga de {name} ({index} de {len(old)})…")
            progress(index / len(old))
            if not self.dry_run:
                subprocess.run(["snap", "remove", name, "--revision", revision], capture_output=True, env=_env())
        progress(1.0)
        return 0

    def remove_flatpak(self, args: list[str]) -> int:
        if len(args) != 1 or not FLATPAK_ID.match(args[0]):
            raise HelperError("Identificador de Flatpak inválido.")
        status(f"Removendo {args[0]}…")
        progress(-1)
        if self._skip_when_dry("Simulação: o Flatpak seria removido."):
            return 0
        code = self._stream(["flatpak", "uninstall", "-y", "--delete-data", args[0]], _ignore)
        if code != 0:
            raise HelperError("O aplicativo Flatpak não pôde ser removido.", code)
        progress(1.0)
        return 0

    def clean_flatpak(self, _args: list[str]) -> int:
        status("Removendo bibliotecas Flatpak sem uso…")
        progress(-1)
        if self._skip_when_dry():
            return 0
        code = self._stream(["flatpak", "uninstall", "-y", "--unused"], _ignore)
        progress(1.0)
        return code

    def clean_journal(self, _args: list[str]) -> int:
        status("Compactando registros do sistema…")
        progress(-1)
        if self._skip_when_dry():
            return 0
        code = self._stream(["journalctl", f"--vacuum-size={JOURNAL_LIMIT}"], _ignore)
        progress(1.0)
        return code

    def trim_ssd(self, _args: list[str]) -> int:
        status("Otimizando o SSD…")
        progress(-1)
        if self._skip_when_dry():
            return 0

        def on_line(line: str) -> None:
            trimmed = _TRIMMED_LINE.search(line)
            if trimmed:
                status(f"Otimizado: {trimmed.group(1)}")

        code = self._stream(["fstrim", "-a", "-v"], on_line)
        progress(1.0)
        return code

    def clean_folders(self, args: list[str]) -> int:
        folders = []
        for raw in args:
            path = os.path.realpath(raw)
            if not is_cleanable_folder(path):
                raise HelperError("Caminho fora das pastas de cache permitidas.")
            if not os.path.islink(path) and os.path.isdir(path):
                folders.append(path)
        for index, path in enumerate(folders, 1):
            status(f"Limpando {os.path.basename(path)}…")
            progress(index / len(folders))
            if not self.dry_run:
                _empty_folder(path)
        progress(1.0)
        return 0

    def memory_modules(self, _args: list[str]) -> int:
        if not shutil.which("dmidecode"):
            raise HelperError("O sistema não tem a ferramenta que lê os slots de memória.")
        status("Lendo os pentes de memória…")
        progress(-1)
        proc = subprocess.run(["dmidecode", "-t", "17"], capture_output=True, text=True, env=_env(),
                              errors="replace")
        if proc.returncode != 0:
            raise HelperError("Não foi possível ler os slots de memória.")
        emit(RESULT, json.dumps(hardware.parse_dmidecode_memory(proc.stdout)))
        progress(1.0)
        return 0

    def scan(self, args: list[str]) -> int:
        if not args:
            raise HelperError("Pasta não informada.")
        root = os.path.realpath(args[0])
        if not os.path.isdir(root):
            raise HelperError("Pasta inexistente.")
        status("Analisando o disco…")
        last_report = [0.0]

        def on_progress(files: int, _size: int, path: str) -> None:
            now = time.monotonic()
            if now - last_report[0] < SCAN_STATUS_INTERVAL:
                return
            last_report[0] = now
            status(f"{files} arquivos · {path[:72]}")
            progress(-1)

        emit(RESULT, scanner.scan(root, progress=on_progress).to_json())
        progress(1.0)
        return 0


COMMANDS: dict[str, Callable[[Helper, list[str]], int]] = {
    "remove-apt": Helper.remove_apt,
    "remove-snap": Helper.remove_snap,
    "remove-flatpak": Helper.remove_flatpak,
    "autoremove": Helper.autoremove,
    "clean-apt-cache": Helper.clean_apt_cache,
    "clean-old-snaps": Helper.clean_old_snaps,
    "clean-flatpak": Helper.clean_flatpak,
    "clean-journal": Helper.clean_journal,
    "clean-folders": Helper.clean_folders,
    "trim-ssd": Helper.trim_ssd,
    "scan": Helper.scan,
    "memory-modules": Helper.memory_modules,
}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    os.environ["PATH"] = SAFE_PATH
    helper = Helper(dry_run=DRY_RUN_FLAG in argv or os.geteuid() != 0)
    try:
        code = helper.run([arg for arg in argv if arg != DRY_RUN_FLAG])
    except HelperError as exc:
        emit(ERROR, exc.message)
        code = exc.code
    except Exception as exc:
        emit(ERROR, f"Erro inesperado: {exc}")
        code = 1
    emit(FINISH, str(code))
    return code


if __name__ == "__main__":
    sys.exit(main())
