from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

from mylinux.smarthome.providers.base import BRIGHTNESS, COLOR, TURN_OFF, TURN_ON, WHITE

log = logging.getLogger("mylinux")

AMBER = "#fb8c00"
RETRY_S = 60
MAX_DEVICES = 12


def config_path() -> Path:
    from mylinux.paths import CONFIG_DIR

    return CONFIG_DIR / "claude-alerts.json"


def saved_path() -> Path:
    from mylinux.paths import CACHE_DIR

    return CACHE_DIR / "claude-light-before.json"


def error_path() -> Path:
    from mylinux.paths import CACHE_DIR

    return CACHE_DIR / "claude-light-error.json"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name("." + path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(temp, 0o600)
    os.replace(temp, path)


def last_error(path: Path | None = None) -> str | None:
    data = _read(path or error_path())
    return str(data["error"])[:200] if data.get("error") else None


def settings(path: Path | None = None) -> dict:
    light = _read(path or config_path()).get("light")
    light = light if isinstance(light, dict) else {}
    devices = [str(d) for d in light.get("devices") or [] if isinstance(d, str) and d][:MAX_DEVICES]
    requested = bool(light.get("on"))
    return {"on": requested and bool(devices), "requested": requested, "devices": devices}


def save_settings(on: bool, devices: list[str], path: Path | None = None) -> dict:
    path = path or config_path()
    data = _read(path)
    data["light"] = {"on": bool(on), "devices": [str(d) for d in devices if d][:MAX_DEVICES]}
    _write(path, data)
    return settings(path)


def default_smarthome():
    from mylinux.smarthome import shared

    return shared()


def _before(device, state) -> dict:
    return {
        "on": state.on if state else None,
        "brightness": state.brightness if state else None,
        "color": state.color if state else None,
        "white": state.white if state else None,
        "has_color": bool(device.color),
        "has_white": bool(device.white),
    }


class Light:
    def __init__(self, smarthome=None, config: Path | None = None, saved: Path | None = None, clock=time.time,
                 errors: Path | None = None) -> None:
        self._smarthome = smarthome
        self._config = config
        self._saved = saved
        self._errors = errors
        self._clock = clock
        self._lock = threading.Lock()
        self._want = False
        self._busy = False
        self._failed_at = 0.0
        self.error: str | None = None

    @property
    def smarthome(self):
        if self._smarthome is None:
            self._smarthome = default_smarthome()
        return self._smarthome

    def _saved_file(self) -> Path:
        return self._saved or saved_path()

    def _error_file(self) -> Path:
        return self._errors or (self._saved.with_name("error.json") if self._saved else error_path())

    def is_lit(self) -> bool:
        return self._saved_file().exists()

    def state(self) -> dict:
        return {**settings(self._config), "lit": self.is_lit(), "error": self.error}

    def want(self, on: bool, wait: bool = False) -> None:
        on = on and settings(self._config)["on"]
        with self._lock:
            self._want = on
            if self._busy or on == self.is_lit():
                return
            if self._failed_at and self._clock() - self._failed_at < RETRY_S:
                return
            self._busy = True
        if wait:
            self._run()
        else:
            threading.Thread(target=self._run, name="claude-light", daemon=True).start()

    def _run(self) -> None:
        while True:
            with self._lock:
                on = self._want
                if on == self.is_lit():
                    self._busy = False
                    return
            try:
                self._light_up() if on else self._restore()
                self._set_error(None)
                self._failed_at = 0.0
            except Exception as exc:
                self._set_error(str(exc)[:200])
                self._failed_at = self._clock()
                log.warning("claude: luz do aviso: %s", exc)
                with self._lock:
                    self._busy = False
                return

    def _set_error(self, message: str | None) -> None:
        if message == self.error:
            return
        self.error = message
        path = self._error_file()
        try:
            if message:
                _write(path, {"error": message, "time": self._clock()})
            else:
                path.unlink(missing_ok=True)
        except OSError:
            pass

    def _light_up(self) -> None:
        home = self.smarthome
        devices = [home.find(ident) for ident in settings(self._config)["devices"]]
        states = home.states(devices, fresh=True)
        before = {device.id: _before(device, states.get(device.id)) for device in devices}
        _write(self._saved_file(), {"time": self._clock(), "devices": before})
        for device in devices:
            if before[device.id]["on"] is False:
                home.control(device.id, TURN_ON)
            if device.color:
                home.control(device.id, COLOR, AMBER)
        log.info("claude: luz do aviso acesa (%d lâmpada(s))", len(devices))

    def _restore_device(self, ident: str, before: dict) -> None:
        home = self.smarthome
        if before.get("color") and before.get("has_color"):
            home.control(ident, COLOR, before["color"])
        elif before.get("white") and before.get("has_white"):
            home.control(ident, WHITE, int(before["white"]))
        brightness = before.get("brightness")
        if isinstance(brightness, int) and 1 <= brightness <= 100:
            home.control(ident, BRIGHTNESS, brightness)
        if before.get("on") is False:
            home.control(ident, TURN_OFF)

    def _restore(self) -> None:
        saved = _read(self._saved_file()).get("devices")
        for ident, before in (saved or {}).items():
            if not isinstance(before, dict):
                continue
            try:
                self.smarthome.find(ident)
            except Exception as exc:
                log.info("claude: luz do aviso: %s", exc)
                continue
            self._restore_device(ident, before)
        self._saved_file().unlink(missing_ok=True)
        log.info("claude: luz do aviso voltou como estava")

    def test(self, seconds: float = 4.0) -> None:
        if self.is_lit():
            raise RuntimeError("A luz já está âmbar por um aviso.")
        if not settings(self._config)["devices"]:
            raise RuntimeError("Escolha a lâmpada antes.")
        self._light_up()
        time.sleep(seconds)
        self._restore()


_shared: Light | None = None
_shared_lock = threading.Lock()


def shared() -> Light:
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = Light()
        return _shared
