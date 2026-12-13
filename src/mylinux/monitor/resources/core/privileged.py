from __future__ import annotations

import os
import shutil
import stat
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

HELPER_FOLDER = Path("/usr/local/libexec/mylinux")
HELPER = HELPER_FOLDER / "monitor-helper"
HELPER_LIBRARY = "lib"
INSTALL_COMMAND = "sudo tools/install-helper.sh"
UNSAFE_MODE = stat.S_IWGRP | stat.S_IWOTH

STATUS = "S"
PROGRESS = "P"
ERROR = "E"
RESULT = "R"
FINISH = "F"

AUTHORIZATION_REFUSED = (126, 127)


def helper_command(args: list[str]) -> list[str]:
    command = [str(HELPER), *args]
    return command if os.geteuid() == 0 else ["pkexec", *command]


def _owned_and_locked(path: Path, owner: int) -> bool:
    try:
        info = path.lstat()
    except OSError:
        return False
    return not stat.S_ISLNK(info.st_mode) and info.st_uid == owner and not info.st_mode & UNSAFE_MODE


def helper_installed(folder: Path = HELPER_FOLDER, owner: int = 0) -> bool:
    helper = folder / HELPER.name
    library = folder / HELPER_LIBRARY
    if not helper.is_file() or not os.access(helper, os.X_OK) or not library.is_dir():
        return False
    return all(_owned_and_locked(path, owner) for path in (folder, helper, library, *library.rglob("*")))


def available() -> tuple[bool, str]:
    if os.geteuid() != 0 and shutil.which("pkexec") is None:
        return False, "O sistema não tem o pkexec para pedir sua senha."
    return True, ""


@dataclass
class OperationResult:
    code: int = 0
    error: str = ""
    cancelled: bool = False

    @property
    def ok(self) -> bool:
        return self.code == 0 and not self.error and not self.cancelled


class Operation:
    def __init__(
        self,
        args: list[str],
        *,
        on_status: Callable[[str], object] | None = None,
        on_progress: Callable[[float], object] | None = None,
        on_result: Callable[[str], object] | None = None,
        on_done: Callable[[OperationResult], object] | None = None,
    ) -> None:
        self.args = args
        self.on_status = on_status
        self.on_progress = on_progress
        self.on_result = on_result
        self.on_done = on_done

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        result = self._execute()
        if self.on_done:
            self.on_done(result)

    def _execute(self) -> OperationResult:
        env = dict(os.environ)
        env.update(LC_ALL="C", LANG="C")
        try:
            proc = subprocess.Popen(
                helper_command(self.args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL, text=True, bufsize=1, errors="replace", env=env,
            )
        except OSError:
            return OperationResult(code=1, error="Não foi possível iniciar a operação.")
        result = OperationResult()
        for line in proc.stdout:
            self._handle(line.rstrip("\n"), result)
        code = proc.wait()
        if code in AUTHORIZATION_REFUSED and not result.error:
            result.cancelled = True
            result.code = code
        elif code != 0 and result.code == 0:
            result.code = code
            result.error = result.error or "A operação não foi concluída."
        return result

    def _handle(self, line: str, result: OperationResult) -> None:
        kind, _, text = line.partition("|")
        if kind == STATUS and self.on_status:
            self.on_status(text)
        elif kind == PROGRESS and self.on_progress:
            try:
                self.on_progress(float(text))
            except ValueError:
                pass
        elif kind == ERROR:
            result.error = text
        elif kind == RESULT and self.on_result:
            self.on_result(text)
        elif kind == FINISH:
            result.code = int(text) if text.lstrip("-").isdigit() else 1
