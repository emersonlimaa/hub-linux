from __future__ import annotations

import math
from typing import ClassVar

from mylinux.smarthome.providers.base import (
    AIR_CONDITIONER,
    BRIGHTNESS,
    COLOR,
    FAN,
    LIGHT,
    PLUG,
    SWITCH,
    TEMPERATURE,
    TEMPERATURE_RANGE_C,
    THERMOSTAT,
    TURN_OFF,
    TURN_ON,
    WHITE,
    Device,
    Field,
    Mode,
    SmartHomeError,
    State,
)
from mylinux.smarthome.providers.color_space import hex_of
from mylinux.smarthome.providers.http_json import HttpStatusError, request_json, unexpected_message
from mylinux.smarthome.providers.recent import DEVICES_MAX_AGE_S, STATES_MAX_AGE_S, Recent
from mylinux.smarthome.providers.values import (
    checked_action,
    checked_values,
    http_url,
    native_id,
    resolve_toggle,
)

SOURCE = "do Home Assistant"
DOMAINS = ("light", "switch", "input_boolean", "fan", "climate")
COLOR_MODES = frozenset({"hs", "xy", "rgb", "rgbw", "rgbww"})
DIMMABLE_MODES = COLOR_MODES | {"brightness", "color_temp", "white"}
ON_OFF = {"on": True, "off": False}
HVAC_MODE = "hvac_mode"
HVAC_OFF = "off"
HVAC_MODE_LABELS = {
    "cool": "Frio",
    "heat": "Quente",
    "heat_cool": "Quente e frio",
    "auto": "Automático",
    "dry": "Seco",
    "fan_only": "Ventilar",
}


class HomeAssistant:
    kind: ClassVar[str] = "home_assistant"
    title: ClassVar[str] = "Home Assistant"
    fields: ClassVar[tuple[Field, ...]] = (
        Field("url", "Endereço", placeholder="http://homeassistant.local:8123"),
        Field("token", "Token de acesso", placeholder="Token de longa duração, criado no seu perfil", secret=True),
    )

    def __init__(self, provider_id: str, url: str, token: str) -> None:
        self.id = provider_id
        self.name = self.title
        self.url = url.rstrip("/")
        self.token = token
        self._entities = Recent(self._read_entities)

    @classmethod
    def create(cls, provider_id: str, values: dict) -> HomeAssistant:
        checked = checked_values(cls.fields, values)
        provider = cls(provider_id, http_url(checked["url"], "Endereço"), checked["token"])
        provider.check()
        return provider

    @classmethod
    def from_config(cls, data: dict) -> HomeAssistant:
        return cls(data["id"], data["url"], data["token"])

    def to_config(self) -> dict:
        return {"id": self.id, "url": self.url, "token": self.token}

    def check(self) -> None:
        answer = self._call("GET", "/api/")
        if not isinstance(answer, dict) or "message" not in answer:
            raise SmartHomeError(f"{unexpected_message(SOURCE)} Confira o endereço.")

    def devices(self, fresh: bool = False) -> list[Device]:
        entities = self._entities.get(DEVICES_MAX_AGE_S, fresh)
        return [entity_device(self.id, entity) for entity in entities]

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]:
        entities = {entity["entity_id"]: entity for entity in self._entities.get(STATES_MAX_AGE_S, fresh)}
        states: dict[str, State] = {}
        for device in devices:
            entity_id = native_id(self.id, device)
            if entity_id is not None:
                entity = entities.get(entity_id)
                states[device.id] = entity_state(entity) if entity else State(online=False)
        return states

    def control(self, device: Device, action: str, value: object = None) -> None:
        value = checked_action(device, action, value)
        action = resolve_toggle(self, device, action)
        entity_id = device.id.removeprefix(f"{self.id}:")
        domain, service, data = service_call(entity_id, action, value)
        try:
            self._call("POST", f"/api/services/{domain}/{service}", {"entity_id": entity_id, **data})
        except HttpStatusError:
            raise SmartHomeError(f"O Home Assistant não conseguiu mudar {device.name}.") from None
        finally:
            self._entities.forget()

    def _read_entities(self) -> list[dict]:
        answer = self._call("GET", "/api/states")
        if not isinstance(answer, list):
            raise SmartHomeError(unexpected_message(SOURCE))
        return [entity for entity in answer if _domain_of(entity) in DOMAINS]

    def _call(self, method: str, path: str, payload: object = None) -> object:
        try:
            return request_json(method, self.url + path, source=SOURCE, payload=payload,
                                headers={"Authorization": f"Bearer {self.token}"})
        except HttpStatusError as error:
            if error.code in (401, 403):
                raise SmartHomeError("O Home Assistant recusou o token de acesso.", 409) from None
            raise


