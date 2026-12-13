from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field

from ..util import fmt_bytes, fmt_duration, read_bytes, read_text, run
from . import sysinfo

MODULES_NEED_ROOT = "modules-need-root"
MODULES_UNREADABLE = "modules-unreadable"

_IDS_DIRS = ("/usr/share/misc", "/usr/share/hwdata")
_DMI = "/sys/class/dmi/id"

_CHASSIS = {
    "3": "Computador de mesa", "4": "Desktop baixo", "5": "Gabinete pizza",
    "6": "Mini torre", "7": "Torre", "8": "Portátil", "9": "Notebook",
    "10": "Subnotebook", "11": "Portátil de mão", "13": "All-in-one",
    "14": "Subnotebook", "15": "Desktop compacto", "16": "Notebook robusto",
    "17": "Servidor em rack", "23": "Servidor em rack", "30": "Tablet",
    "31": "Conversível", "32": "Destacável",
}

_BRANDS = {
    "micro-star international co., ltd.": "MSI",
    "asustek computer inc.": "ASUS",
    "gigabyte technology co., ltd.": "Gigabyte",
    "american megatrends international, llc.": "AMI",
    "american megatrends inc.": "AMI",
    "asrock": "ASRock",
    "hewlett-packard": "HP",
    "dell inc.": "Dell",
    "lenovo": "Lenovo",
    "intel corporation": "Intel",
    "advanced micro devices, inc.": "AMD",
    "nvidia corporation": "NVIDIA",
    "realtek semiconductor co., ltd.": "Realtek",
}
_COMPANY_SUFFIXES = (", Inc.", " Inc.", " Co., Ltd.", " Corporation", " Corp.",
                     ", LLC.", " LLC", " Ltd.", " GmbH", " S.A.")
_FIRMWARE_PLACEHOLDERS = {
    "default string", "to be filled by o.e.m.", "system manufacturer",
    "system product name", "none", "n/a", "unknown", "not specified",
    "to be filled by oem", "", "o.e.m.",
}

_CACHE_TYPES = {"Data": "dados", "Instruction": "instruções", "Unified": ""}

_DMIDECODE_FIELDS = {
    "Size": "size", "Locator": "slot", "Bank Locator": "bank",
    "Type": "type", "Speed": "max_speed",
    "Configured Memory Speed": "speed", "Manufacturer": "manufacturer",
    "Part Number": "model", "Serial Number": "serial",
    "Form Factor": "form_factor",
}
_DMIDECODE_EMPTY = ("not specified", "unknown", "none", "no module installed")

_CONNECTORS = {
    "DP": "DisplayPort", "HDMI-A": "HDMI", "HDMI-B": "HDMI", "DVI-D": "DVI",
    "DVI-I": "DVI", "eDP": "Tela interna", "VGA": "VGA", "Virtual": "Virtual",
    "DSI": "Tela interna", "Writeback": "Virtual",
}

_NETWORK_STATES = {"up": "conectada", "down": "desconectada", "unknown": "estado desconhecido"}

_USB_ROOT_HUB_VENDOR = "1d6b"
_USB_HUB_CLASS = "09"


@dataclass
class Row:
    title: str
    subtitle: str = ""
    icon: str = ""
    details: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Section:
    key: str
    title: str
    rows: list[Row] = field(default_factory=list)
    note: str = ""


def _read(path: str) -> str:
    return read_text(path).strip()


def _filled(details: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(name, value) for name, value in details if value]


def brand(value: str) -> str:
    clean = value.strip()
    short = _BRANDS.get(clean.lower())
    if short:
        return short
    for suffix in _COMPANY_SUFFIXES:
        if clean.endswith(suffix):
            return clean[:-len(suffix)].strip()
    return clean


def _meaningful(value: str) -> str:
    return "" if value.strip().lower() in _FIRMWARE_PLACEHOLDERS else value.strip()


def _ids_path(name: str) -> str | None:
    return next((p for p in (os.path.join(d, name) for d in _IDS_DIRS) if os.path.isfile(p)), None)


