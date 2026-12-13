import importlib
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from xml.etree import ElementTree

import pytest

from mylinux.monitor.resources import util
from mylinux.monitor.resources.core import cleanup, hardware, helper, packages, privileged, scanner, sysinfo

ROOT = Path(__file__).resolve().parent.parent
DMIDECODE_SAMPLE = """\
Handle 0x0040, DMI type 17, 92 bytes
Memory Device
\tSize: 16384 MB
\tLocator: DIMM A1
\tBank Locator: BANK 0
\tType: DDR5
\tSpeed: 5600 MT/s
\tConfigured Memory Speed: 4800 MT/s
\tManufacturer: Kingston
\tPart Number: KF556C40-16
\tSerial Number: Unknown

Handle 0x0041, DMI type 17, 92 bytes
Memory Device
\tSize: No Module Installed
\tLocator: DIMM A2

Handle 0x0042, DMI type 17, 92 bytes
Memory Device
\tSize: 8 GB
\tLocator: DIMM B1
\tSpeed: 3200 MT/s
"""


def _ui(name: str):
    gi = pytest.importorskip("gi")
    try:
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
    except ValueError:
        pytest.skip("GTK 4 / libadwaita não instalados")
    return importlib.import_module(f"mylinux.monitor.resources.ui.{name}")


