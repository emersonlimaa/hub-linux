from __future__ import annotations

import os
import shutil
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import packages
from .scanner import BUILD_DIRS, CACHE_DIRS, scan

HOME = os.path.expanduser("~")

PROTECTED_CACHE_DIRS = frozenset({"claude-tmp"})

USER = "user"
ROOT = "root"

JOURNAL_KEPT = 200 << 20
_CACHE_HOMES = (".cache", ".local/share/Trash", ".npm", ".gradle", ".m2")
_MEASURE_WORKERS = 8


def holds_work(path: str) -> bool:
    if os.path.basename(os.path.normpath(path)) in PROTECTED_CACHE_DIRS:
        return True
    if os.path.lexists(os.path.join(path, ".git")):
        return True
    try:
        with os.scandir(path) as it:
            return any(entry.is_dir(follow_symlinks=False) and os.path.lexists(os.path.join(entry.path, ".git"))
                       for entry in it)
    except OSError:
        return False


@dataclass
class CleanupItem:
    key: str
    title: str
    subtitle: str
    size: int
    icon: str = "user-trash-symbolic"
    scope: str = USER
    paths: list[str] = field(default_factory=list)
    helper_args: list[str] = field(default_factory=list)
    recommended: bool = True
    note: str = ""

    @property
    def needs_root(self) -> bool:
        return self.scope == ROOT


def _allocated(entry: os.DirEntry) -> int:
    st = entry.stat(follow_symlinks=False)
    return st.st_blocks * 512 or st.st_size


def _subtree_size(path: str) -> int:
    total = 0
    stack = [path]
    while stack:
        try:
            with os.scandir(stack.pop()) as it:
                for entry in it:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        else:
                            total += _allocated(entry)
                    except OSError:
                        pass
        except OSError:
            pass
    return total


def dir_size(path: str) -> int:
    if not os.path.isdir(path):
        return 0
    children: list[str] = []
    total = 0
    try:
        with os.scandir(path) as it:
            for entry in it:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        children.append(entry.path)
                    else:
                        total += _allocated(entry)
                except OSError:
                    pass
    except OSError:
        return 0
    if len(children) <= 1:
        return total + sum(_subtree_size(child) for child in children)
    with ThreadPoolExecutor(max_workers=min(_MEASURE_WORKERS, len(children))) as pool:
        return total + sum(pool.map(_subtree_size, children))


def _trash_item() -> CleanupItem | None:
    base = os.path.join(HOME, ".local/share/Trash")
    paths = [os.path.join(base, sub) for sub in ("files", "info", "expunged")
             if os.path.isdir(os.path.join(base, sub))]
    size = sum(dir_size(p) for p in paths)
    if size <= 0:
        return None
    return CleanupItem("trash", "Lixeira", "Arquivos que você já jogou fora",
                       size, "user-trash-full-symbolic", USER, paths)


def _cache_folders(root: str) -> tuple[list[str], list[str]]:
    cleanable: list[str] = []
    kept: list[str] = []
    try:
        with os.scandir(root) as it:
            for entry in it:
                if entry.name == "thumbnails" or not entry.is_dir(follow_symlinks=False):
                    continue
                (kept if holds_work(entry.path) else cleanable).append(entry.path)
    except OSError:
        pass
    return cleanable, kept


def _cache_items() -> list[CleanupItem]:
    root = os.path.join(HOME, ".cache")
    if not os.path.isdir(root):
        return []
    thumbnails = os.path.join(root, "thumbnails")
    result = scan(root)
    thumbnails_size = result.dir_sizes.get(thumbnails, 0)
    cleanable, kept = _cache_folders(root)
    kept_size = sum(result.dir_sizes.get(path, 0) for path in kept)
    items = []
    if thumbnails_size > 1 << 20:
        items.append(CleanupItem(
            "thumbnails", "Miniaturas de imagens",
            "Pré-visualizações que o sistema recria quando precisar",
            thumbnails_size, "image-x-generic-symbolic", USER, [thumbnails]))
    rest = max(result.size - thumbnails_size - kept_size, 0)
    if rest > 8 << 20:
        items.append(CleanupItem(
            "app-caches", "Caches de aplicativos",
            "Dados temporários de navegadores, editores e afins",
            rest, "folder-download-symbolic", USER, cleanable, recommended=False,
            note="Os aplicativos recriam esses arquivos na próxima abertura."))
    return items


def _apt_cache_item() -> CleanupItem | None:
    size = packages.apt_cache_size()
    if size <= 1 << 20:
        return None
    return CleanupItem(
        "apt-cache", "Instaladores já usados",
        "Pacotes baixados que o sistema guardou após instalar",
        size, "package-x-generic-symbolic", ROOT, helper_args=["clean-apt-cache"])


