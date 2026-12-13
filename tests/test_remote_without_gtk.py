import os
import subprocess
import sys
from pathlib import Path

CODE = """
import sys
from mylinux.remote.api import Api
api = Api()
api.state()
api.today()
api.smarthome_kinds()
api.smarthome_providers()
assert "gi.repository.Gtk" not in sys.modules, "a API carregou o GTK"
"""


def test_state_today_and_smarthome_connections_do_not_load_gtk(tmp_path):
    src = Path(__file__).resolve().parents[1] / "src"
    env = {
        **os.environ,
        "HOME": str(tmp_path),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "PYTHONPATH": str(src) + os.pathsep + os.environ.get("PYTHONPATH", ""),
    }
    result = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-2000:]
