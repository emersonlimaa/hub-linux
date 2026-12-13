from __future__ import annotations

import os
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

from ..util import read_text

CLK_TCK = os.sysconf("SC_CLK_TCK") or 100
PAGE_SIZE = os.sysconf("SC_PAGE_SIZE") or 4096
UNKNOWN_CPU = "Processador desconhecido"

_PSEUDO_FS = {
    "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "cgroup", "cgroup2",
    "securityfs", "pstore", "efivarfs", "bpf", "autofs", "hugetlbfs",
    "mqueue", "debugfs", "tracefs", "fusectl", "configfs", "ramfs",
    "binfmt_misc", "rpc_pipefs", "nsfs", "squashfs", "overlay", "fuse.portal",
    "fuse.gvfsd-fuse", "fuse.snapfuse", "nfsd", "selinuxfs", "resctrl",
}
_SKIPPED_MOUNT_PREFIXES = ("/snap/", "/var/snap/", "/sys/", "/proc/", "/dev/")

_FS_LABELS = {
    "ext4": "ext4", "ext3": "ext3", "btrfs": "Btrfs", "xfs": "XFS",
    "vfat": "FAT32", "exfat": "exFAT", "ntfs3": "NTFS", "ntfs": "NTFS",
    "fuseblk": "NTFS/exFAT", "f2fs": "F2FS", "zfs": "ZFS", "iso9660": "CD/DVD",
}

_TEMP_PRIORITY = ("k10temp", "coretemp", "zenpower", "cpu_thermal", "acpitz")

_BATTERY_STATUS = {
    "Charging": "Carregando", "Discharging": "Descarregando",
    "Full": "Carregada", "Not charging": "Não carregando",
}

_VIRTUAL_INTERFACE_PREFIXES = ("docker", "veth", "br-", "virbr")


@dataclass
class CpuSample:
    total: float = 0.0
    per_core: list[float] = field(default_factory=list)
    freq_mhz: float = 0.0


def _cpu_model(cpuinfo: str) -> str:
    for key in ("model name", "Model", "Hardware"):
        found = re.search(rf"^{key}\s*:\s*(.+)$", cpuinfo, re.M)
        if found:
            return found.group(1).strip()
    return UNKNOWN_CPU


def _busy_fraction(previous: tuple[int, int] | None, total: int, idle: int) -> float:
    if not previous:
        return 0.0
    elapsed, idled = total - previous[0], idle - previous[1]
    if elapsed <= 0:
        return 0.0
    return max(0.0, min(1.0, (elapsed - idled) / elapsed))


class CpuMonitor:
    def __init__(self) -> None:
        self._previous: dict[str, tuple[int, int]] = {}
        cpuinfo = read_text("/proc/cpuinfo")
        self.model = _cpu_model(cpuinfo)
        self.threads = cpuinfo.count("processor\t:") or (os.cpu_count() or 1)
        core_ids = {line.split(":", 1)[1].strip() for line in cpuinfo.splitlines() if line.startswith("core id")}
        self.cores = len(core_ids) or (os.cpu_count() or 1)

    def sample(self) -> CpuSample:
        out = CpuSample()
        cores: list[tuple[int, float]] = []
        for line in read_text("/proc/stat").splitlines():
            if not line.startswith("cpu"):
                break
            parts = line.split()
            key = parts[0]
            try:
                ticks = [int(v) for v in parts[1:11]]
            except ValueError:
                continue
            idle = ticks[3] + (ticks[4] if len(ticks) > 4 else 0)
            total = sum(ticks)
            usage = _busy_fraction(self._previous.get(key), total, idle)
            self._previous[key] = (total, idle)
            if key == "cpu":
                out.total = usage
            elif key[3:].isdigit():
                cores.append((int(key[3:]), usage))
        cores.sort()
        out.per_core = [usage for _, usage in cores]
        out.freq_mhz = _average_frequency_mhz()
        return out


def _average_frequency_mhz() -> float:
    values = []
    base = "/sys/devices/system/cpu"
    try:
        names = os.listdir(base)
    except OSError:
        names = []
    for name in names:
        if re.fullmatch(r"cpu\d+", name):
            raw = read_text(f"{base}/{name}/cpufreq/scaling_cur_freq").strip()
            if raw.isdigit():
                values.append(int(raw) / 1000.0)
    if not values:
        for line in read_text("/proc/cpuinfo").splitlines():
            if line.startswith("cpu MHz"):
                try:
                    values.append(float(line.split(":", 1)[1]))
                except ValueError:
                    pass
    return sum(values) / len(values) if values else 0.0


