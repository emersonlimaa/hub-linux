from __future__ import annotations

import importlib
import string
import threading
from dataclasses import asdict, dataclass, replace
from dataclasses import fields as dataclass_fields
from operator import methodcaller
from types import ModuleType
from typing import Callable, ClassVar

from mylinux.smarthome.providers.base import (
    BRIGHTNESS,
    COLOR,
    LIGHT,
    PLUG,
    TURN_OFF,
    WHITE,
    WHITE_RANGE_K,
    Device,
    Field,
    SmartHomeError,
    State,
)
from mylinux.smarthome.providers.color_space import hex_of_hsv
from mylinux.smarthome.providers.http_json import TIMEOUT_S
from mylinux.smarthome.providers.recent import STATES_MAX_AGE_S, Recent
from mylinux.smarthome.providers.values import checked_action, checked_values, host_name, resolve_toggle

INSTALL_HINT = "Instale o pacote opcional tinytuya: pipx inject mylinux tinytuya"
VERSIONS = ("3.3", "3.4", "3.5")
LIGHT_KIND = "light"
LIGHT_FEATURES = ("brightness", "color", "white")
COLOUR_MODE = "colour"
WHITE_MODE = "white"
PLUG_SWITCH = "1"
RGB8_LENGTH = 14
HSV16_LENGTH = 12
HSV16_SCALE = 1000
RETRY_LIMIT = 1
WIZARD_HINT = "Veja com python -m tinytuya wizard"


@dataclass(frozen=True)
class BulbLayout:
    switch: str
    mode: str
    brightness: str
    white: str
    color: str
    brightness_min: int
    brightness_max: int
    white_max: int


LAYOUT_A = BulbLayout("1", "2", "3", "4", "5", 25, 255, 255)
LAYOUT_B = BulbLayout("20", "21", "22", "23", "24", 10, 1000, 1000)


@dataclass(frozen=True)
class TuyaSettings:
    name: str
    device_id: str
    host: str
    local_key: str
    version: str
    device_kind: str
    features: tuple[str, ...] = ()


class Tuya:
    kind: ClassVar[str] = "tuya"
    title: ClassVar[str] = "Tuya / Smart Life"
    fields: ClassVar[tuple[Field, ...]] = (
        Field("name", "Nome", placeholder="Luz da sala"),
        Field("device_id", "ID do dispositivo", placeholder=WIZARD_HINT),
        Field("host", "IP do dispositivo", placeholder="192.168.0.20"),
        Field("local_key", "Chave local", placeholder=WIZARD_HINT, secret=True),
        Field("version", "Versão do protocolo", kind="choice", choices=tuple((v, v) for v in VERSIONS)),
        Field("kind", "Tipo", kind="choice", choices=((LIGHT_KIND, "Lâmpada"), ("plug", "Tomada"))),
    )

    def __init__(self, provider_id: str, settings: TuyaSettings) -> None:
        self.id = provider_id
        self.name = settings.name
        self.settings = settings
        self._lock = threading.Lock()
        self._connection: object | None = None
        self._dps = Recent(self._read_dps)

    @classmethod
    def create(cls, provider_id: str, values: dict) -> Tuya:
        checked = checked_values(cls.fields, values)
        load_tinytuya()
        provider = cls(provider_id, TuyaSettings(
            name=checked["name"], device_id=checked["device_id"],
            host=host_name(checked["host"], "IP do dispositivo"), local_key=checked["local_key"],
            version=checked["version"], device_kind=checked["kind"],
        ))
        dps = provider._dps.get(STATES_MAX_AGE_S, fresh=True)
        if provider.is_light:
            provider.settings = replace(provider.settings, features=bulb_features(dps))
        return provider

    @classmethod
    def from_config(cls, data: dict) -> Tuya:
        names = [item.name for item in dataclass_fields(TuyaSettings)]
        values = {name: data[name] for name in names if name in data}
        values["features"] = tuple(values.get("features", ()))
        return cls(data["id"], TuyaSettings(**values))

    def to_config(self) -> dict:
        return {"id": self.id, **asdict(self.settings), "features": list(self.settings.features)}

    @property
    def is_light(self) -> bool:
        return self.settings.device_kind == LIGHT_KIND

    @property
    def scoped_id(self) -> str:
        return f"{self.id}:{self.settings.device_id}"

    def devices(self, fresh: bool = False) -> list[Device]:
        features = self.settings.features
        return [Device(
            id=self.scoped_id,
            name=self.settings.name,
            kind=LIGHT if self.is_light else PLUG,
            provider=self.id,
            brightness="brightness" in features,
            color="color" in features,
            white="white" in features,
        )]

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]:
        if all(item.id != self.scoped_id for item in devices):
            return {}
        try:
            dps = self._dps.get(STATES_MAX_AGE_S, fresh)
        except SmartHomeError:
            return {self.scoped_id: State(online=False)}
        return {self.scoped_id: bulb_state(dps) if self.is_light else plug_state(dps)}

    def control(self, device: Device, action: str, value: object = None) -> None:
        value = checked_action(device, action, value)
        action = resolve_toggle(self, device, action)
        try:
            for command in device_commands(action, value):
                self._run(command)
        finally:
            self._dps.forget()

    def _read_dps(self) -> dict:
        answer = self._run(methodcaller("status"))
        dps = answer.get("dps") if isinstance(answer, dict) else None
        if not isinstance(dps, dict):
            raise self._unreachable()
        return dps

    def _run(self, command: Callable[[object], object]) -> object:
        with self._lock:
            client = self._connected_client()
            try:
                answer = command(client)
            except Exception:
                self._connection = None
                raise self._unreachable() from None
            if isinstance(answer, dict) and "Error" in answer:
                self._connection = None
                raise self._unreachable()
            return answer

    def _connected_client(self) -> object:
        if self._connection is None:
            self._connection = self._connect()
        return self._connection

    def _connect(self) -> object:
        tinytuya = load_tinytuya()
        factory = tinytuya.BulbDevice if self.is_light else tinytuya.OutletDevice
        try:
            return factory(
                self.settings.device_id,
                address=self.settings.host,
                local_key=self.settings.local_key,
                version=float(self.settings.version),
                connection_timeout=TIMEOUT_S,
                connection_retry_limit=RETRY_LIMIT,
            )
        except Exception:
            raise self._unreachable() from None

    def _unreachable(self) -> SmartHomeError:
        return SmartHomeError(f"Sem resposta de {self.settings.name}. Confira o IP, a chave local e a versão.")


