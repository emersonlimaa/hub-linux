import os
from pathlib import Path

ISOLATED = ("HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR")


def _root() -> Path:
    return Path(os.environ["MYLINUX_TEST_ROOT"])


def test_user_folders_point_into_the_test_root():
    from mylinux import paths

    for folder in (paths.CONFIG_DIR, paths.DATA_DIR, paths.CACHE_DIR, Path.home()):
        assert folder.is_relative_to(_root()), folder
    for variable in ISOLATED:
        assert Path(os.environ[variable]).is_relative_to(_root()), variable
    assert "CLAUDE_CONFIG_DIR" not in os.environ
    assert os.environ["GSETTINGS_BACKEND"] == "memory"


def test_window_settings_and_service_unit_stay_in_the_test_root():
    from mylinux import service
    from mylinux.design import prefs

    assert prefs.FILE.is_relative_to(_root())
    assert service.UNIT_DIR.is_relative_to(_root())
