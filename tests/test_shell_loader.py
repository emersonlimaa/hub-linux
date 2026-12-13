import json
import re
import shutil

import pytest

from mylinux import shell

ROOT_ENTRIES = {"metadata.json", "extension.js", shell.SCHEMAS_DIR, shell.CODE_DIR}


@pytest.fixture
def source(tmp_path, monkeypatch):
    copy = tmp_path / "source"
    shutil.copytree(shell.SOURCE, copy, ignore=shutil.ignore_patterns("__pycache__", "*.compiled"))
    monkeypatch.setattr(shell, "SOURCE", copy)
    return copy


def _current(target):
    return json.loads((target / shell.CODE_DIR / shell.CURRENT).read_text())


def _code_folders(target):
    return {p.name for p in (target / shell.CODE_DIR).iterdir() if p.is_dir()}


def _change_code(source):
    bar = source / "bar.js"
    bar.write_text(f"{bar.read_text()}\n")


def test_root_holds_only_the_loader_and_the_code_goes_to_a_versioned_folder(source, tmp_path):
    target = tmp_path / "mylinux@emersonlimaa.github.io"
    target.mkdir()
    folder = shell.install_files(target)

    assert {p.name for p in target.iterdir()} == ROOT_ENTRIES
    assert (target / "extension.js").read_text() == (source / "extension.js").read_text()
    assert (target / shell.SCHEMAS_DIR / "gschemas.compiled").is_file()
    code = target / shell.CODE_DIR / folder
    for name in ("main.js", "stylesheet.css", "types.js", "desk/glass.js", "bar/smarthome.js",
                 "icons/smarthome-ac-symbolic.svg"):
        assert (code / name).is_file(), name
    assert (code / shell.SCHEMAS_DIR / "gschemas.compiled").is_file()
    assert _current(target) == {"folder": folder, "version": shell.packaged_version()}
    assert folder.startswith(f"{shell.packaged_version()}-")


def test_same_content_keeps_the_folder_and_new_code_gets_a_new_one(source, tmp_path):
    target = tmp_path / "ext"
    target.mkdir()
    first = shell.install_files(target)
    assert shell.install_files(target) == first

    _change_code(source)
    second = shell.install_files(target)
    assert second != first
    assert _current(target)["folder"] == second
    assert _code_folders(target) == {first, second}

    _change_code(source)
    third = shell.install_files(target)
    assert _code_folders(target) == {second, third}

    _change_code(source)
    fourth = shell.install_files(target, keep={second})
    assert _code_folders(target) == {second, third, fourth}


def test_reload_rewrites_current_with_the_same_folder(source, tmp_path, monkeypatch):
    target = tmp_path / "ext"
    target.mkdir()
    folder = shell.install_files(target)
    monkeypatch.setattr(shell, "TARGET", target)
    shell.reload()
    current = _current(target)
    assert current["folder"] == folder and "request" in current


def test_installed_code_reads_current(source, tmp_path, monkeypatch):
    target = tmp_path / "ext"
    monkeypatch.setattr(shell, "TARGET", target)
    assert shell.installed_code() is None
    target.mkdir()
    folder = shell.install_files(target)
    assert shell.installed_code() == folder


@pytest.mark.parametrize(
    ("info", "installed", "expected"),
    [
        ({}, None, shell.MISSING),
        ({}, 14, shell.NEEDS_RELOGIN),
        ({"state": 1.0, "version": 13.0}, 14, shell.NEEDS_RELOGIN),
        ({"state": 2.0, "version": 14.0, "mylinux-loader": 1.0}, 14, shell.DISABLED),
        ({"state": 1.0, "version": 14.0, "mylinux-loader": 1.0, "mylinux-code": "14-a"}, 14, shell.ACTIVE),
        ({"state": 1.0, "version": 13.0, "mylinux-loader": 1.0, "mylinux-code": "13-a"}, 14, shell.RELOADING),
        ({"state": 1.0, "version": 13.0, "mylinux-loader": 1.0, "mylinux-code": "13-a",
          "mylinux-error": "14-x: falhou"}, 14, shell.FAILED),
        ({"state": 1.0, "version": 14.0, "mylinux-loader": 1.0}, 14, shell.RELOADING),
        ({"state": 1.0, "version": 14.0, "mylinux-loader": 1.0, "mylinux-error": "14-x: falhou"}, 14, shell.FAILED),
    ],
)
def test_state(info, installed, expected):
    assert shell.state_from(info, installed, 14, 1) == expected


def test_same_version_with_other_content_compares_the_folder():
    info = {"state": 1.0, "version": 14.0, "mylinux-loader": 1.0, "mylinux-code": "14-a"}
    assert shell.state_from(info, 14, 14, 1, code="14-a") == shell.ACTIVE
    assert shell.state_from(info, 14, 14, 1, code="14-b") == shell.RELOADING
    failed_b = {**info, "mylinux-error": "14-b: falhou", "mylinux-error-folder": "14-b"}
    assert shell.state_from(failed_b, 14, 14, 1, code="14-b") == shell.FAILED
    assert shell.state_from(failed_b, 14, 14, 1, code="14-c") == shell.RELOADING


def test_new_loader_needs_relogin():
    info = {"state": 1.0, "version": 14.0, "mylinux-loader": 1.0, "mylinux-code": "14-a"}
    assert shell.state_from(info, 14, 14, 2) == shell.NEEDS_RELOGIN


def test_loader_version_matches_the_metadata():
    js = (shell.SOURCE / "extension.js").read_text()
    assert int(re.search(r"export const LOADER_VERSION = (\d+);", js).group(1)) == shell.packaged_loader() >= 1


def test_loader_and_python_agree_on_file_and_metadata_names():
    js = (shell.SOURCE / "extension.js").read_text()
    for name in (shell.CODE_DIR, shell.CURRENT, shell.ENTRY_POINT, shell.LOADER_KEY, shell.RUNNING_CODE_KEY,
                 shell.ERROR_KEY, shell.ERROR_FOLDER_KEY):
        assert f"'{name}'" in js, name


def test_every_gobject_class_has_a_per_version_type_name():
    unnamed = []
    for path in sorted(shell.SOURCE.rglob("*.js")):
        text = path.read_text()
        for found in re.finditer(r"registerClass\(", text):
            if not text[found.end():found.end() + 40].lstrip().startswith("{GTypeName: typeName("):
                unnamed.append(f"{path.relative_to(shell.SOURCE)}:{text[:found.start()].count(chr(10)) + 1}")
    assert not unnamed, unnamed