def _lookup_pci_names(wanted: set[tuple[str, str]]) -> dict[tuple[str, str], tuple[str, str]]:
    names = {key: ("", "") for key in wanted}
    path = _ids_path("pci.ids")
    if not path or not wanted:
        return names
    vendors = {vendor for vendor, _ in wanted}
    vendor_id = vendor_name = ""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if not line or line.startswith("#"):
                    continue
                if not line.startswith("\t"):
                    vendor_id = line[:4].lower()
                    vendor_name = line[4:].strip() if vendor_id in vendors else ""
                    continue
                key = (vendor_id, line[1:5].lower())
                if vendor_id in vendors and not line.startswith("\t\t") and key in wanted:
                    names[key] = (vendor_name, line[5:].strip())
    except OSError:
        pass
    return names


def _pnp_vendors() -> dict[str, str]:
    path = _ids_path("pnp.ids")
    vendors: dict[str, str] = {}
    if not path:
        return vendors
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("#") or "\t" not in line:
                    continue
                code, _, name = line.partition("\t")
                if len(code.strip()) == 3:
                    vendors[code.strip().upper()] = name.strip()
    except OSError:
        pass
    return vendors


def _firmware_row() -> Row:
    boot = "UEFI" if os.path.isdir("/sys/firmware/efi") else "BIOS legado"
    version = _meaningful(_read(f"{_DMI}/bios_version"))
    if not version:
        return Row(title=boot, subtitle="Modo de inicialização", icon="emblem-system-symbolic")
    detail = " · ".join(x for x in (brand(_meaningful(_read(f"{_DMI}/bios_vendor"))),
                                    _meaningful(_read(f"{_DMI}/bios_date"))) if x)
    return Row(title=f"Firmware {version}", subtitle=f"{boot}{' · ' + detail if detail else ''}",
               icon="emblem-system-symbolic")


def machine_section() -> Section:
    manufacturer = brand(_meaningful(_read(f"{_DMI}/sys_vendor")))
    model = _meaningful(_read(f"{_DMI}/product_name"))
    board_maker = brand(_meaningful(_read(f"{_DMI}/board_vendor")))
    board = _meaningful(_read(f"{_DMI}/board_name"))
    section = Section("machine", "Computador")
    if manufacturer or model:
        section.rows.append(Row(
            title=" ".join(x for x in (manufacturer, model) if x),
            subtitle=_CHASSIS.get(_read(f"{_DMI}/chassis_type"), "") or "Sistema",
            icon="computer-symbolic"))
    if board:
        section.rows.append(Row(
            title=board, subtitle=f"Placa-mãe{' · ' + board_maker if board_maker else ''}",
            icon="application-x-firmware-symbolic"))
    section.rows.append(_firmware_row())
    return section


def _cache_size(raw: str) -> str:
    if not raw.endswith("K"):
        return raw
    kb = int(raw[:-1]) if raw[:-1].isdigit() else 0
    if kb >= 1024:
        return f"{kb // 1024} MB"
    return f"{kb} KB" if kb else raw


def _cpu_caches() -> list[str]:
    base = "/sys/devices/system/cpu/cpu0/cache"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    caches = []
    for name in names:
        level = _read(f"{base}/{name}/level") if name.startswith("index") else ""
        if not level:
            continue
        kind = _read(f"{base}/{name}/type")
        label = _CACHE_TYPES.get(kind, kind.lower())
        caches.append(f"L{level}{' ' + label if label else ''} {_cache_size(_read(f'{base}/{name}/size'))}")
    return caches


def _ghz(khz: str) -> str:
    return f"{int(khz) / 1_000_000:.1f}".replace(".", ",")


def _cpu_frequency_range() -> str:
    highest = _read("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq")
    lowest = _read("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_min_freq")
    if not highest.isdigit():
        return ""
    if lowest.isdigit():
        return f"{_ghz(lowest)} a {_ghz(highest)} GHz"
    return f"até {_ghz(highest)} GHz"


def _cpu_flags(cpuinfo: str) -> set[str]:
    found = re.search(r"^flags\s*:(.*)$", cpuinfo, re.M)
    return set(found.group(1).split()) if found else set()


