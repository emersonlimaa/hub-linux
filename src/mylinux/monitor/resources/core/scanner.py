from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import sysinfo

DOCUMENTS = "documents"
IMAGES = "images"
VIDEOS = "videos"
AUDIO = "audio"
PROJECTS = "projects"
CODE = "code"
PACKAGES = "packages"
VMS = "vms"
GAMES = "games"
APPDATA = "appdata"
SYSTEM = "system"
CACHE = "cache"
OTHERS = "others"


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    description: str
    color: str


CATEGORIES: dict[str, Category] = {category.key: category for category in (
    Category(VIDEOS, "Vídeos e filmes", "Filmes, séries, gravações e vídeos em geral", "#c4576b"),
    Category(PROJECTS, "Projetos de programação", "Pastas com repositório Git ou arquivos de projeto", "#4a7fc1"),
    Category(GAMES, "Jogos", "Steam, Lutris, Heroic, Wine e afins", "#8a63b8"),
    Category(IMAGES, "Imagens e fotos", "Fotos, capturas de tela, artes e imagens brutas", "#3f9e8c"),
    Category(AUDIO, "Música e áudio", "Músicas, podcasts, gravações e projetos de áudio", "#d08a3e"),
    Category(DOCUMENTS, "Documentos", "PDFs, textos, planilhas, apresentações e e-books", "#5a8f3d"),
    Category(PACKAGES, "Pacotes e instaladores", "Arquivos compactados, .deb, AppImage, ISOs", "#b5852f"),
    Category(VMS, "Máquinas virtuais", "Discos virtuais do VirtualBox, QEMU, VMware e WSL", "#7a7f99"),
    Category(CODE, "Código solto", "Arquivos de código fora de uma pasta de projeto", "#4f9dd4"),
    Category(APPDATA, "Dados de aplicativos", "Configurações e dados em .config, .local e Flatpak", "#9b8e5f"),
    Category(SYSTEM, "Sistema e programas", "Arquivos do Linux e dos programas instalados", "#6f7c8a"),
    Category(CACHE, "Caches e builds", "node_modules, builds, miniaturas e lixeira: recuperável", "#9a5f8a"),
    Category(OTHERS, "Outros arquivos", "Sem categoria reconhecida", "#8b8b8b"),
)}

_EXTENSIONS = {
    DOCUMENTS: """pdf doc docx odt rtf txt md markdown tex epub mobi azw azw3 djvu
        xls xlsx ods csv tsv ppt pptx odp pages numbers key abw wpd fb2 chm
        odg vsdx mpp one onepkg""",
    IMAGES: """jpg jpeg png gif webp bmp tiff tif heic heif avif ico svg psd xcf
        ai cdr eps raw cr2 cr3 nef arw dng orf rw2 raf pef srw kra sketch fig
        jfif""",
    VIDEOS: """mp4 mkv avi mov wmv flv webm m4v mpg mpeg ts m2ts mts 3gp vob ogv
        rmvb asf divx f4v mxf srt sub ass vtt prproj veg kdenlive""",
    AUDIO: """mp3 flac wav ogg oga m4a aac opus wma aiff aif alac ape mid midi amr
        dsf dff mpc ra als flp logicx rpp aup aup3 band sesx""",
    CODE: """py pyi ipynb js mjs cjs jsx ts tsx vue svelte c h cc cpp cxx hpp hh
        cs java kt kts scala go rs rb php pl pm lua r jl swift m mm dart ex exs
        erl hs clj cljs sh bash zsh fish ps1 bat sql html htm css scss sass less
        json json5 yaml yml toml ini cfg conf xml gradle cmake mk makefile
        dockerfile vim el lisp scm f90 pas asm s v sv vhdl tf hcl proto graphql
        prisma astro twig ejs hbs pug""",
    PACKAGES: """zip tar gz tgz bz2 tbz xz txz zst 7z rar lz lz4 lzma arj cab
        deb rpm appimage snap flatpak flatpakref pkg dmg exe msi msix apk xapk
        jar war ear iso nrg mdf cue bin cpio ipk ova""",
    VMS: """qcow qcow2 vdi vmdk vhd vhdx vmem vmsd vmsn vmss nvram hdd img raw
        vdhx qed sparsebundle wsl ext4vhdx""",
}
EXT_MAP = {ext: category for category, names in _EXTENSIONS.items() for ext in names.split()}

