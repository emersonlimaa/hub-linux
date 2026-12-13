from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

from gi.repository import Gio, GLib

UUID = "mylinux@emersonlimaa.github.io"
SCHEMA = "org.gnome.shell.extensions.mylinux"
SOURCE = Path(__file__).resolve().parent / "extension"
EXTENSIONS_DIR = Path(GLib.get_user_data_dir()) / "gnome-shell" / "extensions"
TARGET = EXTENSIONS_DIR / UUID

ACTIVE = "active"
NEEDS_RELOGIN = "needs-relogin"
RELOADING = "reloading"
FAILED = "failed"
DISABLED = "disabled"
MISSING = "missing"
STATE_TEXT = {
    ACTIVE: "Ativa",
    NEEDS_RELOGIN: "Saia e entre na sessão uma vez para ela valer",
    RELOADING: "Trocando para a versão nova",
    FAILED: "A versão nova não ligou; segue a anterior",
    DISABLED: "Desligada",
    MISSING: "Não instalada",
}

CODE_DIR = "code"
CURRENT = "current.json"
ENTRY_POINT = "main.js"
LOADER_FILES = ("extension.js", "metadata.json")
SCHEMAS_DIR = "schemas"

LOADER_KEY = "mylinux-loader"
RUNNING_CODE_KEY = "mylinux-code"
ERROR_KEY = "mylinux-error"
ERROR_FOLDER_KEY = "mylinux-error-folder"

_SKIPPED = shutil.ignore_patterns("__pycache__", "*.compiled")


def _call_shell_extensions(method: str, uuid: str):
    try:
        proxy = Gio.DBusProxy.new_for_bus_sync(
            Gio.BusType.SESSION,
            Gio.DBusProxyFlags.DO_NOT_AUTO_START,
            None,
            "org.gnome.Shell",
            "/org/gnome/Shell",
            "org.gnome.Shell.Extensions",
            None,
        )
        (result,) = proxy.call_sync(method, GLib.Variant("(s)", (uuid,)), Gio.DBusCallFlags.NONE, -1, None).unpack()
    except GLib.Error:
        return None
    return result


def extension_info(uuid: str) -> dict:
    return dict(_call_shell_extensions("GetExtensionInfo", uuid) or {})


def enable_extension(uuid: str) -> bool:
    return bool(_call_shell_extensions("EnableExtension", uuid))


def _metadata(folder: Path) -> dict:
    return json.loads((folder / "metadata.json").read_text(encoding="utf-8"))


def packaged_version() -> int:
    return int(_metadata(SOURCE)["version"])


def packaged_loader() -> int:
    return int(_metadata(SOURCE).get(LOADER_KEY, 0))


def installed_version() -> int | None:
    try:
        return int(_metadata(TARGET)["version"])
    except (OSError, ValueError, KeyError):
        return None


def _code_files(source: Path) -> Iterator[Path]:
    for path in sorted(p for p in source.rglob("*") if p.is_file()):
        if "__pycache__" not in path.relative_to(source).parts and path.suffix != ".compiled":
            yield path


