from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import ClassVar, Protocol

LIGHT = "LIGHT"
PLUG = "SMARTPLUG"
SWITCH = "SWITCH"
AIR_CONDITIONER = "AIR_CONDITIONER"
THERMOSTAT = "THERMOSTAT"
FAN = "FAN"
TV = "TV"
OTHER = "OTHER"
DEVICE_KINDS = (LIGHT, PLUG, SWITCH, AIR_CONDITIONER, THERMOSTAT, FAN, TV, OTHER)

TURN_ON = "turn_on"
TURN_OFF = "turn_off"
TOGGLE = "toggle"
BRIGHTNESS = "brightness"
COLOR = "color"
WHITE = "white"
TEMPERATURE = "temperature"
MODE = "mode"
ACTIONS = (TURN_ON, TURN_OFF, TOGGLE, BRIGHTNESS, COLOR, WHITE, TEMPERATURE, MODE)

WHITE_RANGE_K = (2200, 6500)
TEMPERATURE_RANGE_C = (10, 32)


class SmartHomeError(Exception):
    def __init__(self, message: str, status: int = 502) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


class DeviceUnreachable(SmartHomeError):
    def __init__(self, device_name: str) -> None:
        super().__init__(f"{device_name} não respondeu. Está sem energia ou fora do Wi-Fi?")


@dataclass
class Mode:
    instance: str
    label: str
    options: list[tuple[str, str]]


@dataclass
class Device:
    id: str
    name: str
    kind: str
    provider: str
    power: bool = True
    brightness: bool = False
    color: bool = False
    white: bool = False
    temperature: bool = False
    modes: list[Mode] = field(default_factory=list)
    temperature_range: tuple[int, int] = TEMPERATURE_RANGE_C
    manufacturer: str = ""
    hidden: bool = False

    def mode_instance(self, option: str) -> str | None:
        return next((mode.instance for mode in self.modes for value, _label in mode.options if value == option), None)


@dataclass
class State:
    on: bool | None = None
    online: bool = True
    brightness: int | None = None
    color: str | None = None
    white: int | None = None
    temperature: float | None = None
    target: float | None = None
    modes: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    kind: str = "text"
    required: bool = True
    choices: tuple[tuple[str, str], ...] = ()
    placeholder: str = ""
    secret: bool = False


class Provider(Protocol):
    kind: ClassVar[str]
    title: ClassVar[str]
    fields: ClassVar[tuple[Field, ...]]
    id: str
    name: str

    @classmethod
    def create(cls, provider_id: str, values: dict) -> Provider: ...

    @classmethod
    def from_config(cls, data: dict) -> Provider: ...

    def to_config(self) -> dict: ...

    def devices(self, fresh: bool = False) -> list[Device]: ...

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]: ...

    def control(self, device: Device, action: str, value: object = None) -> None: ...


def applied(state: State, device: Device, action: str, value: object = None) -> State:
    if action in (TURN_ON, TURN_OFF):
        return replace(state, on=action == TURN_ON, online=True)
    if action == BRIGHTNESS:
        return replace(state, brightness=int(value), on=True, online=True)
    if action == COLOR:
        return replace(state, color=str(value), white=None, on=True, online=True)
    if action == WHITE:
        return replace(state, white=int(value), color=None, on=True, online=True)
    if action == TEMPERATURE:
        return replace(state, target=float(value), online=True)
    if action == MODE:
        instance = device.mode_instance(str(value))
        if instance is not None:
            return replace(state, modes={**state.modes, instance: str(value)}, online=True)
    return state