CACHE_DIRS = {
    "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".tox", ".nox", ".venv", "venv", ".virtualenvs", "site-packages",
    ".gradle", ".m2", ".ivy2", ".sbt", ".cargo-cache", ".nuget", ".dart_tool",
    ".next", ".nuxt", ".svelte-kit", ".angular", ".turbo", ".parcel-cache",
    ".cache", "Cache", "CachedData", "Code Cache", "GPUCache", "ShaderCache",
    "DawnCache", "GrShaderCache", "thumbnails", "Trash", ".Trash-1000",
    ".npm", ".yarn", ".pnpm-store", ".bun", ".deno", ".gem", ".rustup",
    ".ccache", ".sccache", ".cmake", "CMakeFiles", ".terraform", ".serverless",
    "Pods", "DerivedData", ".ipynb_checkpoints", ".ollama-cache",
}
BUILD_DIRS = {"build", "dist", "target", "out", "bin", "obj", ".output", "_build"}

GAME_DIRS = {
    "steamapps", "Steam", ".steam", "SteamLibrary", "lutris", ".wine", "heroic",
    ".minecraft", "Minecraft", "EpicGames", "GOG Games", "PrismLauncher",
    "multimc", "retroarch", "RetroArch", "ROMs", "roms", "Games", "Jogos",
    "jogos", "com.valvesoftware.Steam", "Proton", "compatdata", "ppsspp",
    "dolphin-emu", "pcsx2", "rpcs3", "yuzu", "ryujinx",
}
GAME_PREFIXES = ("wineprefix", "WINEPREFIX", "Prefix")

APPDATA_DIRS = {
    ".config", ".local", ".var", "snap", ".mozilla", ".thunderbird", ".java",
    ".librewolf", ".pki", ".gnupg", "flatpak",
}

SYSTEM_PREFIXES = (
    "/usr", "/var", "/opt", "/boot", "/lib", "/lib64", "/bin", "/sbin",
    "/etc", "/srv", "/snap", "/swapfile", "/swap.img",
)

NEVER_ENTER = {
    "/proc", "/sys", "/dev", "/run", "/snap", "/sys/fs/cgroup",
    "/var/lib/docker/overlay2", "/var/lib/containers/storage/overlay",
}

PROJECT_MARKERS = frozenset({
    ".git", ".hg", ".svn", "package.json", "pnpm-lock.yaml", "pyproject.toml", "setup.py", "Pipfile",
    "requirements.txt", "environment.yml", "Cargo.toml", "go.mod", "pom.xml", "build.gradle",
    "build.gradle.kts", "composer.json", "Gemfile", "mix.exs", "pubspec.yaml", "CMakeLists.txt",
    "Makefile", "meson.build", "deno.json", "flake.nix", "Dockerfile", "docker-compose.yml",
    "compose.yaml", "Package.swift", "project.clj", "stack.yaml", "dune-project", "Chart.yaml",
    "angular.json", "nuxt.config.ts", "next.config.js", "vite.config.ts", "vite.config.js",
    "tauri.conf.json", "gradlew", "local.properties", ".terraform.lock.hcl", "manage.py", "artisan",
    "unity", "Assembly-CSharp.csproj",
})
WEAK_MARKERS = frozenset({
    "requirements.txt", "Makefile", "Dockerfile", "docker-compose.yml",
    "compose.yaml", "local.properties", "gradlew",
})

MAX_EXPAND_DEPTH = 6
MIN_DIR_SIZE = 1 << 20
MAX_DIR_DEPTH = 10
FRONTIER_PER_WORKER = 12
PROGRESS_INTERVAL = 0.15

_IN_CACHE = 1
_IN_PROJECT = 2
_IN_GAME = 4
_IN_APPDATA = 8
_IN_SYSTEM = 16