def code_folder(source: Path | None = None) -> str:
    source = source or SOURCE
    digest = hashlib.sha256()
    for path in _code_files(source):
        digest.update(path.relative_to(source).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return f"{int(_metadata(source)['version'])}-{digest.hexdigest()[:10]}"


def _write_atomic(path: Path, data: bytes) -> None:
    temp = path.with_name(f"{path.name}.tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


def _empty_staging(dest: Path) -> Path:
    staging = dest.with_name(f".{dest.name}.new")
    shutil.rmtree(staging, ignore_errors=True)
    return staging


def _swap_in(staging: Path, dest: Path) -> None:
    shutil.rmtree(dest, ignore_errors=True)
    staging.rename(dest)


def _copy_code(dest: Path) -> None:
    staging = _empty_staging(dest)
    shutil.copytree(SOURCE, staging, ignore=_SKIPPED)
    if (staging / SCHEMAS_DIR).is_dir():
        subprocess.run(["glib-compile-schemas", str(staging / SCHEMAS_DIR)], check=True, capture_output=True)
    _swap_in(staging, dest)


def _copy_schemas(source: Path, dest: Path) -> None:
    staging = _empty_staging(dest)
    shutil.copytree(source, staging)
    _swap_in(staging, dest)


def _read_current(target: Path) -> dict:
    try:
        current = json.loads((target / CODE_DIR / CURRENT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return current if isinstance(current, dict) else {}


def _write_current(target: Path, current: dict) -> None:
    _write_atomic(target / CODE_DIR / CURRENT, json.dumps(current).encode())


def _current_folder(target: Path) -> str | None:
    folder = _read_current(target).get("folder")
    return str(folder) if folder else None


def _prune_code(code: Path, kept: set[str | None]) -> None:
    for entry in code.iterdir():
        if entry.is_dir() and entry.name not in kept:
            shutil.rmtree(entry, ignore_errors=True)


def install_files(target: Path = TARGET, keep: set[str] = frozenset()) -> str:
    folder = code_folder()
    code = target / CODE_DIR
    code.mkdir(parents=True, exist_ok=True)
    previous = _current_folder(target)
    if not (code / folder / ENTRY_POINT).is_file():
        _copy_code(code / folder)
    for name in LOADER_FILES:
        _write_atomic(target / name, (SOURCE / name).read_bytes())
    _copy_schemas(code / folder / SCHEMAS_DIR, target / SCHEMAS_DIR)
    _write_current(target, {"folder": folder, "version": packaged_version()})
    _prune_code(code, {folder, previous, *keep})
    return folder


def _enable_in_shell_settings() -> None:
    shell = Gio.Settings.new("org.gnome.shell")
    enabled = list(shell.get_strv("enabled-extensions"))
    if UUID not in enabled:
        shell.set_strv("enabled-extensions", [*enabled, UUID])
    disabled = list(shell.get_strv("disabled-extensions"))
    if UUID in disabled:
        shell.set_strv("disabled-extensions", [u for u in disabled if u != UUID])
    Gio.Settings.sync()


def install() -> str:
    EXTENSIONS_DIR.mkdir(parents=True, exist_ok=True)
    running = str(extension_info(UUID).get(RUNNING_CODE_KEY) or "")
    folder = install_files(TARGET, keep={running} if running else set())
    _enable_in_shell_settings()
    return folder


def wait_for_code(timeout: float = 6.0) -> str:
    deadline = time.monotonic() + timeout
    while True:
        current = state()
        if current != RELOADING or time.monotonic() >= deadline:
            return current
        time.sleep(0.2)


def reload() -> None:
    current = _read_current(TARGET)
    if not current:
        install()
        return
    _write_current(TARGET, {**current, "request": time.time()})


def error_text() -> str:
    return str(extension_info(UUID).get(ERROR_KEY) or "")


def installed_code() -> str | None:
    return _current_folder(TARGET)


def _failed(info: dict, code: str | None) -> bool:
    return bool(info.get(ERROR_KEY)) and (code is None or info.get(ERROR_FOLDER_KEY) == code)


def state_from(info: dict, installed: int | None, packaged: int, loader: int, code: str | None = None) -> str:
    if installed is None:
        return MISSING
    if not info:
        return NEEDS_RELOGIN
    if int(info.get("state", 0)) != 1:
        return DISABLED
    if int(info.get(LOADER_KEY, 0) or 0) != loader:
        return NEEDS_RELOGIN
    running = info.get(RUNNING_CODE_KEY)
    if running is None or int(info.get("version", 0)) != packaged or (code is not None and running != code):
        return FAILED if _failed(info, code) else RELOADING
    return ACTIVE


def state() -> str:
    return state_from(extension_info(UUID), installed_version(), packaged_version(), packaged_loader(),
                      installed_code())


def state_text(current: str) -> str:
    return STATE_TEXT.get(current, current)


def settings() -> Gio.Settings:
    if installed_version() != packaged_version():
        install()
    default = Gio.SettingsSchemaSource.get_default()
    source = Gio.SettingsSchemaSource.new_from_directory(str(TARGET / SCHEMAS_DIR), default, False)
    return Gio.Settings.new_full(source.lookup(SCHEMA, False), None, None)


def read_json(key: str, fallback):
    try:
        value = json.loads(settings().get_string(key))
    except (json.JSONDecodeError, GLib.Error):
        return fallback
    return value if isinstance(value, type(fallback)) else fallback


def write_json(key: str, value) -> None:
    settings().set_string(key, json.dumps(value, ensure_ascii=False))
    Gio.Settings.sync()


def logout() -> None:
    subprocess.Popen(["gnome-session-quit", "--logout"])