def cpu_section() -> Section:
    cpu = sysinfo.CpuMonitor()
    cpuinfo = _read("/proc/cpuinfo")
    flags = _cpu_flags(cpuinfo)
    virtualization = "Intel VT-x" if "vmx" in flags else "AMD-V" if "svm" in flags else ""
    sockets = len({m.group(1) for m in re.finditer(r"^physical id\s*:\s*(\d+)", cpuinfo, re.M)}) or 1
    frequency = _cpu_frequency_range()
    caches = _cpu_caches()
    temperature = sysinfo.cpu_temperature()
    details = _filled([
        ("Núcleos", f"{cpu.cores} físicos · {cpu.threads} lógicos"),
        ("Frequência", frequency),
        ("Cache", " · ".join(caches)),
        ("Soquetes", str(sockets) if sockets > 1 else ""),
        ("Virtualização", f"{virtualization} disponível" if virtualization else ""),
        ("Arquitetura", os.uname().machine),
        ("Temperatura agora", f"{temperature:.0f} °C" if temperature else ""),
    ])
    section = Section("cpu", "Processador")
    section.rows.append(Row(
        title=cpu.model,
        subtitle=f"{cpu.cores} núcleos · {cpu.threads} threads" + (f" · {frequency}" if frequency else ""),
        icon="speedometer-symbolic", details=details))
    return section


def _module_row(module: dict) -> Row:
    return Row(
        title=f"{module.get('slot', 'Slot')} · {module.get('size', '?')}",
        subtitle=" · ".join(p for p in (module.get("type"), module.get("speed")) if p) or "Módulo instalado",
        icon="application-x-firmware-symbolic",
        details=_filled([
            ("Fabricante", module.get("manufacturer", "")),
            ("Modelo", module.get("model", "")),
            ("Número de série", module.get("serial", "")),
            ("Forma", module.get("form_factor", "")),
        ]))


def memory_section(modules: list[dict] | None = None) -> Section:
    mem = sysinfo.memory()
    details = [
        ("Em uso agora", fmt_bytes(mem.used)),
        ("Disponível", fmt_bytes(mem.available)),
        ("Em cache", fmt_bytes(mem.cache_total)),
    ]
    if mem.swap_total:
        details.append(("Memória virtual", f"{fmt_bytes(mem.swap_used)} de {fmt_bytes(mem.swap_total)}"))
    section = Section("memory", "Memória")
    section.rows.append(Row(title=f"{fmt_bytes(mem.total)} de memória RAM", subtitle="Total instalado",
                            icon="drive-harddisk-symbolic", details=details))
    if modules is None:
        section.note = MODULES_NEED_ROOT
    elif not modules:
        section.note = MODULES_UNREADABLE
    else:
        section.rows.extend(_module_row(module) for module in modules)
    return section


def _gigabytes_from_megabytes(size: str) -> str:
    if not size.endswith(" MB"):
        return size
    try:
        megabytes = int(size.split()[0])
    except ValueError:
        return size
    return f"{megabytes // 1024} GB" if megabytes >= 1024 else size


def parse_dmidecode_memory(text: str) -> list[dict]:
    modules: list[dict] = []
    current: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Memory Device"):
            if current.get("size"):
                modules.append(current)
            current = {}
            continue
        name, separator, value = line.partition(":")
        value = value.strip()
        target = _DMIDECODE_FIELDS.get(name.strip())
        if separator and target and value.lower() not in _DMIDECODE_EMPTY:
            current[target] = value
    if current.get("size"):
        modules.append(current)
    for module in modules:
        module.setdefault("speed", module.get("max_speed", ""))
        module["size"] = _gigabytes_from_megabytes(module["size"])
    return modules


@dataclass
class PciDevice:
    slot: str
    class_code: str
    vendor: str
    device: str
    driver: str

    @property
    def ids(self) -> tuple[str, str]:
        return self.vendor, self.device


def _driver_of(folder: str) -> str:
    link = f"{folder}/driver"
    return os.path.basename(os.path.realpath(link)) if os.path.islink(link) else ""


def _pci_devices() -> list[PciDevice]:
    base = "/sys/bus/pci/devices"
    try:
        slots = sorted(os.listdir(base))
    except OSError:
        return []
    devices = []
    for slot in slots:
        folder = f"{base}/{slot}"
        class_code = _read(f"{folder}/class")
        if class_code:
            devices.append(PciDevice(
                slot=slot, class_code=class_code,
                vendor=_read(f"{folder}/vendor").replace("0x", "").lower(),
                device=_read(f"{folder}/device").replace("0x", "").lower(),
                driver=_driver_of(folder)))
    return devices


