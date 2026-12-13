from __future__ import annotations

import fnmatch
import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from ..util import run

APT = "apt"
SNAP = "snap"
FLATPAK = "flatpak"
MANUAL = "manual"

PROTECTED_PATTERNS = (
    "apt", "apt-utils", "dpkg", "debconf", "base-files", "base-passwd",
    "bash", "dash", "coreutils", "util-linux", "login", "passwd", "sudo",
    "libc6", "libc-bin", "libgcc-s1", "libstdc++6", "zlib1g", "tar", "gzip",
    "systemd*", "udev", "dbus*", "polkitd", "pkexec", "policykit-1",
    "python3", "python3-minimal", "python3.*", "libpython3*",
    "python3-gi", "python3-gi-cairo", "gir1.2-gtk-4.0", "gir1.2-adw-1",
    "gir1.2-glib-2.0", "libgtk-4-*", "libadwaita-1-*", "libglib2.0-*",
    "linux-image*", "linux-headers*", "linux-modules*", "linux-generic*",
    "linux-firmware", "grub*", "shim*", "initramfs-tools*", "zstd",
    "ubuntu-desktop*", "ubuntu-session", "ubuntu-minimal", "ubuntu-standard",
    "ubuntu-advantage-tools", "ubuntu-pro-client*", "ubuntu-release-upgrader*",
    "gnome-shell*", "gnome-session*", "gdm3", "lightdm", "sddm", "mutter*",
    "xwayland", "xserver-xorg*", "xorg", "wayland*", "libwayland*",
    "mesa-*", "libgl1*", "libegl1*", "libdrm*", "nvidia-*", "libnvidia-*",
    "network-manager*", "netplan.io", "systemd-resolved", "resolvconf",
    "openssh-server", "ca-certificates", "gpg*", "gnupg*",
    "snapd", "flatpak", "fwupd*", "plymouth*", "cryptsetup*", "lvm2", "mdadm",
    "e2fsprogs", "dosfstools", "ntfs-3g", "fuse3", "libfuse3-*",
    "perl*", "gcc-*", "libatk*", "libcairo*", "libpango*", "libgdk-pixbuf*",
)

PROTECTED_SNAPS = ("snapd", "core", "core1?", "core2?", "bare")

SHARED_SNAP_PATTERNS = (
    "gnome-*", "kf5-*", "kf6-*", "mesa-*", "ffmpeg-*", "gtk-common-themes",
    "*-2204", "*-2404", "wine-platform*", "qt*-core*", "cups",
    "snapd-desktop-integration", "firmware-updater", "desktop-security-center",
    "prompting-client", "bare",
)

REQUIRED_PRIORITIES = ("required", "important")

_APT_REMOVAL_LINE = re.compile(r"^(Remv|Purg)\s+(\S+)")
_DESKTOP_DIRS = [
    "/usr/share/applications",
    "/usr/local/share/applications",
    "/var/lib/snapd/desktop/applications",
    "/var/lib/flatpak/exports/share/applications",
    os.path.expanduser("~/.local/share/flatpak/exports/share/applications"),
    os.path.expanduser("~/.local/share/applications"),
]
_USER_DESKTOP_DIR = os.path.expanduser("~/.local/share/applications")
_SNAP_DESKTOP_DIR = "/var/lib/snapd/desktop/applications/"
_LOCALES = ("pt_BR", "pt")
_DEFAULT_ICON = "application-x-executable-symbolic"


def matches_any(name: str, patterns) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in patterns)


def base_name(package: str) -> str:
    return package.split(":", 1)[0]


def is_protected_apt(name: str) -> bool:
    return matches_any(base_name(name), PROTECTED_PATTERNS)


def is_protected_snap(name: str) -> bool:
    return matches_any(name, PROTECTED_SNAPS)


@dataclass
class App:
    ident: str
    kind: str
    name: str
    summary: str = ""
    size: int = 0
    icon: str = ""
    desktop_file: str = ""
    priority: str = ""
    essential: bool = False
    is_app: bool = False
    is_system: bool = False
    shared: bool = False
    extra: str = ""

    @property
    def protected(self) -> bool:
        if self.is_system:
            return True
        if self.kind == APT:
            return self.essential or self.priority in REQUIRED_PRIORITIES or is_protected_apt(self.ident)
        if self.kind == SNAP:
            return is_protected_snap(self.ident)
        return False

    @property
    def sort_name(self) -> str:
        return self.name.casefold()

    def show_as_menu_app(self, entry: DesktopEntry, path: str) -> None:
        self.name = entry.name
        self.summary = entry.comment or self.summary
        self.icon = entry.icon or _DEFAULT_ICON
        self.desktop_file = path
        self.is_app = True