def entity_device(provider_id: str, entity: dict) -> Device:
    entity_id = entity["entity_id"]
    domain = _domain_of(entity)
    attributes = _attributes(entity)
    name = attributes.get("friendly_name")
    return Device(
        id=f"{provider_id}:{entity_id}",
        name=name if isinstance(name, str) and name else entity_id,
        kind=device_kind(domain, attributes),
        provider=provider_id,
        **capabilities(domain, attributes),
    )


def capabilities(domain: str, attributes: dict) -> dict:
    if domain == "light":
        color_modes = set(attributes.get("supported_color_modes") or ())
        return {
            "brightness": bool(color_modes & DIMMABLE_MODES),
            "color": bool(color_modes & COLOR_MODES),
            "white": "color_temp" in color_modes,
        }
    if domain == "climate":
        return {
            "temperature": "temperature" in attributes,
            "temperature_range": climate_range(attributes),
            "modes": climate_modes(attributes),
        }
    return {}


def device_kind(domain: str, attributes: dict) -> str:
    if domain == "light":
        return LIGHT
    if domain == "fan":
        return FAN
    if domain == "climate":
        return AIR_CONDITIONER if "cool" in _hvac_modes(attributes) else THERMOSTAT
    if domain == "switch" and attributes.get("device_class") == "outlet":
        return PLUG
    return SWITCH


def climate_range(attributes: dict) -> tuple[int, int]:
    low, high = _number(attributes.get("min_temp")), _number(attributes.get("max_temp"))
    if low is None or high is None or math.ceil(low) >= math.floor(high):
        return TEMPERATURE_RANGE_C
    return math.ceil(low), math.floor(high)


def climate_modes(attributes: dict) -> list[Mode]:
    options = [(mode, HVAC_MODE_LABELS.get(mode, mode.replace("_", " ").capitalize()))
               for mode in _hvac_modes(attributes) if mode != HVAC_OFF]
    return [Mode(HVAC_MODE, "Modo", options)] if options else []


def entity_state(entity: dict) -> State:
    raw = entity.get("state")
    if raw == "unavailable":
        return State(online=False)
    attributes = _attributes(entity)
    domain = _domain_of(entity)
    if domain == "climate":
        return climate_state(raw, attributes)
    state = State(on=ON_OFF.get(raw))
    if domain == "light" and state.on:
        _fill_light_state(state, attributes)
    return state


def climate_state(raw: object, attributes: dict) -> State:
    on = None if raw in (None, "unknown") else raw != HVAC_OFF
    known = {option for mode in climate_modes(attributes) for option, _label in mode.options}
    return State(
        on=on,
        temperature=_number(attributes.get("current_temperature")),
        target=_number(attributes.get("temperature")),
        modes={HVAC_MODE: raw} if raw in known else {},
    )


def service_call(entity_id: str, action: str, value: object) -> tuple[str, str, dict]:
    if action == TURN_ON:
        return entity_id.split(".", 1)[0], "turn_on", {}
    if action == TURN_OFF:
        return entity_id.split(".", 1)[0], "turn_off", {}
    if action == BRIGHTNESS:
        return "light", "turn_on", {"brightness_pct": value}
    if action == COLOR:
        return "light", "turn_on", {"rgb_color": list(value)}
    if action == WHITE:
        return "light", "turn_on", {"color_temp_kelvin": value}
    if action == TEMPERATURE:
        return "climate", "set_temperature", {"temperature": value}
    _instance, option = value
    return "climate", "set_hvac_mode", {"hvac_mode": option}


def _fill_light_state(state: State, attributes: dict) -> None:
    brightness = _number(attributes.get("brightness"))
    if brightness is not None:
        state.brightness = round(brightness * 100 / 255)
    color_mode = attributes.get("color_mode")
    rgb = attributes.get("rgb_color")
    if color_mode in COLOR_MODES and isinstance(rgb, (list, tuple)) and len(rgb) == 3:
        state.color = hex_of(*rgb)
    kelvin = _number(attributes.get("color_temp_kelvin"))
    if color_mode == "color_temp" and kelvin is not None:
        state.white = round(kelvin)


def _hvac_modes(attributes: dict) -> list[str]:
    modes = attributes.get("hvac_modes")
    return [mode for mode in modes if isinstance(mode, str)] if isinstance(modes, list) else []


def _domain_of(entity: object) -> str:
    entity_id = entity.get("entity_id") if isinstance(entity, dict) else None
    return entity_id.split(".", 1)[0] if isinstance(entity_id, str) else ""


def _attributes(entity: dict) -> dict:
    attributes = entity.get("attributes")
    return attributes if isinstance(attributes, dict) else {}


def _number(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