@dataclass
class NvidiaGpu:
    name: str
    memory: str
    driver: str
    temperature: str = ""
    utilization: str = ""


def _nvidia_gpus() -> list[NvidiaGpu]:
    code, out = run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version,"
                     "temperature.gpu,utilization.gpu", "--format=csv,noheader"], timeout=10)
    if code != 0:
        return []
    gpus = []
    for line in out.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 3:
            gpus.append(NvidiaGpu(*parts[:5]))
    return gpus


def _gpu_row(device: PciDevice, names: dict, nvidia: NvidiaGpu | None) -> Row:
    vendor, product = names.get(device.ids, ("", ""))
    vendor = brand(vendor)
    title = product or f"Dispositivo {device.vendor}:{device.device}"
    subtitle = vendor or "Vídeo"
    details = _filled([("Fabricante", vendor), ("Driver em uso", device.driver), ("Endereço PCI", device.slot)])
    if nvidia:
        title = nvidia.name or title
        subtitle = f"{nvidia.memory} de memória · driver {nvidia.driver}"
        details += _filled([("Temperatura agora", f"{nvidia.temperature} °C" if nvidia.temperature else ""),
                            ("Uso agora", nvidia.utilization)])
    elif device.class_code.startswith("0x0380"):
        subtitle = (vendor or "Vídeo") + " · integrada"
    return Row(title=title, subtitle=subtitle, icon="video-display-symbolic", details=details)


def gpu_section(pci: list[PciDevice], names: dict) -> Section:
    section = Section("gpu", "Placas de vídeo")
    nvidia = iter(_nvidia_gpus())
    for device in pci:
        if device.class_code.startswith("0x03"):
            card = next(nvidia, None) if device.driver == "nvidia" else None
            section.rows.append(_gpu_row(device, names, card))
    return section


def _drive_type(name: str, removable: bool, rotational: bool) -> str:
    if name.startswith("nvme"):
        return "SSD NVMe"
    if removable:
        return "Disco removível"
    return "Disco mecânico (HD)" if rotational else "SSD"


def _drive_row(name: str, folder: str, mounts: list[str]) -> Row | None:
    sectors = _read(f"{folder}/size")
    if not sectors.isdigit() or int(sectors) == 0:
        return None
    size = int(sectors) * 512
    removable = _read(f"{folder}/removable") == "1"
    kind = _drive_type(name, removable, _read(f"{folder}/queue/rotational") == "1")
    model = _read(f"{folder}/device/model") or _read(f"{folder}/device/name") or name
    details = _filled([
        ("Fabricante", _read(f"{folder}/device/vendor")),
        ("Capacidade", fmt_bytes(size)),
        ("Tipo", kind),
        ("Dispositivo", f"/dev/{name}"),
        ("Firmware", _read(f"{folder}/device/firmware_rev") or _read(f"{folder}/device/rev")),
        ("Número de série", _read(f"{folder}/device/serial")),
        ("Montado em", ", ".join(sorted(mounts))),
    ])
    return Row(title=model.strip() or name, subtitle=f"{fmt_bytes(size)} · {kind}",
               icon="drive-removable-media-symbolic" if removable else "drive-harddisk-symbolic",
               details=details)


def storage_section() -> Section:
    section = Section("disks", "Armazenamento")
    base = "/sys/block"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return section
    mounts: dict[str, list[str]] = {}
    for disk in sysinfo.disks():
        mounts.setdefault(sysinfo.block_device_name(disk.device), []).append(disk.mountpoint)
    for name in names:
        if name.startswith(("loop", "ram", "zram", "dm-", "md")):
            continue
        row = _drive_row(name, f"{base}/{name}", mounts.get(name, []))
        if row:
            section.rows.append(row)
    return section


def _link_speed(folder: str) -> int:
    raw = _read(f"{folder}/speed")
    return int(raw) if raw.lstrip("-").isdigit() and int(raw) > 0 else 0