def _autoremove_item() -> CleanupItem | None:
    plan = packages.autoremovable()
    if not plan.removed:
        return None
    return CleanupItem(
        "autoremove", "Dependências sem uso",
        f"{len(plan.removed)} pacotes que nenhum programa usa mais",
        plan.freed, "application-x-addon-symbolic", ROOT, helper_args=["autoremove"])


def _old_snaps_item() -> CleanupItem | None:
    count, size = packages.snap_old_revisions()
    if not count:
        return None
    return CleanupItem(
        "old-snaps", "Versões antigas de aplicativos Snap",
        f"{count} versões guardadas para desfazer atualizações",
        size, "application-x-executable-symbolic", ROOT, helper_args=["clean-old-snaps"])


def _journal_item() -> CleanupItem | None:
    size = dir_size("/var/log/journal")
    if size <= JOURNAL_KEPT:
        return None
    return CleanupItem(
        "journal", "Registros antigos do sistema",
        "Histórico de eventos; mantém os 200 MB mais recentes",
        size - JOURNAL_KEPT, "text-x-generic-symbolic", ROOT,
        helper_args=["clean-journal"], recommended=False)


def _crash_reports_item() -> CleanupItem | None:
    size = dir_size("/var/crash")
    if size <= 1 << 20:
        return None
    return CleanupItem(
        "crash-reports", "Relatórios de falhas",
        "Despejos de programas que travaram", size, "dialog-warning-symbolic",
        ROOT, paths=["/var/crash"], helper_args=["clean-folders", "/var/crash"])


def _unused_flatpak_item() -> CleanupItem | None:
    if not os.path.isdir("/var/lib/flatpak"):
        return None
    return CleanupItem(
        "unused-flatpak", "Bibliotecas Flatpak sem uso",
        "Plataformas que nenhum aplicativo instalado usa",
        0, "application-x-firmware-symbolic", ROOT,
        helper_args=["clean-flatpak"], recommended=False,
        note="O tamanho só é conhecido durante a limpeza.")


FINDERS = (_trash_item, _cache_items, _apt_cache_item, _autoremove_item, _old_snaps_item,
           _journal_item, _crash_reports_item, _unused_flatpak_item)


def _found_items(finder: Callable[[], CleanupItem | list[CleanupItem] | None]) -> list[CleanupItem]:
    try:
        found = finder()
    except Exception:
        return []
    if isinstance(found, list):
        return found
    return [found] if found else []


def discover_async(on_item: Callable[[CleanupItem], object], on_done: Callable[[], object]) -> None:
    remaining = [len(FINDERS)]
    lock = threading.Lock()

    def run(finder) -> None:
        for item in _found_items(finder):
            on_item(item)
        with lock:
            remaining[0] -= 1
            finished = remaining[0] == 0
        if finished:
            on_done()

    for finder in FINDERS:
        threading.Thread(target=run, args=(finder,), daemon=True).start()


def is_safe_cache_path(path: str) -> tuple[bool, str]:
    real = os.path.realpath(path)
    home = os.path.realpath(HOME)
    if real in ("/", home) or not real.startswith(home + os.sep):
        return False, "Fora da sua pasta pessoal."
    if os.path.islink(path):
        return False, "É um atalho, não uma pasta."
    if not os.path.isdir(real):
        return False, "A pasta não existe mais."
    allowed_prefixes = tuple(os.path.join(home, sub) for sub in _CACHE_HOMES)
    name = os.path.basename(real)
    if name in CACHE_DIRS or name in BUILD_DIRS or real.startswith(allowed_prefixes):
        return True, ""
    return False, "Não parece uma pasta de cache."


def _empty_folder(path: str) -> bool:
    removed_all = True
    with os.scandir(path) as it:
        for entry in it:
            try:
                if not entry.is_dir(follow_symlinks=False):
                    os.unlink(entry.path)
                elif holds_work(entry.path):
                    removed_all = False
                else:
                    shutil.rmtree(entry.path, ignore_errors=True)
            except OSError:
                removed_all = False
    return removed_all


def clear_paths(paths: list[str]) -> tuple[int, list[str]]:
    freed = 0
    errors: list[str] = []
    for path in paths:
        name = os.path.basename(path)
        ok, reason = is_safe_cache_path(path)
        if not ok:
            errors.append(f"{name}: {reason}")
            continue
        if holds_work(path):
            errors.append(f"{name}: guarda trabalho (git ou sessões do Claude), ficou.")
            continue
        before = dir_size(path)
        try:
            removed_all = _empty_folder(path)
        except OSError as exc:
            errors.append(f"{name}: {exc.strerror}")
            continue
        freed += max(before - dir_size(path), 0)
        if not removed_all:
            errors.append(f"{name}: alguns arquivos estavam em uso.")
    return freed, errors
