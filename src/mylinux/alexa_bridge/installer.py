from __future__ import annotations

import filecmp
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from mylinux.paths import DATA_DIR

PACKAGE = Path(__file__).with_name("bridge")
FILES = ("bridge.mjs", "test-controller.mjs", "package.json", "package-lock.json")
CHECKED_FILES = ("bridge.mjs", "package-lock.json")
LOCK_FILE = "package-lock.json"
BRIDGE_DIR = DATA_DIR / "matter-bridge"
SCRIPT = "bridge.mjs"
NODE_MIN = 20
NPM_TIMEOUT_S = 600


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3]) or (0,)


def _path_node(which) -> tuple[tuple[int, ...], Path] | None:
    found = which("node")
    if not found:
        return None
    resolved = Path(found).resolve()
    try:
        out = subprocess.run([str(resolved), "--version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return _version(out), resolved


def node_binary(home: Path | None = None, which=shutil.which) -> Path | None:
    candidates: list[tuple[tuple[int, ...], Path]] = []
    on_path = _path_node(which)
    if on_path is not None:
        candidates.append(on_path)
    nvm = (home or Path.home()) / ".nvm" / "versions" / "node"
    candidates += [(_version(binary.parent.parent.name), binary) for binary in nvm.glob("v*/bin/node")]
    usable = [c for c in candidates if c[0][0] >= NODE_MIN]
    if not usable:
        return None
    if on_path is not None and on_path in usable:
        return on_path[1]
    return max(usable)[1]


def dependencies_ready(target: Path) -> bool:
    lock = target / LOCK_FILE
    installed = target / "node_modules" / ".package-lock.json"
    main = target / "node_modules" / "@matter" / "main" / "package.json"
    if not (lock.exists() and main.exists() and installed.exists()):
        return False
    try:
        wanted = json.loads(lock.read_text(encoding="utf-8"))["packages"]["node_modules/@matter/main"]["version"]
        have = json.loads(main.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return False
    return wanted == have


def copy_files(source: Path | None = None, target: Path | None = None) -> bool:
    source, target = source or PACKAGE, target or BRIDGE_DIR
    target.mkdir(parents=True, exist_ok=True)
    lock_changed = False
    for name in FILES:
        origin, copy = source / name, target / name
        if not origin.exists() or (copy.exists() and filecmp.cmp(origin, copy, shallow=False)):
            continue
        lock_changed = lock_changed or name == LOCK_FILE
        shutil.copyfile(origin, copy)
    return lock_changed


def is_ready(target: Path | None = None, source: Path | None = None) -> bool:
    source, target = source or PACKAGE, target or BRIDGE_DIR
    if node_binary() is None or not dependencies_ready(target):
        return False
    return all(
        (target / n).exists() and filecmp.cmp(source / n, target / n, shallow=False)
        for n in CHECKED_FILES
        if (source / n).exists()
    )


def _last_line(text: str) -> str:
    return (text.strip().splitlines() or ["?"])[-1]


def prepare(say=print, source: Path | None = None, target: Path | None = None, run=subprocess.run) -> bool:
    source, target = source or PACKAGE, target or BRIDGE_DIR
    node = node_binary()
    if node is None:
        say(f"falta o Node {NODE_MIN} ou mais novo (o nvm do usuário serve)")
        return False
    lock_changed = copy_files(source, target)
    if dependencies_ready(target) and not lock_changed:
        return True
    npm = node.parent / "npm"
    if not npm.exists():
        say(f"o Node em {node.parent} veio sem o npm")
        return False
    say("instalando o matter.js (uns 150 MB na primeira vez)…")
    env = dict(os.environ, PATH=f"{node.parent}:{os.environ.get('PATH', '')}")
    try:
        run([str(npm), "ci", "--omit=dev", "--no-audit", "--no-fund", "--prefer-offline"], cwd=target, env=env,
            check=True, capture_output=True, text=True, timeout=NPM_TIMEOUT_S)
    except subprocess.CalledProcessError as exc:
        say(f"o npm não deu: {_last_line(exc.stderr or exc.stdout or '')}")
        return False
    except (OSError, subprocess.SubprocessError) as exc:
        say(f"o npm não deu: {exc}")
        return False
    return dependencies_ready(target)


def ready_after_copy() -> bool:
    try:
        copy_files()
    except OSError:
        return False
    return is_ready()