def _network_row(name: str, folder: str, pci_by_slot: dict[str, PciDevice], names: dict) -> Row:
    wireless = os.path.isdir(f"{folder}/wireless") or os.path.exists(f"{folder}/phy80211")
    device = pci_by_slot.get(os.path.basename(os.path.realpath(f"{folder}/device")))
    vendor, product = names.get(device.ids, ("", "")) if device else ("", "")
    speed = _link_speed(folder)
    state = _read(f"{folder}/operstate")
    details = _filled([
        ("Fabricante", brand(vendor)),
        ("Interface", name),
        ("Tipo", "Sem fio (Wi-Fi)" if wireless else "Cabo (Ethernet)"),
        ("Driver", _driver_of(f"{folder}/device")),
        ("Endereço físico", _read(f"{folder}/address").upper()),
        ("Velocidade do enlace", f"{speed} Mb/s" if speed else ""),
    ])
    subtitle = _NETWORK_STATES.get(state, state) + (f" · {speed} Mb/s" if speed else "")
    return Row(title=product or name, subtitle=subtitle,
               icon="network-wireless-symbolic" if wireless else "network-wired-symbolic", details=details)


def network_section(pci: list[PciDevice], names: dict) -> Section:
    section = Section("network", "Rede")
    base = "/sys/class/net"
    try:
        interfaces = sorted(os.listdir(base))
    except OSError:
        return section
    pci_by_slot = {device.slot: device for device in pci}
    for name in interfaces:
        folder = f"{base}/{name}"
        if name != "lo" and os.path.exists(f"{folder}/device"):
            section.rows.append(_network_row(name, folder, pci_by_slot, names))
    return section


@dataclass
class Edid:
    vendor_code: str = ""
    product: str = ""
    year: int = 0
    width_cm: int = 0
    height_cm: int = 0
    name: str = ""
    serial: str = ""
    width: int = 0
    height: int = 0

    @property
    def inches(self) -> int:
        if not (self.width_cm and self.height_cm):
            return 0
        return round(math.hypot(self.width_cm, self.height_cm) / 2.54)


_EDID_HEADER = b"\x00\xff\xff\xff\xff\xff\xff\x00"
_EDID_DESCRIPTORS = (54, 72, 90, 108)
_EDID_MONITOR_NAME = 0xFC
_EDID_SERIAL = 0xFF


def _edid_vendor_code(data: bytes) -> str:
    packed = (data[8] << 8) | data[9]
    code = "".join(chr(((packed >> shift) & 0x1F) + ord("A") - 1) for shift in (10, 5, 0))
    return code if code.isalpha() else ""


def parse_edid(data: bytes) -> Edid | None:
    if len(data) < 128 or data[:8] != _EDID_HEADER:
        return None
    edid = Edid(vendor_code=_edid_vendor_code(data), product=f"{data[11]:02X}{data[10]:02X}",
                year=data[17] + 1990 if data[17] else 0, width_cm=data[21], height_cm=data[22])
    for start in _EDID_DESCRIPTORS:
        block = data[start:start + 18]
        if len(block) < 18:
            break
        if block[0:3] == b"\x00\x00\x00":
            text = block[5:18].split(b"\x0a")[0].decode("ascii", "replace").strip()
            if block[3] == _EDID_MONITOR_NAME:
                edid.name = text
            elif block[3] == _EDID_SERIAL:
                edid.serial = text
        elif not edid.width:
            edid.width = block[2] | ((block[4] & 0xF0) << 4)
            edid.height = block[5] | ((block[7] & 0xF0) << 4)
    return edid


def _display_row(connector: str, folder: str, pnp: dict[str, str]) -> Row:
    short_name = connector.split("-", 1)[1] if "-" in connector else connector
    kind = short_name.rsplit("-", 1)[0]
    kind_label = _CONNECTORS.get(kind, kind)
    edid = parse_edid(read_bytes(f"{folder}/edid")) or Edid()
    manufacturer = pnp.get(edid.vendor_code, "")
    if edid.name and manufacturer:
        title = f"{manufacturer} {edid.name}"
    else:
        title = edid.name or manufacturer or f"Monitor em {kind_label}"
    modes = _read(f"{folder}/modes").split()
    native = f"{edid.width}×{edid.height}" if edid.width and edid.height else (
        modes[0].replace("x", "×") if modes else "")
    inches = edid.inches
    details = _filled([
        ("Conector", f"{kind_label} ({short_name})"),
        ("Resolução nativa", native),
        ("Tamanho", f"{inches} polegadas · {edid.width_cm}×{edid.height_cm} cm" if inches else ""),
        ("Fabricante", manufacturer),
        ("Ano de fabricação", str(edid.year) if edid.year else ""),
        ("Modos aceitos", f"{len(modes)} resoluções" if len(modes) > 1 else ""),
    ])
    subtitle = " · ".join(p for p in (native, f'{inches}"' if inches else "", kind_label) if p)
    return Row(title=title, subtitle=subtitle, icon="video-display-symbolic", details=details)