_CATEGORY_OF_CONTEXT = ((_IN_CACHE, CACHE), (_IN_GAME, GAMES), (_IN_PROJECT, PROJECTS), (_IN_SYSTEM, SYSTEM))

Progress = Callable[[int, int, str], None]


@dataclass
class CategoryTotal:
    key: str
    size: int = 0
    files: int = 0


def _empty_totals() -> dict[str, CategoryTotal]:
    return {key: CategoryTotal(key) for key in CATEGORIES}


@dataclass
class ScanResult:
    root: str
    size: int = 0
    files: int = 0
    dirs: int = 0
    errors: int = 0
    elapsed: float = 0.0
    partial: bool = False
    as_root: bool = False
    categories: dict[str, CategoryTotal] = field(default_factory=_empty_totals)
    dir_sizes: dict[str, int] = field(default_factory=dict)

    def ordered_categories(self) -> list[CategoryTotal]:
        return sorted((c for c in self.categories.values() if c.size > 0), key=lambda c: c.size, reverse=True)

    def to_json(self) -> str:
        return json.dumps({
            "root": self.root, "size": self.size, "files": self.files, "dirs": self.dirs,
            "errors": self.errors, "elapsed": self.elapsed, "partial": self.partial, "as_root": self.as_root,
            "categories": {key: {"size": c.size, "files": c.files} for key, c in self.categories.items()},
        })

    @classmethod
    def from_json(cls, blob: str) -> ScanResult:
        data = json.loads(blob)
        result = cls(root=data["root"], size=data["size"], files=data["files"], dirs=data["dirs"],
                     errors=data["errors"], elapsed=data["elapsed"], partial=data["partial"],
                     as_root=data["as_root"])
        for key, total in data["categories"].items():
            result.categories[key] = CategoryTotal(key, size=total["size"], files=total["files"])
        return result


class _Node:
    __slots__ = ("path", "context", "depth", "children", "own", "total")

    def __init__(self, path: str, context: int, depth: int) -> None:
        self.path = path
        self.context = context
        self.depth = depth
        self.children: list[_Node] = []
        self.own = 0
        self.total = 0


class _Tally:
    __slots__ = ("files", "dirs", "errors", "categories", "dir_sizes")

    def __init__(self) -> None:
        self.files = 0
        self.dirs = 0
        self.errors = 0
        self.categories = _empty_totals()
        self.dir_sizes: dict[str, int] = {}


def _initial_context(path: str) -> int:
    clean = path.rstrip("/") or "/"
    parts = clean.split("/")
    context = 0
    if any(clean == prefix or clean.startswith(prefix + "/") for prefix in SYSTEM_PREFIXES):
        context |= _IN_SYSTEM
    if any(part in GAME_DIRS for part in parts):
        context |= _IN_GAME
    if any(part in APPDATA_DIRS for part in parts):
        context |= _IN_APPDATA
    if parts[-1] in CACHE_DIRS:
        context |= _IN_CACHE
    return context


def _child_context(name: str, context: int) -> int:
    if name in CACHE_DIRS or (context & _IN_PROJECT and name in BUILD_DIRS):
        return context | _IN_CACHE
    if name in GAME_DIRS or name.startswith(GAME_PREFIXES):
        return context | _IN_GAME
    if name in APPDATA_DIRS:
        return context | _IN_APPDATA
    return context


def _is_project(names: set[str]) -> bool:
    markers = names & PROJECT_MARKERS
    return bool(markers - WEAK_MARKERS) or len(markers) >= 2


def _forced_category(context: int) -> str | None:
    return next((category for flag, category in _CATEGORY_OF_CONTEXT if context & flag), None)


