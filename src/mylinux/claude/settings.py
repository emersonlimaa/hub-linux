from __future__ import annotations

import json
import os
import shlex
import shutil
import time
from pathlib import Path

from mylinux.claude import locations
from mylinux.claude.hook import DELIVERY_EVENTS, WATCH_EVENTS, WATCH_FLAG

ALERT_EVENTS = ("Notification", "PermissionRequest", "PermissionDenied", "UserPromptSubmit", "PostToolUseFailure",
                "SessionEnd", "StopFailure")
HOOK_EVENTS = DELIVERY_EVENTS + ALERT_EVENTS
ALL_EVENTS = HOOK_EVENTS + tuple(e for e in WATCH_EVENTS if e not in HOOK_EVENTS)
SCRIPT_NAME = "claude-hook.py"
TIMEOUT_S = 5
WATCH_TIMEOUT_S = 7 * 24 * 3600
WAKE_MESSAGE = "MyLinux:"
WAKE_SUMMARY = "Mensagem pelo MyLinux"
SYSTEM_PYTHON = "/usr/bin/python3"


class SettingsError(Exception):
    pass


def default_settings() -> Path:
    return locations.default_config_dir() / "settings.json"


def settings_for(config: str = "") -> Path:
    return locations.config_dir_for(config) / "settings.json"


def settings_files(dirs: list[Path] | None = None) -> list[Path]:
    return [config / "settings.json" for config in (dirs if dirs is not None else locations.config_dirs())]


def default_script() -> Path:
    from mylinux.paths import DATA_DIR

    return DATA_DIR / SCRIPT_NAME


def source_script() -> Path:
    return Path(__file__).with_name("hook.py")


def python() -> str:
    return SYSTEM_PYTHON if os.access(SYSTEM_PYTHON, os.X_OK) else (shutil.which("python3") or "python3")


def _quoted(*parts: str) -> str:
    return " ".join(shlex.quote(part) for part in parts)


def hook_command(script: Path, inbox: Path) -> str:
    return _quoted(python(), "-I", "-S", str(script), str(inbox))


def watch_command(script: Path, inbox: Path) -> str:
    return _quoted(python(), "-I", "-S", str(script), WATCH_FLAG, str(inbox))


def entry(command: str) -> dict:
    return {"hooks": [{"type": "command", "command": command, "timeout": TIMEOUT_S}]}


def watch_entry(command: str) -> dict:
    return {"hooks": [{"type": "command", "command": command, "timeout": WATCH_TIMEOUT_S, "asyncRewake": True,
                       "rewakeMessage": WAKE_MESSAGE, "rewakeSummary": WAKE_SUMMARY}]}


def _commands(item) -> list[dict]:
    hooks = item.get("hooks") if isinstance(item, dict) else None
    return [h for h in hooks or [] if isinstance(h, dict)]


def is_ours(item) -> bool:
    return any(SCRIPT_NAME in str(h.get("command", "")) for h in _commands(item))


def is_watcher(item) -> bool:
    return is_ours(item) and any(h.get("asyncRewake") is True and WATCH_FLAG in str(h.get("command", ""))
                                 for h in _commands(item))


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SettingsError(f"não consegui ler {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SettingsError(f"{path} não é um objeto JSON")
    hooks = data.get("hooks")
    if hooks is not None and not isinstance(hooks, dict):
        raise SettingsError(f"\"hooks\" em {path} não é um objeto")
    return data


def _copy(data: dict) -> dict:
    return json.loads(json.dumps(data))


def merged(data: dict, command: str, watch: str) -> dict:
    out = _copy(data)
    hooks = out.setdefault("hooks", {})
    for event in ALL_EVENTS:
        entries = hooks.get(event)
        entries = [e for e in entries if not is_ours(e)] if isinstance(entries, list) else []
        if event in HOOK_EVENTS:
            entries.append(entry(command))
        if event in WATCH_EVENTS:
            entries.append(watch_entry(watch))
        hooks[event] = entries
    return out


def without(data: dict) -> dict:
    out = _copy(data)
    hooks = out.get("hooks")
    if not isinstance(hooks, dict):
        return out
    for event in ALL_EVENTS:
        entries = hooks.get(event)
        if not isinstance(entries, list):
            continue
        kept = [e for e in entries if not is_ours(e)]
        if kept:
            hooks[event] = kept
        else:
            del hooks[event]
    if not hooks:
        del out["hooks"]
    return out


def _has(hooks: dict, event: str, check) -> bool:
    entries = hooks.get(event)
    return isinstance(entries, list) and any(check(e) for e in entries)


def installed(settings: Path | None = None) -> bool:
    try:
        hooks = _load(settings or default_settings()).get("hooks") or {}
    except SettingsError:
        return False
    delivers = all(_has(hooks, event, lambda e: is_ours(e) and not is_watcher(e)) for event in HOOK_EVENTS)
    return delivers and all(_has(hooks, event, is_watcher) for event in WATCH_EVENTS)


def installed_anywhere(dirs: list[Path] | None = None) -> bool:
    return any(installed(path) for path in settings_files(dirs))


def _write(path: Path, data: dict) -> Path | None:
    backup = None
    mode = 0o600
    if path.exists():
        mode = path.stat().st_mode & 0o777
        backup = path.with_name(f"{path.name}.before-mylinux-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
        os.chmod(backup, 0o600)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.mylinux-tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.chmod(temp, mode)
    os.replace(temp, path)
    return backup


def copy_script(script: Path | None = None) -> Path:
    script = script or default_script()
    content = source_script().read_bytes()
    try:
        if script.read_bytes() == content:
            return script
    except OSError:
        pass
    script.parent.mkdir(parents=True, exist_ok=True)
    temp = script.with_name(f".{script.name}.tmp")
    temp.write_bytes(content)
    os.chmod(temp, 0o700)
    os.replace(temp, script)
    return script


def install(settings: Path | None = None, script: Path | None = None, inbox: Path | None = None) -> tuple[str, Path | None]:
    from mylinux.claude.inbox import default_root

    settings = settings or default_settings()
    script = copy_script(script)
    inbox = inbox or default_root()
    data = _load(settings)
    new = merged(data, hook_command(script, inbox), watch_command(script, inbox))
    if new == data:
        return "o gancho do MyLinux já estava ligado", None
    backup = _write(settings, new)
    return ("gancho do MyLinux ligado (as mensagens, os avisos e acordar a sessão parada); vale para as sessões novas "
            "do Claude Code (uma janela já aberta passa a acordar depois da próxima resposta dela)"), backup


def remove(settings: Path | None = None) -> tuple[str, Path | None]:
    settings = settings or default_settings()
    data = _load(settings)
    new = without(data)
    if new == data:
        return "o gancho do MyLinux não estava ligado", None
    backup = _write(settings, new)
    return "gancho do MyLinux desligado", backup


def install_all(dirs: list[Path] | None = None, script: Path | None = None,
                inbox: Path | None = None) -> list[tuple[Path, str, Path | None]]:
    return [(path, *install(path, script, inbox)) for path in settings_files(dirs)]


def remove_all(dirs: list[Path] | None = None) -> list[tuple[Path, str, Path | None]]:
    return [(path, *remove(path)) for path in settings_files(dirs) if path.exists()]
