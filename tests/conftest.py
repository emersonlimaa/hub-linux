import os
import shutil
import tempfile
from pathlib import Path

import pytest

TEST_ROOT = Path(tempfile.mkdtemp(prefix="mylinux-tests-"))
TEST_DIRS = {
    "HOME": "home",
    "XDG_CONFIG_HOME": "config",
    "XDG_CACHE_HOME": "cache",
    "XDG_DATA_HOME": "data",
    "XDG_STATE_HOME": "state",
    "XDG_RUNTIME_DIR": "runtime",
}


def _real_home_entries_removed(path_list: str, real_home: str) -> str:
    return os.pathsep.join(entry for entry in path_list.split(os.pathsep)
                           if entry and not (entry == real_home or entry.startswith(real_home + os.sep)))


def _isolate_user_dirs() -> None:
    real_home = os.path.expanduser("~")
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    wayland = os.environ.get("WAYLAND_DISPLAY")
    if runtime and wayland and not wayland.startswith("/"):
        os.environ["WAYLAND_DISPLAY"] = os.path.join(runtime, wayland)
    for variable, folder in TEST_DIRS.items():
        target = TEST_ROOT / folder
        target.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.environ[variable] = str(target)
    os.environ.pop("CLAUDE_CONFIG_DIR", None)
    os.environ["MYLINUX_TEST_ROOT"] = str(TEST_ROOT)
    os.environ["GSETTINGS_BACKEND"] = "memory"
    os.environ["PATH"] = _real_home_entries_removed(os.environ.get("PATH", ""), real_home)


_isolate_user_dirs()


def pytest_unconfigure(config):
    shutil.rmtree(TEST_ROOT, ignore_errors=True)


@pytest.fixture(autouse=True)
def no_real_power(monkeypatch):
    from mylinux import power

    def refuse():
        raise AssertionError("a test tried to reach the real GNOME session (it would shut the PC down)")

    monkeypatch.setattr(power, "session_bus", refuse)


@pytest.fixture(autouse=True)
def no_real_ollama(monkeypatch, tmp_path_factory):
    from mylinux.ask import local_ai

    path = tmp_path_factory.mktemp("local-ai") / "local_ai.json"
    monkeypatch.setattr(local_ai, "SETTINGS_FILE", path)
    local_ai.Settings(on=False).save(path)

    def refuse(*_args, **_kwargs):
        raise AssertionError("a test tried to reach the real Ollama")

    monkeypatch.setattr(local_ai, "_request", refuse)
    monkeypatch.setattr(local_ai, "start_ollama", refuse)


@pytest.fixture(autouse=True)
def no_alexa_bridge_devices(monkeypatch):
    from mylinux.smarthome.providers import alexa

    monkeypatch.setattr(alexa, "bridge_device_names", lambda: set())