class Scanner:
    def __init__(self, root: str, *, cancel: threading.Event | None = None, progress: Progress | None = None) -> None:
        self.root = os.path.realpath(root)
        self.cancel = cancel or threading.Event()
        self.progress = progress
        self.result = ScanResult(root=self.root)
        self.workers = _worker_count(self.root)
        self._blocked: set[str] = set(NEVER_ENTER)
        self._lock = threading.Lock()
        self._tallies: list[_Tally] = []
        self._seen_inodes: set[tuple[int, int]] = set()
        self._current = self.root

    def run(self) -> ScanResult:
        started = time.monotonic()
        try:
            root_device = os.stat(self.root).st_dev
        except OSError:
            self.result.partial = True
            self.result.errors = 1
            return self.result
        self._blocked |= _foreign_mounts(root_device)
        root_node = _Node(self.root, _initial_context(self.root), 0)
        opened, frontier = self._expand(root_node)
        self._walk_all(frontier)
        for node in reversed(opened):
            node.total = node.own + sum(child.total for child in node.children)
        self._merge(opened + frontier)
        self.result.size = root_node.total
        self.result.dir_sizes[self.root] = root_node.total
        self.result.elapsed = time.monotonic() - started
        self.result.partial = self.cancel.is_set()
        if self.progress:
            self.progress(self.result.files, self.result.size, self.root)
        return self.result

    def _new_tally(self) -> _Tally:
        tally = _Tally()
        with self._lock:
            self._tallies.append(tally)
        return tally

    def _expand(self, root_node: _Node) -> tuple[list[_Node], list[_Node]]:
        tally = self._new_tally()
        opened: list[_Node] = []
        pending: deque[_Node] = deque([root_node])
        target = self.workers * FRONTIER_PER_WORKER
        while (pending and len(pending) < target and pending[0].depth < MAX_EXPAND_DEPTH
               and not self.cancel.is_set()):
            node = pending.popleft()
            listing = self._read_folder(node.path, node.context, tally)
            if listing is not None:
                node.own, subfolders = listing
                node.children = [_Node(path, context, node.depth + 1) for path, context in subfolders]
            opened.append(node)
            pending.extend(node.children)
        return opened, list(pending)

    def _walk_all(self, frontier: list[_Node]) -> None:
        stop = threading.Event()
        reporter = threading.Thread(target=self._report, args=(stop,), daemon=True) if self.progress else None
        if reporter:
            reporter.start()
        local = threading.local()

        def walk(node: _Node) -> None:
            tally = getattr(local, "tally", None)
            if tally is None:
                tally = local.tally = self._new_tally()
            node.total = self._walk(node.path, node.context, node.depth, tally)

        try:
            if len(frontier) <= 1 or self.workers == 1:
                for node in frontier:
                    walk(node)
            else:
                with ThreadPoolExecutor(max_workers=min(self.workers, len(frontier)),
                                        thread_name_prefix="scan") as pool:
                    list(pool.map(walk, frontier))
        finally:
            stop.set()
            if reporter:
                reporter.join(timeout=1.0)

    def _walk(self, path: str, context: int, depth: int, tally: _Tally) -> int:
        if self.cancel.is_set():
            return 0
        listing = self._read_folder(path, context, tally)
        if listing is None:
            return 0
        total, subfolders = listing
        for child, child_context in subfolders:
            if self.cancel.is_set():
                break
            total += self._walk(child, child_context, depth + 1, tally)
        if total >= MIN_DIR_SIZE and depth <= MAX_DIR_DEPTH:
            tally.dir_sizes[path] = total
        return total

    def _read_folder(self, path: str, context: int, tally: _Tally) -> tuple[int, list[tuple[str, int]]] | None:
        try:
            with os.scandir(path) as it:
                entries = list(it)
        except OSError:
            tally.errors += 1
            return None
        if not context & (_IN_PROJECT | _IN_CACHE) and _is_project({entry.name for entry in entries}):
            context |= _IN_PROJECT
        forced = _forced_category(context)
        fallback = APPDATA if context & _IN_APPDATA else OTHERS
        totals = tally.categories
        category_of_extension = EXT_MAP.get
        blocked = self._blocked
        own = files = errors = 0
        subfolders: list[tuple[str, int]] = []
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    if entry.path not in blocked:
                        subfolders.append((entry.path, _child_context(entry.name, context)))
                    continue
                st = entry.stat(follow_symlinks=False)
            except OSError:
                errors += 1
                continue
            if st.st_nlink > 1 and not self._first_sight(st):
                continue
            if forced is None:
                name = entry.name
                dot = name.rfind(".")
                category = category_of_extension(name[dot + 1:].lower(), fallback) if dot > 0 else fallback
            else:
                category = forced
            size = st.st_blocks * 512 or st.st_size
            total = totals[category]
            total.size += size
            total.files += 1
            own += size
            files += 1
        tally.files += files
        tally.dirs += 1
        tally.errors += errors
        self._current = path
        return own, subfolders

    def _first_sight(self, st: os.stat_result) -> bool:
        inode = (st.st_dev, st.st_ino)
        with self._lock:
            if inode in self._seen_inodes:
                return False
            self._seen_inodes.add(inode)
            return True

    def _merge(self, nodes: list[_Node]) -> None:
        result = self.result
        for tally in self._tallies:
            result.files += tally.files
            result.dirs += tally.dirs
            result.errors += tally.errors
            for key, total in tally.categories.items():
                result.categories[key].size += total.size
                result.categories[key].files += total.files
            result.dir_sizes.update(tally.dir_sizes)
        for node in nodes:
            if node.total >= MIN_DIR_SIZE and node.depth <= MAX_DIR_DEPTH:
                result.dir_sizes[node.path] = node.total

    def _report(self, stop: threading.Event) -> None:
        while not stop.wait(PROGRESS_INTERVAL):
            tallies = list(self._tallies)
            files = sum(t.files for t in tallies)
            size = sum(c.size for t in tallies for c in t.categories.values())
            try:
                self.progress(files, size, self._current)
            except Exception:
                return