def display_section(pnp: dict[str, str]) -> Section:
    section = Section("displays", "Monitores")
    base = "/sys/class/drm"
    try:
        connectors = sorted(os.listdir(base))
    except OSError:
        return section
    for connector in connectors:
        folder = f"{base}/{connector}"
        if os.path.isfile(f"{folder}/status") and _read(f"{folder}/status") == "connected":
            section.rows.append(_display_row(connector, folder, pnp))
    if not section.rows:
        section.rows.append(Row(title="Nenhum monitor detectado",
                                subtitle="A sessão pode estar sem acesso ao vídeo",
                                icon="video-display-symbolic"))
    return section


def audio_section() -> Section:
    section = Section("audio", "Áudio")
    for line in _read("/proc/asound/cards").splitlines():
        card = re.match(r"\s*(\d+)\s+\[([^\]]+)\]:\s*(\S+)\s*-\s*(.+)", line)
        if card:
            number, _id, driver, name = card.groups()
            section.rows.append(Row(title=name.strip(), subtitle=f"Placa {number} · {driver}",
                                    icon="audio-card-symbolic",
                                    details=[("Driver", driver), ("Índice", number)]))
    if not section.rows:
        section.rows.append(Row(title="Nenhuma placa de som encontrada", icon="audio-card-symbolic"))
    return section


def _usb_row(port: str, folder: str) -> Row | None:
    product = _read(f"{folder}/product")
    manufacturer = _read(f"{folder}/manufacturer")
    vendor_id = _read(f"{folder}/idVendor")
    if vendor_id.lower() == _USB_ROOT_HUB_VENDOR or not (product or manufacturer):
        return None
    if manufacturer == product:
        manufacturer = ""
    is_hub = _read(f"{folder}/bDeviceClass") == _USB_HUB_CLASS
    if is_hub:
        product = product or "Hub USB"
    speed = _read(f"{folder}/speed")
    speed_text = f"{speed} Mb/s" if speed else ""
    subtitle = " · ".join(x for x in (brand(manufacturer) if product else "", "Hub USB" if is_hub else "",
                                      speed_text) if x)
    return Row(
        title=product or manufacturer, subtitle=subtitle or "USB", icon="drive-removable-media-symbolic",
        details=_filled([
            ("Fabricante", manufacturer),
            ("Identificação", f"{vendor_id}:{_read(f'{folder}/idProduct')}"),
            ("Velocidade", speed_text),
            ("Porta", port),
        ]))


def usb_section() -> Section:
    section = Section("usb", "Dispositivos USB")
    base = "/sys/bus/usb/devices"
    try:
        ports = sorted(os.listdir(base))
    except OSError:
        return section
    for port in ports:
        row = None if ":" in port else _usb_row(port, f"{base}/{port}")
        if row:
            section.rows.append(row)
    if not section.rows:
        section.rows.append(Row(title="Nenhum dispositivo USB conectado", icon="drive-removable-media-symbolic"))
    return section


def system_section() -> Section:
    section = Section("system", "Sistema")
    section.rows.append(Row(
        title=sysinfo.distro(), subtitle="Sistema operacional", icon="emblem-system-symbolic",
        details=[("Núcleo", f"Linux {sysinfo.kernel()}"),
                 ("Ambiente", sysinfo.desktop()),
                 ("Nome da máquina", sysinfo.hostname()),
                 ("Ligado há", fmt_duration(sysinfo.uptime_seconds()))]))
    return section


def collect(memory_modules: list[dict] | None = None) -> list[Section]:
    pci = _pci_devices()
    names = _lookup_pci_names({device.ids for device in pci})
    return [
        machine_section(),
        cpu_section(),
        memory_section(memory_modules),
        gpu_section(pci, names),
        storage_section(),
        display_section(_pnp_vendors()),
        network_section(pci, names),
        audio_section(),
        usb_section(),
        system_section(),
    ]