def load_average() -> tuple[float, float, float]:
    try:
        return os.getloadavg()
    except OSError:
        return (0.0, 0.0, 0.0)


def uptime_seconds() -> float:
    raw = read_text("/proc/uptime").split()
    try:
        return float(raw[0])
    except (IndexError, ValueError):
        return 0.0


def process_count() -> tuple[int, int]:
    processes = threads = 0
    try:
        entries = list(os.scandir("/proc"))
    except OSError:
        return 0, 0
    for entry in entries:
        if not entry.name.isdigit():
            continue
        processes += 1
        try:
            threads += len(os.listdir(f"/proc/{entry.name}/task"))
        except OSError:
            threads += 1
    return processes, threads


@dataclass
class Memory:
    total: int = 0
    available: int = 0
    free: int = 0
    buffers: int = 0
    cached: int = 0
    shared: int = 0
    swap_total: int = 0
    swap_free: int = 0

    @property
    def used(self) -> int:
        return max(self.total - self.available, 0)

    @property
    def frac(self) -> float:
        return self.used / self.total if self.total else 0.0

    @property
    def cache_total(self) -> int:
        return self.buffers + self.cached

    @property
    def swap_used(self) -> int:
        return max(self.swap_total - self.swap_free, 0)

    @property
    def swap_frac(self) -> float:
        return self.swap_used / self.swap_total if self.swap_total else 0.0


_MEMINFO_FIELDS = {
    "MemTotal": "total", "MemAvailable": "available", "MemFree": "free",
    "Buffers": "buffers", "Cached": "cached", "Shmem": "shared",
    "SwapTotal": "swap_total", "SwapFree": "swap_free",
}


def memory() -> Memory:
    result = Memory()
    for line in read_text("/proc/meminfo").splitlines():
        name, _, rest = line.partition(":")
        attribute = _MEMINFO_FIELDS.get(name)
        if attribute:
            try:
                setattr(result, attribute, int(rest.split()[0]) * 1024)
            except (IndexError, ValueError):
                pass
    if not result.available:
        result.available = result.free + result.buffers + result.cached
    return result


@dataclass
class Mount:
    mountpoint: str
    fstype: str
    device: str


def _unescape_mount_path(path: str) -> str:
    return path.replace("\\040", " ").replace("\\011", "\t")


def mounts() -> Iterator[Mount]:
    for line in read_text("/proc/self/mountinfo").splitlines():
        try:
            left, right = line.split(" - ", 1)
            mountpoint = _unescape_mount_path(left.split()[4])
            fstype, device = right.split()[:2]
        except (ValueError, IndexError):
            continue
        yield Mount(mountpoint, fstype, device)


@dataclass
class Disk:
    device: str
    mountpoint: str
    fstype: str
    total: int
    used: int
    free: int
    rotational: bool | None = None
    removable: bool = False
    label: str = ""

    @property
    def frac(self) -> float:
        return self.used / self.total if self.total else 0.0

    @property
    def fs_label(self) -> str:
        return _FS_LABELS.get(self.fstype, self.fstype)

    @property
    def kind(self) -> str:
        if self.removable:
            return "Removível"
        if self.rotational is False:
            return "SSD"
        if self.rotational is True:
            return "HD"
        return "Disco"

    @property
    def title(self) -> str:
        if self.mountpoint == "/":
            return "Sistema"
        if self.label:
            return self.label
        return os.path.basename(self.mountpoint.rstrip("/")) or self.mountpoint


def block_device_name(device: str) -> str:
    base = os.path.basename(os.path.realpath(device))
    if re.fullmatch(r"(nvme\d+n\d+|mmcblk\d+)p\d+", base):
        return re.sub(r"p\d+$", "", base)
    return re.sub(r"\d+$", "", base)


def _labels_by_device() -> dict[str, str]:
    labels: dict[str, str] = {}
    folder = "/dev/disk/by-label"
    try:
        names = os.listdir(folder)
    except OSError:
        return labels
    for name in names:
        labels[os.path.realpath(f"{folder}/{name}")] = name.replace("\\x20", " ")
    return labels