def _worker_count(root: str) -> int:
    try:
        device = os.stat(root).st_dev
        disk = next((d for d in sysinfo.disks() if os.stat(d.mountpoint).st_dev == device), None)
    except OSError:
        disk = None
    if disk and disk.rotational:
        return 2
    if disk and disk.fstype.startswith("fuse"):
        return 4
    return max(2, min(12, os.cpu_count() or 4))


def _foreign_mounts(root_device: int) -> set[str]:
    foreign: set[str] = set()
    for mount in sysinfo.mounts():
        if mount.mountpoint == "/":
            continue
        try:
            if os.stat(mount.mountpoint).st_dev != root_device:
                foreign.add(mount.mountpoint)
        except OSError:
            foreign.add(mount.mountpoint)
    return foreign


def scan(root: str, *, cancel: threading.Event | None = None, progress: Progress | None = None) -> ScanResult:
    return Scanner(root, cancel=cancel, progress=progress).run()


@dataclass
class ScanTarget:
    path: str
    title: str
    subtitle: str
    icon: str
    needs_root: bool = False


_USER_FOLDERS = ("Downloads", "Documentos", "Documents", "Vídeos", "Videos",
                 "Imagens", "Pictures", "Música", "Music")


def _disk_target(disk: sysinfo.Disk) -> ScanTarget:
    if disk.mountpoint == "/":
        return ScanTarget("/", "Todo o sistema", f"{disk.device} · inclui programas e arquivos do Linux",
                          "drive-harddisk-system-symbolic", needs_root=True)
    return ScanTarget(disk.mountpoint, disk.title, f"{disk.device} · {disk.fs_label} · {disk.kind}",
                      "drive-removable-media-symbolic" if disk.removable else "drive-harddisk-symbolic")


def suggested_targets() -> list[ScanTarget]:
    home = os.path.expanduser("~")
    targets = [ScanTarget(home, "Pasta pessoal", "Seus arquivos, projetos e downloads", "user-home-symbolic")]
    targets += [_disk_target(disk) for disk in sysinfo.disks() if disk.total >= 512 << 20]
    for name in _USER_FOLDERS:
        path = os.path.join(home, name)
        if os.path.isdir(path):
            targets.append(ScanTarget(path, name, "Pasta do usuário", "folder-symbolic"))
    return targets