def load_tinytuya() -> ModuleType:
    try:
        return importlib.import_module("tinytuya")
    except ImportError:
        raise SmartHomeError(INSTALL_HINT, 503) from None


def bulb_layout(dps: dict) -> BulbLayout:
    return LAYOUT_B if LAYOUT_B.switch in dps else LAYOUT_A


def bulb_features(dps: dict) -> tuple[str, ...]:
    layout = bulb_layout(dps)
    return tuple(feature for feature in LIGHT_FEATURES if getattr(layout, feature) in dps)


def plug_state(dps: dict) -> State:
    return State(on=_flag(dps.get(PLUG_SWITCH)))


def bulb_state(dps: dict) -> State:
    layout = bulb_layout(dps)
    state = State(on=_flag(dps.get(layout.switch)))
    if dps.get(layout.mode) == COLOUR_MODE:
        colour = colour_reading(dps.get(layout.color))
        if colour is not None:
            state.color, state.brightness = colour
        return state
    brightness = dps.get(layout.brightness)
    if _is_int(brightness):
        state.brightness = _percent(brightness - layout.brightness_min, layout.brightness_max - layout.brightness_min)
    white = dps.get(layout.white)
    if _is_int(white):
        state.white = kelvin_at(white / layout.white_max)
    return state


def colour_reading(value: object) -> tuple[str, int] | None:
    if not isinstance(value, str) or not value or any(c not in string.hexdigits for c in value):
        return None
    if len(value) == RGB8_LENGTH:
        return "#" + value[:6].lower(), _percent(int(value[12:14], 16), 255)
    if len(value) == HSV16_LENGTH:
        hue, saturation, level = (int(value[start:start + 4], 16) for start in (0, 4, 8))
        return hex_of_hsv(hue, saturation / HSV16_SCALE), _percent(level, HSV16_SCALE)
    return None


def device_commands(action: str, value: object) -> list[methodcaller]:
    if action == TURN_OFF or (action == BRIGHTNESS and value == 0):
        return [methodcaller("turn_off")]
    commands = [methodcaller("turn_on")]
    if action == BRIGHTNESS:
        commands.append(methodcaller("set_brightness_percentage", value))
    elif action == COLOR:
        commands.append(methodcaller("set_colour", *value))
    elif action == WHITE:
        commands.append(methodcaller("set_mode", WHITE_MODE))
        commands.append(methodcaller("set_colourtemp_percentage", white_percent(value)))
    return commands


def white_percent(kelvin: int) -> int:
    low, high = WHITE_RANGE_K
    return _percent(kelvin - low, high - low)


def kelvin_at(fraction: float) -> int:
    low, high = WHITE_RANGE_K
    return round(low + max(0.0, min(1.0, fraction)) * (high - low))


def _percent(part: float, whole: float) -> int:
    return max(0, min(100, round(part * 100 / whole)))


def _flag(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