def _is_real_disk(mount: Mount) -> bool:
    return (mount.fstype not in _PSEUDO_FS and mount.device.startswith("/dev/")
            and not mount.mountpoint.startswith(_SKIPPED_MOUNT_PREFIXES))


def _disk_of(mount: Mount, vfs: os.statvfs_result, labels: dict[str, str]) -> Disk:
    block = block_device_name(mount.device)
    rotational = read_text(f"/sys/block/{block}/queue/rotational").strip()
    return Disk(
        device=mount.device,
        mountpoint=mount.mountpoint,
        fstype=mount.fstype,
        total=vfs.f_blocks * vfs.f_frsize,
        used=(vfs.f_blocks - vfs.f_bfree) * vfs.f_frsize,
        free=vfs.f_bavail * vfs.f_frsize,
        rotational={"0": False, "1": True}.get(rotational),
        removable=read_text(f"/sys/block/{block}/removable").strip() == "1",
        label=labels.get(os.path.realpath(mount.device), ""),
    )


def disks() -> list[Disk]:
    labels = _labels_by_device()
    seen_devices: set[int] = set()
    result: list[Disk] = []
    for mount in mounts():
        if not _is_real_disk(mount):
            continue
        try:
            device_id = os.stat(mount.mountpoint).st_dev
            vfs = os.statvfs(mount.mountpoint)
        except OSError:
            continue
        if device_id in seen_devices or vfs.f_blocks == 0:
            continue
        seen_devices.add(device_id)
        result.append(_disk_of(mount, vfs, labels))
    result.sort(key=lambda disk: (disk.mountpoint != "/", disk.mountpoint))
    return result


def root_disk() -> Disk | None:
    return next((disk for disk in disks() if disk.mountpoint == "/"), None)


@dataclass
class NetSample:
    rx_rate: float = 0.0
    tx_rate: float = 0.0
    rx_total: int = 0
    tx_total: int = 0
    interfaces: list[str] = field(default_factory=list)


def _is_virtual_interface(name: str) -> bool:
    return name == "lo" or name.startswith(_VIRTUAL_INTERFACE_PREFIXES)


class NetMonitor:
    def __init__(self) -> None:
        self._previous: tuple[float, int, int] | None = None

    def sample(self) -> NetSample:
        received = sent = 0
        active: list[str] = []
        for line in read_text("/proc/net/dev").splitlines()[2:]:
            name, _, rest = line.partition(":")
            name = name.strip()
            parts = rest.split()
            if _is_virtual_interface(name) or len(parts) < 9:
                continue
            try:
                rx, tx = int(parts[0]), int(parts[8])
            except ValueError:
                continue
            received += rx
            sent += tx
            if rx or tx:
                active.append(name)
        now = time.monotonic()
        out = NetSample(rx_total=received, tx_total=sent, interfaces=active)
        if self._previous and now > self._previous[0]:
            elapsed = now - self._previous[0]
            out.rx_rate = max(0.0, (received - self._previous[1]) / elapsed)
            out.tx_rate = max(0.0, (sent - self._previous[2]) / elapsed)
        self._previous = (now, received, sent)
        return out


def _sensor_rank(sensor: tuple[str, float]) -> tuple[int, str]:
    name = sensor[0]
    rank = next((i for i, prefix in enumerate(_TEMP_PRIORITY) if name.startswith(prefix)), 99)
    return rank, name


def _chip_temperatures(folder: str) -> list[tuple[str, float]]:
    chip = read_text(f"{folder}/name").strip() or os.path.basename(folder)
    try:
        files = sorted(os.listdir(folder))
    except OSError:
        return []
    found = []
    for name in files:
        sensor = re.fullmatch(r"temp(\d+)_input", name)
        raw = read_text(f"{folder}/{name}").strip() if sensor else ""
        if not raw.lstrip("-").isdigit():
            continue
        celsius = int(raw) / 1000.0
        if not -40 < celsius < 150:
            continue
        label = read_text(f"{folder}/temp{sensor.group(1)}_label").strip()
        found.append((f"{chip} · {label}" if label else chip, celsius))
    return found