@dataclass
class RemovalPlan:
    targets: list[App] = field(default_factory=list)
    removed: list[tuple[str, int]] = field(default_factory=list)
    freed: int = 0
    blocked: list[str] = field(default_factory=list)
    error: str = ""

    @property
    def extra_count(self) -> int:
        requested = {base_name(t.ident) for t in self.targets}
        return len([name for name, _ in self.removed if name not in requested])


@dataclass
class DesktopEntry:
    path: str
    name: str
    comment: str = ""
    icon: str = ""
    no_display: bool = False
    snap_name: str = ""
    flatpak_ref: str = ""


def _desktop_entry_fields(lines: list[str]) -> dict[str, str]:
    fields: dict[str, str] = {}
    in_main = False
    for line in lines:
        line = line.strip()
        if line.startswith("["):
            if in_main:
                break
            in_main = line == "[Desktop Entry]"
        elif in_main and "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            fields[key.strip()] = value.strip()
    return fields


def _parse_desktop(path: str) -> DesktopEntry | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            fields = _desktop_entry_fields(fh.read().splitlines())
    except OSError:
        return None

    def localized(key: str) -> str:
        return next((fields[f"{key}[{loc}]"] for loc in _LOCALES if fields.get(f"{key}[{loc}]")),
                    fields.get(key, ""))

    name = localized("Name")
    if not name:
        return None
    return DesktopEntry(
        path=path,
        name=name,
        comment=localized("Comment") or localized("GenericName"),
        icon=fields.get("Icon", ""),
        no_display=fields.get("NoDisplay", "").lower() == "true" or fields.get("Hidden", "").lower() == "true",
        snap_name=fields.get("X-SnapInstanceName", ""),
        flatpak_ref=fields.get("X-Flatpak", ""),
    )


def desktop_entries() -> dict[str, DesktopEntry]:
    entries: dict[str, DesktopEntry] = {}
    for folder in _DESKTOP_DIRS:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            path = os.path.join(folder, name)
            entry = _parse_desktop(path) if name.endswith(".desktop") else None
            if entry:
                entries[path] = entry
    return entries


