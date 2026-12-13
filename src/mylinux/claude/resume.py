from __future__ import annotations

import os
import re
import secrets
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

LOG_NAME = ".resumed.log"
EXTENSION_FOLDERS = (".cursor/extensions", ".vscode/extensions")
EXTENSION_BINARY = "anthropic.claude-code-*-linux-*/resources/native-binary/claude"
DEFAULT_PATH = "/usr/local/bin:/usr/bin:/bin:/snap/bin"


class ResumeError(Exception):
    pass


def _version_key(path: Path) -> tuple[int, ...]:
    match = re.search(r"claude-code-([\d.]+)", str(path))
    return tuple(int(part) for part in match.group(1).split(".") if part) if match else ()


def _executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def claude_binary(home: Path | None = None) -> Path | None:
    home = home or Path.home()
    bundled = [path for folder in EXTENSION_FOLDERS for path in home.glob(f"{folder}/{EXTENSION_BINARY}")
               if _executable(path)]
    if bundled:
        return max(bundled, key=_version_key)
    return next((path for path in (home / ".local/bin/claude", home / ".claude/local/claude") if _executable(path)), None)


def claude_path(home: Path | None = None) -> str:
    home = home or Path.home()
    nodes = sorted(
        home.glob(".nvm/versions/node/v*/bin"),
        key=lambda p: tuple(int(n) for n in re.findall(r"\d+", p.parent.name)),
    )
    extra = [str(home / ".local/bin")] + ([str(nodes[-1])] if nodes else [])
    return ":".join(extra + [os.environ.get("PATH") or DEFAULT_PATH])


def command(binary: Path, session: str, cwd: str, prompt: str, log: Path, unit: str, path_env: str,
            config: str = "") -> list[str]:
    systemd_run = shutil.which("systemd-run") or "/usr/bin/systemd-run"
    account = [f"--setenv=CLAUDE_CONFIG_DIR={config}"] if config else []
    return [
        systemd_run, "--user", "--collect", "--quiet",
        f"--unit={unit}",
        "--description=MyLinux: continua uma rodada do Claude",
        f"--working-directory={cwd}",
        "--expand-environment=no",
        f"--setenv=PATH={path_env}",
        *account,
        "-p", "UnsetEnvironment=CLAUDECODE",
        "-p", f"StandardOutput=append:{log}",
        "-p", f"StandardError=append:{log}",
        "--",
        str(binary), "-p", "--resume", session,
        "--permission-mode", "auto", "--permission-prompts", "none",
        prompt,
    ]


def resume(session: str, cwd: str, prompt: str, log_dir: Path, runner=subprocess.run, home: Path | None = None,
           config: str = "") -> str:
    binary = claude_binary(home)
    if binary is None:
        raise ResumeError("não achei o Claude Code no PC (~/.local/bin/claude ou a extensão do VS Code ou do Cursor)")
    if not os.path.isdir(cwd):
        raise ResumeError(f"a pasta da rodada não existe mais: {cwd}")
    if prompt.startswith("-"):
        prompt = " " + prompt
    unit = f"mylinux-claude-{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    argv = command(binary, session, cwd, prompt, log_dir / LOG_NAME, unit, claude_path(home), config)
    try:
        result = runner(argv, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ResumeError(f"o systemd-run não respondeu: {exc}") from exc
    if result.returncode != 0:
        raise ResumeError((result.stderr or result.stdout or "systemd-run falhou").strip().splitlines()[-1])
    return unit