def temperatures() -> list[tuple[str, float]]:
    base = "/sys/class/hwmon"
    try:
        chips = sorted(os.listdir(base))
    except OSError:
        chips = []
    found = [sensor for chip in chips for sensor in _chip_temperatures(f"{base}/{chip}")]
    found.sort(key=_sensor_rank)
    return found


def cpu_temperature() -> float | None:
    found = temperatures()
    for name, value in found:
        if name.startswith(_TEMP_PRIORITY) or "Package" in name or "Tctl" in name:
            return value
    return found[0][1] if found else None


@dataclass
class Battery:
    percent: float
    status: str
    time_left: float | None = None


def _battery_time_left(folder: str) -> float | None:
    try:
        charge = int(read_text(f"{folder}/energy_now") or read_text(f"{folder}/charge_now"))
        rate = int(read_text(f"{folder}/power_now") or read_text(f"{folder}/current_now"))
    except ValueError:
        return None
    return charge / rate * 3600 if rate > 0 else None


def battery() -> Battery | None:
    base = "/sys/class/power_supply"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None
    for name in names:
        folder = f"{base}/{name}"
        capacity = read_text(f"{folder}/capacity").strip()
        if read_text(f"{folder}/type").strip() != "Battery" or not capacity.isdigit():
            continue
        status = read_text(f"{folder}/status").strip() or "Desconhecido"
        return Battery(percent=int(capacity) / 100.0, status=_BATTERY_STATUS.get(status, status),
                       time_left=_battery_time_left(folder))
    return None


@dataclass
class Process:
    pid: int
    name: str
    cmdline: str
    cpu: float
    rss: int
    own: bool


def _cpu_ticks_and_name(pid: int) -> tuple[int, str] | None:
    stat = read_text(f"/proc/{pid}/stat")
    try:
        name = stat[stat.index("(") + 1:stat.rindex(")")]
        fields = stat[stat.rindex(")") + 2:].split()
        return int(fields[11]) + int(fields[12]), name
    except (ValueError, IndexError):
        return None


def _resident_bytes(pid: int) -> int:
    statm = read_text(f"/proc/{pid}/statm").split()
    try:
        return int(statm[1]) * PAGE_SIZE
    except (IndexError, ValueError):
        return 0


def _owner(pid: int) -> int:
    try:
        return os.stat(f"/proc/{pid}").st_uid
    except OSError:
        return -1


class ProcessMonitor:
    def __init__(self) -> None:
        self._previous_ticks: dict[int, int] = {}
        self._previous_time = time.monotonic()
        self._uid = os.getuid()
        self._cpu_count = os.cpu_count() or 1

    def sample(self, limit: int = 8) -> list[Process]:
        now = time.monotonic()
        elapsed = max(now - self._previous_time, 1e-6)
        self._previous_time = now
        try:
            pids = [int(name) for name in os.listdir("/proc") if name.isdigit()]
        except OSError:
            return []
        ticks_now: dict[int, int] = {}
        processes: list[Process] = []
        for pid in pids:
            stat = _cpu_ticks_and_name(pid)
            if stat is None:
                continue
            ticks, name = stat
            ticks_now[pid] = ticks
            previous = self._previous_ticks.get(pid)
            cpu = 0.0 if previous is None else max(0.0, (ticks - previous) / CLK_TCK / elapsed / self._cpu_count)
            cmdline = read_text(f"/proc/{pid}/cmdline").replace("\x00", " ").strip()
            processes.append(Process(pid=pid, name=name, cmdline=cmdline or name, cpu=cpu,
                                     rss=_resident_bytes(pid), own=_owner(pid) == self._uid))
        self._previous_ticks = ticks_now
        processes.sort(key=lambda p: (p.cpu, p.rss), reverse=True)
        return processes[:limit]


def hostname() -> str:
    return read_text("/proc/sys/kernel/hostname").strip() or os.uname().nodename


def kernel() -> str:
    return os.uname().release


def distro() -> str:
    for path in ("/etc/os-release", "/usr/lib/os-release"):
        found = re.search(r'^PRETTY_NAME="?([^"\n]+)"?', read_text(path), re.M)
        if found:
            return found.group(1)
    return "Linux"


def desktop() -> str:
    current = os.environ.get("XDG_CURRENT_DESKTOP", "")
    session = os.environ.get("XDG_SESSION_TYPE", "")
    parts = [p for p in (current.split(":")[0], session) if p]
    return " · ".join(parts) or "Desconhecido"