def _edid(name: str = "", serial: str = "", width: int = 2560, height: int = 1440) -> bytes:
    data = bytearray(128)
    data[0:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    data[8], data[9] = 0x10, 0xAC
    data[10], data[11] = 0x34, 0x12
    data[17] = 30
    data[21], data[22] = 60, 34
    timing = bytearray(18)
    timing[0] = 0x01
    timing[2], timing[4] = width & 0xFF, (width >> 8) << 4
    timing[5], timing[7] = height & 0xFF, (height >> 8) << 4
    data[54:72] = timing
    for start, kind, text in ((72, 0xFC, name), (90, 0xFF, serial)):
        if text:
            block = bytearray(18)
            block[3] = kind
            payload = (text.encode() + b"\x0a").ljust(13, b" ")
            block[5:18] = payload[:13]
            data[start:start + 18] = block
    return bytes(data)


def _write(path, size: int = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(os.urandom(size))


def test_reads_this_pc():
    memory = sysinfo.memory()
    assert memory.total > 0 and 0 <= memory.frac <= 1
    sample = sysinfo.CpuMonitor().sample()
    assert 0 <= sample.total <= 1 and len(sample.per_core) >= 1
    root_on_a_device = any(mount.mountpoint == "/" and mount.device.startswith("/dev/") for mount in sysinfo.mounts())
    assert sysinfo.root_disk() is not None or not root_on_a_device
    assert all(mount.mountpoint.startswith("/") for mount in sysinfo.mounts())


def test_formats_numbers_in_portuguese():
    assert util.fmt_bytes(1536) == "1,5 KB"
    assert util.fmt_bytes(0) == "0 B"
    assert util.fmt_bytes(150 * 1024 ** 3) == "150 GB"
    assert util.fmt_pct(0.256) == "26%"
    assert util.fmt_pct(0.2567, 1) == "25,7%"
    assert util.fmt_int(1234567) == "1.234.567"
    assert util.fmt_duration(90061) == "1d 1h 1min"
    assert util.fmt_duration(61) == "1min 1s"
    assert util.fmt_elapsed(0.25) == "250 ms"
    assert util.fmt_elapsed(2.5) == "2,5 s"


def test_shortens_paths_from_home():
    home = os.path.expanduser("~")
    assert util.shorten_path(home) == "Pasta pessoal"
    assert util.shorten_path(f"{home}/a") == "~/a"
    assert util.shorten_path("/a/b/c/d/e", keep=2) == "…/d/e"


def test_block_device_name_drops_the_partition():
    assert sysinfo.block_device_name("/dev/sda1") == "sda"
    assert sysinfo.block_device_name("/dev/sdp1") == "sdp"
    assert sysinfo.block_device_name("/dev/nvme0n1p2") == "nvme0n1"
    assert sysinfo.block_device_name("/dev/mmcblk0p1") == "mmcblk0"


def test_brand_shortens_company_names():
    assert hardware.brand("Micro-Star International Co., Ltd.") == "MSI"
    assert hardware.brand("Acme Widgets Inc.") == "Acme Widgets"
    assert hardware.brand("  Framework  ") == "Framework"


def test_reads_memory_modules_from_dmidecode():
    modules = hardware.parse_dmidecode_memory(DMIDECODE_SAMPLE)
    assert [m["slot"] for m in modules] == ["DIMM A1", "DIMM B1"]
    first, second = modules
    assert first["size"] == "16 GB" and first["speed"] == "4800 MT/s" and first["bank"] == "BANK 0"
    assert first["manufacturer"] == "Kingston" and first["model"] == "KF556C40-16"
    assert "serial" not in first
    assert second["speed"] == "3200 MT/s"


def test_memory_section_asks_for_modules_until_they_are_read():
    assert hardware.memory_section(None).note == hardware.MODULES_NEED_ROOT
    assert hardware.memory_section([]).note == hardware.MODULES_UNREADABLE
    section = hardware.memory_section(hardware.parse_dmidecode_memory(DMIDECODE_SAMPLE))
    assert section.note == ""
    assert [row.title for row in section.rows[1:]] == ["DIMM A1 · 16 GB", "DIMM B1 · 8 GB"]
    assert ("Fabricante", "Kingston") in section.rows[1].details


def test_parses_edid():
    edid = hardware.parse_edid(_edid(name="U2724D", serial="ABC123"))
    assert edid.vendor_code == "DEL"
    assert edid.product == "1234"
    assert edid.year == 2020
    assert (edid.width, edid.height) == (2560, 1440)
    assert (edid.name, edid.serial) == ("U2724D", "ABC123")
    assert edid.inches == 27
    assert hardware.parse_edid(b"not an edid") is None


def test_collects_every_hardware_section():
    keys = [section.key for section in hardware.collect([])]
    assert keys == ["machine", "cpu", "memory", "gpu", "disks", "displays", "network", "audio", "usb", "system"]


def test_reads_apt_simulation():
    simulation = "Reading package lists...\nRemv foo [1.0]\nPurg libfoo:amd64 [1.0]\nInst bar\n"
    assert packages.apt_removals(simulation) == ["foo", "libfoo"]


def test_removal_ignores_leftovers_that_were_already_there():
    removals = ["app", "libapp", "old-firmware"]
    assert packages.only_this_removal(removals, ["app:amd64"], {"old-firmware", "app"}) == ["app", "libapp"]


def test_protected_packages():
    assert packages.is_protected_apt("systemd-timesyncd")
    assert packages.is_protected_apt("libc6:amd64")
    assert not packages.is_protected_apt("vlc")
    assert packages.is_protected_snap("core22")
    assert not packages.is_protected_snap("firefox")
    app = packages.App(ident="tool", kind=packages.APT, name="tool", priority="required")
    assert app.protected


def test_parses_flatpak_sizes():
    assert packages.parse_size("1,5 GB") == 1_500_000_000
    assert packages.parse_size("1.024,5 kB") == 1_024_500
    assert packages.parse_size("12 MiB") == 12 * 1024 ** 2
    assert packages.parse_size("?") == 0


def test_removal_plan_counts_extra_packages():
    plan = packages.RemovalPlan(targets=[packages.App(ident="app:amd64", kind=packages.APT, name="app")],
                                removed=[("app", 10), ("libapp", 5)])
    assert plan.extra_count == 1


@pytest.fixture
def tree(tmp_path):
    root = tmp_path / "data"
    _write(root / "film.mkv", 20_000)
    _write(root / "notes.pdf", 5_000)
    _write(root / "photo.JPG", 5_000)
    _write(root / "loose.py", 3_000)
    _write(root / "mystery.bin2", 1_000)
    _write(root / "project" / "pyproject.toml", 100)
    _write(root / "project" / "src" / "main.py", 2_000)
    _write(root / "project" / "build" / "out.o", 7_000)
    _write(root / "web" / "node_modules" / "lib.js", 9_000)
    _write(root / ".config" / "app" / "settings.ini.bak", 4_000)
    os.link(root / "film.mkv", root / "film-link.mkv")
    return root


def _category_files(result: scanner.ScanResult) -> dict[str, int]:
    return {key: total.files for key, total in result.categories.items() if total.files}


def test_scanner_sorts_files_into_categories(tree):
    result = scanner.scan(str(tree))
    assert _category_files(result) == {
        scanner.VIDEOS: 1, scanner.DOCUMENTS: 1, scanner.IMAGES: 1, scanner.CODE: 1, scanner.OTHERS: 1,
        scanner.PROJECTS: 2, scanner.CACHE: 2, scanner.APPDATA: 1,
    }
    assert result.files == 10
    assert result.size == sum(total.size for total in result.categories.values())
    assert result.dir_sizes[str(tree)] == result.size
    assert not result.partial and result.errors == 0
    assert result.ordered_categories()[0].key == scanner.VIDEOS


def test_scanner_walks_in_parallel_like_in_one_thread(tree):
    serial = scanner.Scanner(str(tree))
    serial.workers = 1
    parallel = scanner.scan(str(tree))
    assert _category_files(serial.run()) == _category_files(parallel)


def test_scanner_reports_progress_and_stops_when_cancelled(tree):
    seen = []
    result = scanner.scan(str(tree), progress=lambda files, size, path: seen.append((files, size, path)))
    assert seen[-1] == (result.files, result.size, str(tree))
    cancel = threading.Event()
    cancel.set()
    assert scanner.scan(str(tree), cancel=cancel).partial


def test_scan_result_survives_json(tree):
    result = scanner.scan(str(tree))
    copy = scanner.ScanResult.from_json(result.to_json())
    assert (copy.root, copy.size, copy.files, copy.dirs) == (result.root, result.size, result.files, result.dirs)
    assert _category_files(copy) == _category_files(result)


def test_missing_folder_is_a_partial_scan(tmp_path):
    result = scanner.scan(str(tmp_path / "missing"))
    assert result.partial and result.errors == 1


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(cleanup, "HOME", str(tmp_path))
    return tmp_path


def test_folders_with_work_are_kept(home):
    _write(home / ".cache" / "claude-tmp" / "session" / "notes.md")
    _write(home / ".cache" / "checkout" / ".git" / "HEAD")
    _write(home / ".cache" / "parent" / "repo" / ".git" / "HEAD")
    _write(home / ".cache" / "browser" / "blob")
    assert cleanup.holds_work(str(home / ".cache" / "claude-tmp"))
    assert cleanup.holds_work(str(home / ".cache" / "checkout"))
    assert cleanup.holds_work(str(home / ".cache" / "parent"))
    assert not cleanup.holds_work(str(home / ".cache" / "browser"))


def test_only_cache_folders_in_home_are_safe(home, tmp_path_factory):
    (home / ".cache" / "browser").mkdir(parents=True)
    (home / "Documents").mkdir()
    (home / "project" / "node_modules").mkdir(parents=True)
    os.symlink(home / ".cache" / "browser", home / ".cache" / "link")
    assert cleanup.is_safe_cache_path(str(home / ".cache" / "browser")) == (True, "")
    assert cleanup.is_safe_cache_path(str(home / "project" / "node_modules")) == (True, "")
    assert not cleanup.is_safe_cache_path(str(home / "Documents"))[0]
    assert not cleanup.is_safe_cache_path(str(home))[0]
    assert not cleanup.is_safe_cache_path(str(home / ".cache" / "link"))[0]
    assert not cleanup.is_safe_cache_path(str(tmp_path_factory.mktemp("elsewhere")))[0]


def test_clear_paths_empties_caches_but_keeps_work(home):
    cache = home / ".cache" / "browser"
    _write(cache / "a" / "blob", 50_000)
    _write(cache / "b", 50_000)
    _write(cache / "projects" / "repo" / ".git" / "HEAD", 10)
    _write(home / ".cache" / "checkout" / ".git" / "HEAD", 10)
    targets = [cache, home / ".cache" / "checkout", home / ".cache" / "claude-tmp", home / "Documents"]
    freed, errors = cleanup.clear_paths([str(path) for path in targets])
    assert freed >= 100_000
    assert sorted(p.name for p in cache.iterdir()) == ["projects"]
    assert (home / ".cache" / "checkout" / ".git" / "HEAD").exists()
    assert [e.split(":")[0] for e in errors] == ["browser", "checkout", "claude-tmp", "Documents"]


def test_discovery_finds_trash_and_finishes(home, monkeypatch):
    _write(home / ".local" / "share" / "Trash" / "files" / "old.txt", 10_000)
    monkeypatch.setattr(cleanup, "FINDERS", (cleanup._trash_item, cleanup._cache_items, lambda: 1 / 0))
    found, done = [], threading.Event()
    cleanup.discover_async(found.append, done.set)
    assert done.wait(10)
    assert [item.key for item in found] == ["trash"]
    assert found[0].paths == [str(home / ".local" / "share" / "Trash" / "files")]


def _fake_helper(monkeypatch, script: str, code: int = 0) -> None:
    program = f"import sys\n{script}\nsys.exit({code})"
    monkeypatch.setattr(privileged, "helper_command", lambda args: [sys.executable, "-c", program, *args])


def _run_operation(args: list[str]) -> tuple[privileged.OperationResult, list]:
    events, done = [], threading.Event()
    result = []
    operation = privileged.Operation(
        args,
        on_status=lambda text: events.append(("status", text)),
        on_progress=lambda value: events.append(("progress", value)),
        on_result=lambda text: events.append(("result", text)),
        on_done=lambda outcome: (result.append(outcome), done.set()),
    )
    operation.start()
    assert done.wait(10)
    return result[0], events


def test_operation_reads_the_helper_protocol(monkeypatch):
    _fake_helper(monkeypatch, "print('S|Lendo…'); print('P|0.5'); print('P|x'); print('R|{\"a\": 1}'); print('F|0')")
    result, events = _run_operation(["memory-modules"])
    assert result.ok
    assert events == [("status", "Lendo…"), ("progress", 0.5), ("result", '{"a": 1}')]


def test_operation_reports_errors_and_refused_authorization(monkeypatch):
    _fake_helper(monkeypatch, "print('E|Nada a remover.'); print('F|1')", code=1)
    result, _events = _run_operation(["remove-apt", "x"])
    assert not result.ok and result.error == "Nada a remover." and not result.cancelled
    _fake_helper(monkeypatch, "pass", code=126)
    result, _events = _run_operation(["remove-apt", "x"])
    assert result.cancelled and not result.ok
    _fake_helper(monkeypatch, "pass", code=3)
    result, _events = _run_operation(["trim-ssd"])
    assert result.code == 3 and result.error == "A operação não foi concluída."


def test_helper_runs_the_installed_copy_through_pkexec_unless_root(monkeypatch):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert privileged.helper_command(["scan", "/"]) == ["pkexec", "/usr/local/libexec/mylinux/monitor-helper",
                                                        "scan", "/"]
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    assert privileged.helper_command(["scan", "/"]) == ["/usr/local/libexec/mylinux/monitor-helper", "scan", "/"]


def _install_layout(folder: Path) -> Path:
    package = Path(privileged.__file__).resolve().parents[3]
    library = folder / privileged.HELPER_LIBRARY / "mylinux"
    core = library / "monitor" / "resources" / "core"
    core.mkdir(parents=True)
    shutil.copy(package / "__init__.py", library)
    shutil.copy(package / "monitor" / "__init__.py", library / "monitor")
    for name in ("__init__.py", "util.py"):
        shutil.copy(package / "monitor" / "resources" / name, library / "monitor" / "resources")
    for module in (package / "monitor" / "resources" / "core").glob("*.py"):
        if module.name != "helper.py":
            shutil.copy(module, core)
    helper_copy = folder / privileged.HELPER.name
    shutil.copy(helper.__file__, helper_copy)
    helper_copy.chmod(0o755)
    for path in (folder, *folder.rglob("*")):
        path.chmod(0o755 if path.is_dir() or path == helper_copy else 0o644)
    return helper_copy


def test_installed_helper_needs_every_file_owned_and_locked(tmp_path):
    folder = tmp_path / "mylinux"
    _install_layout(folder)
    assert privileged.helper_installed(folder, owner=os.getuid())
    assert not privileged.helper_installed(folder)
    module = folder / privileged.HELPER_LIBRARY / "mylinux" / "monitor" / "resources" / "util.py"
    module.chmod(0o664)
    assert not privileged.helper_installed(folder, owner=os.getuid())
    module.chmod(0o644)
    (folder / privileged.HELPER_LIBRARY / "extra.py").symlink_to(module)
    assert not privileged.helper_installed(folder, owner=os.getuid())


def test_missing_or_partial_helper_is_not_installed(tmp_path):
    assert not privileged.helper_installed(tmp_path / "nothing", owner=os.getuid())
    folder = tmp_path / "mylinux"
    _install_layout(folder)
    shutil.rmtree(folder / privileged.HELPER_LIBRARY)
    assert not privileged.helper_installed(folder, owner=os.getuid())


def test_installed_layout_runs_on_its_own_library(tmp_path):
    helper_copy = _install_layout(tmp_path / "mylinux")
    proc = subprocess.run([sys.executable, "-I", str(helper_copy), "format-disk"], capture_output=True, text=True,
                          timeout=60, cwd=tmp_path)
    assert proc.stdout.splitlines() == ["E|Operação desconhecida.", "F|1"]


def test_polkit_action_points_at_the_installed_helper():
    policy = ROOT / "data" / "polkit" / "io.github.emersonlimaa.mylinux.monitor.policy"
    action = ElementTree.parse(policy).getroot().find("action")
    exec_path = action.find("annotate[@key='org.freedesktop.policykit.exec.path']").text
    assert action.get("id") == "io.github.emersonlimaa.mylinux.monitor"
    assert exec_path == str(privileged.HELPER)
    assert action.find("defaults/allow_active").text == "auth_admin_keep"


@pytest.mark.skipif(os.geteuid() == 0, reason="como root o script instalaria de verdade")
def test_install_script_refuses_to_run_without_root():
    proc = subprocess.run(["bash", str(ROOT / "tools" / "install-helper.sh")], capture_output=True, text=True,
                          timeout=30)
    assert proc.returncode == 1 and "sudo" in proc.stderr


def _helper(*args: str) -> tuple[int, list[str]]:
    proc = subprocess.run([sys.executable, "-I", helper.__file__, *args], capture_output=True, text=True,
                          timeout=60)
    return proc.returncode, proc.stdout.splitlines()


def test_helper_script_refuses_unknown_and_unsafe_requests():
    assert _helper() == (1, ["E|Operação não informada.", "F|1"])
    assert _helper("format-disk") == (1, ["E|Operação desconhecida.", "F|1"])
    assert _helper("clean-folders", "/etc") == (1, ["E|Caminho fora das pastas de cache permitidas.", "F|1"])
    assert _helper("remove-snap", "Bad Name") == (1, ["E|Nome de snap inválido.", "F|1"])
    assert _helper("remove-flatpak") == (1, ["E|Identificador de Flatpak inválido.", "F|1"])


@pytest.mark.skipif(os.geteuid() == 0, reason="sem root o ajudante só simula")
def test_helper_script_scans_a_folder(tree):
    code, lines = _helper("scan", str(tree))
    assert code == 0 and lines[-1] == "F|0"
    payload = next(line[2:] for line in lines if line.startswith("R|"))
    assert scanner.ScanResult.from_json(payload).files == 10


def test_helper_accepts_only_cache_folders():
    assert helper.is_cleanable_folder("/var/crash")
    assert helper.is_cleanable_folder("/var/cache/apt/archives")
    assert not helper.is_cleanable_folder("/var/cachet")
    assert not helper.is_cleanable_folder("/var/lib")


def test_apt_reporter_translates_apt_output(capsys):
    reporter = helper.AptReporter(expected_steps=2)
    for line in ("pmstatus:vlc:50.0:Removing vlc (amd64)", "Removing libvlc (3.0)", "E: Could not lock",
                 "Reading state information..."):
        reporter(line)
    assert capsys.readouterr().out.splitlines() == [
        "P|0.5000", "S|Removendo vlc…", "P|0.5000", "S|Removendo libvlc…", "E|Could not lock",
    ]


def test_helper_dry_run_never_touches_the_system(capsys):
    code = helper.Helper(dry_run=True).clean_journal([])
    assert code == 0
    assert capsys.readouterr().out.splitlines() == ["S|Compactando registros do sistema…", "P|-1.0000", "P|1.0000"]


def test_apps_tab_labels_and_order():
    apps = _ui("apps")
    snap = packages.App(ident="vlc", kind=packages.SNAP, name="VLC", size=10)
    base = packages.App(ident="core22", kind=packages.SNAP, name="core22", is_system=True, size=50)
    deb = packages.App(ident="gimp", kind=packages.APT, name="GIMP", size=10)
    assert apps.kind_tag(snap) == "Snap"
    assert apps.kind_tag(base) == "Base do sistema"
    assert apps.kind_tag(deb) == ""
    assert apps.compare_apps(base, snap, apps.SORT_BY_SIZE) == -1
    assert apps.compare_apps(deb, snap, apps.SORT_BY_SIZE) == -1
    assert apps.compare_apps(base, snap, apps.SORT_BY_NAME) == -1
    inventory = packages.Inventory(apps=[snap], packages=[deb], snaps=[snap, base])
    assert [mode.select(inventory) for mode in apps.MODES] == [[snap], [deb], [snap, base], [], [base]]


def test_hardware_tab_copies_everything_as_text():
    page = _ui("hardware")
    sections = [hardware.Section("machine", "Computador", [hardware.Row("PC", "Torre", details=[("A", "1")])]),
                hardware.Section("gpu", "Placas de vídeo", [hardware.Row("iGPU"), hardware.Row("RTX")])]
    expected = "== Computador ==\n- PC (Torre)\n    A: 1\n\n== Placas de vídeo ==\n- iGPU\n- RTX"
    assert page.full_text(sections) == expected
    assert page._summary(sections) == ("PC", "RTX")


def test_cleanup_counts_marked_items_in_portuguese():
    from mylinux.monitor.resources.ui.cleanup import selected_text

    assert selected_text(0, 0) == "nada marcado"
    assert selected_text(1, 590 * 1024 * 1024) == "1 item marcado · cerca de 590 MB"
    assert selected_text(3, 2048) == "3 itens marcados · cerca de 2,0 KB"