def _dpkg_desktop_index() -> dict[str, str]:
    index: dict[str, str] = {}
    try:
        entries = os.scandir("/var/lib/dpkg/info")
    except OSError:
        return index
    with entries as it:
        for entry in it:
            if not entry.name.endswith(".list"):
                continue
            try:
                with open(entry.path, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            if b"/share/applications/" not in data:
                continue
            package = base_name(entry.name[:-5])
            for line in data.split(b"\n"):
                if line.endswith(b".desktop") and b"/share/applications/" in line:
                    index.setdefault(line.decode("utf-8", "replace"), package)
    return index


def apt_packages() -> dict[str, App]:
    query = ("${binary:Package}|${db:Status-Status}|${Installed-Size}|"
             "${Essential}|${Priority}|${binary:Summary}\n")
    code, out = run(["dpkg-query", "-W", f"-f={query}"])
    apps: dict[str, App] = {}
    if code not in (0, 1):
        return apps
    for line in out.splitlines():
        parts = line.split("|", 5)
        if len(parts) < 6 or parts[1] != "installed":
            continue
        name, _status, size, essential, priority, summary = parts
        base = base_name(name)
        apps[base] = App(
            ident=name, kind=APT, name=base, summary=summary.strip(),
            size=int(size) * 1024 if size.strip().isdigit() else 0,
            essential=essential.strip() == "yes", priority=priority.strip(),
        )
    return apps


def apt_removals(simulation: str) -> list[str]:
    return [base_name(m.group(2)) for m in map(_APT_REMOVAL_LINE.match, simulation.splitlines()) if m]


def leftovers_before() -> set[str]:
    _code, out = run(["apt-get", "-s", "autoremove", "--purge"], timeout=120)
    return set(apt_removals(out))


def only_this_removal(removals: list[str], requested: list[str], leftovers: set[str]) -> list[str]:
    requested_names = {base_name(name) for name in requested}
    return [name for name in removals if name in requested_names or name not in leftovers]


def _is_needed_by_system(name: str, inventory: dict[str, App]) -> bool:
    info = inventory.get(name)
    return is_protected_apt(name) or bool(info and (info.essential or info.priority in REQUIRED_PRIORITIES))


def _first_apt_error(out: str) -> str:
    return next((line[2:].strip() for line in out.splitlines() if line.startswith("E:")), "")


def simulate_apt_removal(targets: list[App]) -> RemovalPlan:
    plan = RemovalPlan(targets=list(targets))
    names = [t.ident for t in targets]
    if not names:
        plan.error = "Nada selecionado."
        return plan
    plan.blocked = [t.name for t in targets if t.protected]
    if plan.blocked:
        return plan
    code, out = run(["apt-get", "-s", "remove", "--purge", "--auto-remove", *names], timeout=120)
    inventory = apt_packages()
    removals = only_this_removal(apt_removals(out), names, leftovers_before())
    if code != 0 and not removals:
        plan.error = _first_apt_error(out) or "Não foi possível calcular a remoção."
        return plan
    plan.removed = [(name, inventory[name].size if name in inventory else 0) for name in removals]
    plan.blocked = [name for name in removals if _is_needed_by_system(name, inventory)]
    plan.freed = sum(size for _, size in plan.removed)
    return plan


def autoremovable() -> RemovalPlan:
    _code, out = run(["apt-get", "-s", "autoremove", "--purge"], timeout=120)
    inventory = apt_packages()
    plan = RemovalPlan()
    plan.removed = [(name, inventory[name].size if name in inventory else 0) for name in apt_removals(out)]
    plan.freed = sum(size for _, size in plan.removed)
    return plan


def apt_cache_size() -> int:
    total = 0
    for folder in ("/var/cache/apt/archives", "/var/cache/apt/archives/partial"):
        try:
            with os.scandir(folder) as it:
                for entry in it:
                    if entry.name.endswith((".deb", ".ddeb")):
                        try:
                            total += entry.stat().st_size
                        except OSError:
                            pass
        except OSError:
            pass
    return total


def _snap_files() -> tuple[dict[str, int], dict[str, int]]:
    sizes: dict[str, int] = {}
    revisions: dict[str, int] = {}
    try:
        with os.scandir("/var/lib/snapd/snaps") as it:
            for entry in it:
                if not entry.name.endswith(".snap"):
                    continue
                name = entry.name[:-5].rsplit("_", 1)[0]
                try:
                    sizes[name] = sizes.get(name, 0) + entry.stat().st_size
                except OSError:
                    pass
                revisions[name] = revisions.get(name, 0) + 1
    except OSError:
        pass
    return sizes, revisions


def _snap_summary(is_base: bool, is_shared: bool) -> str:
    if is_base:
        return "Componente de base do Snap"
    if is_shared:
        return "Plataforma compartilhada entre aplicativos"
    return "Aplicativo instalado via Snap"


def snap_packages() -> dict[str, App]:
    apps: dict[str, App] = {}
    code, out = run(["snap", "list", "--all"], timeout=30)
    if code != 0:
        return apps
    sizes, revisions = _snap_files()
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 5:
            continue
        name = parts[0]
        notes = parts[5] if len(parts) > 5 else ""
        if "disabled" in notes and name in apps:
            continue
        is_base = is_protected_snap(name) or any(tag in notes for tag in ("base", "snapd"))
        is_shared = not is_base and (matches_any(name, SHARED_SNAP_PATTERNS) or "disabled" in notes)
        count = revisions.get(name, 1)
        apps[name] = App(
            ident=name, kind=SNAP, name=name, size=sizes.get(name, 0), is_system=is_base, shared=is_shared,
            extra=f"{count} versões guardadas" if count > 1 else "",
            summary=_snap_summary(is_base, is_shared),
        )
    return apps


def snap_old_revisions() -> tuple[int, int]:
    code, out = run(["snap", "list", "--all"], timeout=30)
    if code != 0:
        return 0, 0
    count = total = 0
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 6 or "disabled" not in parts[-1]:
            continue
        count += 1
        try:
            total += os.stat(f"/var/lib/snapd/snaps/{parts[0]}_{parts[2]}.snap").st_size
        except OSError:
            pass
    return count, total


_SIZE_RE = re.compile(r"([\d.,]+)\s*([kKMGTt]?i?[Bb])")
_SIZE_UNITS = {"b": 1, "kb": 1000, "kib": 1024, "mb": 1000**2, "mib": 1024**2,
               "gb": 1000**3, "gib": 1024**3, "tb": 1000**4, "tib": 1024**4}


def parse_size(text: str) -> int:
    found = _SIZE_RE.search(text.strip())
    if not found:
        return 0
    number = found.group(1)
    if number.count(",") == 1 and number.count(".") >= 1:
        number = number.replace(".", "").replace(",", ".")
    else:
        number = number.replace(",", ".")
    try:
        value = float(number)
    except ValueError:
        return 0
    return int(value * _SIZE_UNITS.get(found.group(2).lower(), 1))


def flatpak_packages() -> dict[str, App]:
    apps: dict[str, App] = {}
    code, out = run(["flatpak", "list", "--app", "--columns=application,name,version,size,origin"], timeout=30)
    if code != 0:
        return apps
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 4:
            continue
        ident, name, size = parts[0], parts[1], parts[3]
        origin = parts[4] if len(parts) > 4 else ""
        apps[ident] = App(
            ident=ident, kind=FLATPAK, name=name or ident, size=parse_size(size), is_app=True,
            summary=f"Flatpak de {origin}" if origin else "Aplicativo Flatpak",
        )
    return apps


@dataclass
class Inventory:
    apps: list[App] = field(default_factory=list)
    packages: list[App] = field(default_factory=list)
    snaps: list[App] = field(default_factory=list)
    flatpaks: list[App] = field(default_factory=list)


def _read_in_parallel(jobs: dict[str, Callable[[], dict]]) -> dict[str, dict]:
    results: dict[str, dict] = {}

    def collect(key: str, job: Callable[[], dict]) -> None:
        try:
            results[key] = job()
        except Exception:
            results[key] = {}

    threads = [threading.Thread(target=collect, args=item, daemon=True) for item in jobs.items()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return {key: results.get(key) or {} for key in jobs}


def _desktop_stem(path: str) -> str:
    return os.path.basename(path)[:-len(".desktop")]


def _claim_flatpak(path: str, entry: DesktopEntry, flatpaks: dict[str, App]) -> None:
    ref = entry.flatpak_ref.split("/")[1] if entry.flatpak_ref.count("/") >= 1 else _desktop_stem(path)
    app = flatpaks.get(ref) or flatpaks.get(_desktop_stem(path))
    if app:
        app.show_as_menu_app(entry, path)


def _claim_snap(path: str, entry: DesktopEntry, snaps: dict[str, App]) -> None:
    app = snaps.get(entry.snap_name or _desktop_stem(path).split("_", 1)[0])
    if app and not app.is_system and not app.shared and not app.is_app:
        app.show_as_menu_app(entry, path)


def _apt_menu_app(path: str, entry: DesktopEntry, package: App) -> App:
    app = App(ident=package.ident, kind=APT, name=package.name, summary=package.summary, size=package.size,
              priority=package.priority, essential=package.essential)
    app.show_as_menu_app(entry, path)
    return app


def _local_shortcut(path: str, entry: DesktopEntry) -> App:
    app = App(ident=path, kind=MANUAL, name=entry.name, summary="Atalho criado manualmente",
              size=os.path.getsize(path) if os.path.exists(path) else 0)
    app.show_as_menu_app(entry, path)
    return app


def build_inventory() -> Inventory:
    found = _read_in_parallel({
        "apt": apt_packages, "snap": snap_packages, "flatpak": flatpak_packages,
        "entries": desktop_entries, "dpkg_index": _dpkg_desktop_index,
    })
    apt, snaps, flatpaks, dpkg_index = found["apt"], found["snap"], found["flatpak"], found["dpkg_index"]
    apt_apps: dict[str, App] = {}
    shortcuts: list[App] = []
    for path, entry in found["entries"].items():
        if entry.no_display:
            continue
        if "/flatpak/exports/" in path:
            _claim_flatpak(path, entry, flatpaks)
        elif path.startswith(_SNAP_DESKTOP_DIR):
            _claim_snap(path, entry, snaps)
        elif dpkg_index.get(path) in apt:
            package = apt[dpkg_index[path]]
            apt_apps.setdefault(package.ident, _apt_menu_app(path, entry, package))
        elif path.startswith(_USER_DESKTOP_DIR):
            shortcuts.append(_local_shortcut(path, entry))

    def by_name(apps) -> list[App]:
        return sorted(apps, key=lambda a: a.sort_name)

    return Inventory(
        apps=by_name([*apt_apps.values(), *(a for a in snaps.values() if a.is_app),
                      *(a for a in flatpaks.values() if a.is_app), *shortcuts]),
        packages=by_name(apt.values()),
        snaps=by_name(snaps.values()),
        flatpaks=by_name(flatpaks.values()),
    )
