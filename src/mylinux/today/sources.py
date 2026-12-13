from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from mylinux.today.store import is_secret

GIT_TIMEOUT_S = 10


@dataclass(frozen=True)
class Unpushed:
    project: str
    commits: int


def _git(repo: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=GIT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def _unpushed_commits(repo: Path) -> int:
    if not _git(repo, "remote"):
        return 0
    count = _git(repo, "rev-list", "--count", "HEAD", "--not", "--remotes")
    return int(count) if count and count.isdigit() else 0


def unpushed(folders: list[Path]) -> list[Unpushed]:
    found = []
    seen: set[str] = set()
    for folder in folders:
        top = _git(folder.expanduser(), "rev-parse", "--show-toplevel") if folder.expanduser().is_dir() else None
        if not top or top in seen:
            continue
        seen.add(top)
        repo = Path(top)
        if is_secret(repo.name):
            continue
        commits = _unpushed_commits(repo)
        if commits:
            found.append(Unpushed(repo.name, commits))
    return found
