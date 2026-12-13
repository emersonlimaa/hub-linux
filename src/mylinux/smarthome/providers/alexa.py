from __future__ import annotations

import json
import logging
from dataclasses import dataclass, replace
from typing import ClassVar

from mylinux.smarthome import colors
from mylinux.smarthome.providers.alexa_account import (
    SIGN_IN_AGAIN,
    Account,
    AccountError,
    Amazon,
    SignInStart,
    alexa_headers,
)
from mylinux.smarthome.providers.base import (
    AIR_CONDITIONER,
    BRIGHTNESS,
    COLOR,
    DEVICE_KINDS,
    LIGHT,
    MODE,
    OTHER,
    TEMPERATURE,
    TEMPERATURE_RANGE_C,
    TURN_OFF,
    TURN_ON,
    WHITE,
    Device,
    DeviceUnreachable,
    Field,
    Mode,
    SmartHomeError,
    State,
    applied,
)
from mylinux.smarthome.text import fold

log = logging.getLogger("mylinux")

LIST_CACHE_S = 10 * 60
STATE_CACHE_S = 3.0

GRAPHQL_DEVICES = """
query CustomerSmartHome {
  endpoints(endpointsQueryParams: { paginationParams: { disablePagination: true } }) {
    items {
      endpointId
      friendlyName
      legacyAppliance {
        applianceId
        applianceTypes
        friendlyName
        friendlyDescription
        manufacturerName
        modelName
        entityId
        actions
        capabilities
        isEnabled
      }
    }
  }
}
"""

SKIP_TYPES = {"ALEXA_VOICE_ENABLED", "SCENE_TRIGGER", "ACTIVITY_TRIGGER", "MOBILE_PHONE", "GAME_CONSOLE"}
MODE_LABELS = {
    "ACMode.cool": "Frio", "ACMode.dry": "Seco", "ACMode.wind": "Purificar", "ACMode.auto": "Automático",
    "ACMode.heat": "Quente", "ACMode.fan": "Ventilar", "ACMode.fanOnly": "Ventilar",
    "FanMode.auto": "Auto", "FanMode.low": "Baixa", "FanMode.medium": "Média", "FanMode.high": "Alta",
    "FanMode.turbo": "Turbo", "FanMode.windFree": "Wind-Free",
}
INSTANCE_LABELS = {"AC.ACMode": "Modo", "AC.FanMode": "Ventilação"}
TEMPERATURE_RANGES = {AIR_CONDITIONER: (16, 30)}
UNREACHABLE_CODES = ("ENDPOINT_UNREACHABLE", "BRIDGE_UNREACHABLE", "NO_SUCH_ENDPOINT")
BRIDGE_MANUFACTURER = "TestVendor"
SIGN_IN_FIRST = "Entre na conta Amazon da Alexa no MyLinux do PC (Casa)."


@dataclass
class AlexaDevice(Device):
    native_id: str = ""
    entity_type: str = "ENTITY"


def _capabilities(legacy: dict) -> list[dict]:
    found: list[dict] = []
    for cap in legacy.get("capabilities") or []:
        if isinstance(cap, str):
            try:
                cap = json.loads(cap)
            except json.JSONDecodeError:
                continue
        if isinstance(cap, dict):
            found.append(cap)
    return found


def _capability_names(legacy: dict) -> set[str]:
    names = (cap.get("interfaceName") or cap.get("interface") for cap in _capabilities(legacy))
    return {name for name in names if isinstance(name, str)}


def _friendly(resources) -> str | None:
    names = resources.get("friendlyNames") if isinstance(resources, dict) else None
    texts = {}
    for item in names or []:
        value = item.get("value") if isinstance(item, dict) else None
        if isinstance(value, dict) and isinstance(value.get("text"), str):
            texts.setdefault(value.get("locale") or "", value["text"])
    return texts.get("pt-BR") or texts.get("en-US") or next(iter(texts.values()), None)


def _mode(cap: dict) -> Mode | None:
    if cap.get("interfaceName") != "Alexa.ModeController" or not isinstance(cap.get("instance"), str):
        return None
    properties = cap.get("properties") or {}
    if isinstance(properties, dict) and properties.get("readOnly"):
        return None
    options = []
    for mode in (cap.get("configuration") or {}).get("supportedModes") or []:
        value = mode.get("value") if isinstance(mode, dict) else None
        if isinstance(value, str):
            options.append((value, MODE_LABELS.get(value) or _friendly(mode.get("modeResources")) or value))
    if not options:
        return None
    instance = cap["instance"]
    return Mode(instance, INSTANCE_LABELS.get(instance) or _friendly(cap.get("resources")) or "Modo", options)


def _modes(legacy: dict) -> list[Mode]:
    return [mode for mode in map(_mode, _capabilities(legacy)) if mode is not None]


def _degrees(value) -> float | None:
    if not isinstance(value, dict):
        return None
    try:
        number = float(value.get("value"))
    except (TypeError, ValueError):
        return None
    scale = str(value.get("scale") or "CELSIUS").upper()
    if scale == "FAHRENHEIT":
        number = (number - 32) * 5 / 9
    elif scale == "KELVIN":
        number -= 273.15
    return round(number, 1)


def _native_id(legacy: dict) -> tuple[str, str] | None:
    entity, appliance = legacy.get("entityId"), legacy.get("applianceId")
    if isinstance(entity, str) and entity:
        return entity, "ENTITY"
    if isinstance(appliance, str) and appliance:
        return appliance, "APPLIANCE"
    return None


def _device(item: dict, provider_id: str) -> AlexaDevice | None:
    legacy = item.get("legacyAppliance") or {}
    if not isinstance(legacy, dict) or legacy.get("isEnabled") is False:
        return None
    types = [t for t in legacy.get("applianceTypes") or [] if isinstance(t, str)]
    if SKIP_TYPES.intersection(types):
        return None
    caps = _capability_names(legacy)
    actions = {a for a in legacy.get("actions") or [] if isinstance(a, str)}
    native = _native_id(legacy)
    if native is None or not ("Alexa.PowerController" in caps or {"turnOn", "turnOff"} & actions):
        return None
    kind = next((t for t in types if t in DEVICE_KINDS), OTHER)
    return AlexaDevice(
        id=f"{provider_id}:{native[0]}",
        name=str(legacy.get("friendlyName") or item.get("friendlyName") or "Sem nome").strip(),
        kind=kind,
        provider=provider_id,
        brightness="Alexa.BrightnessController" in caps or "setBrightness" in actions,
        color="Alexa.ColorController" in caps or "setColor" in actions,
        white="Alexa.ColorTemperatureController" in caps or "setColorTemperature" in actions,
        temperature="Alexa.ThermostatController" in caps or "setTargetTemperature" in actions,
        modes=_modes(legacy),
        temperature_range=TEMPERATURE_RANGES.get(kind, TEMPERATURE_RANGE_C),
        manufacturer=str(legacy.get("manufacturerName") or ""),
        native_id=native[0],
        entity_type=native[1],
    )


def parse_devices(items: list, provider_id: str) -> list[AlexaDevice]:
    found: dict[str, AlexaDevice] = {}
    for item in items or []:
        device = _device(item, provider_id) if isinstance(item, dict) else None
        if device is not None:
            found[device.id] = device
    return sorted(found.values(), key=lambda d: (d.kind != LIGHT, d.name.casefold()))


def _color(value: dict) -> str | None:
    try:
        hue = float(value.get("hue", 0))
        saturation = float(value.get("saturation", 1))
    except (TypeError, ValueError, AttributeError):
        return None
    if saturation < 0.05:
        return None
    return colors.hex_from_rgb(*colors.from_hsb(hue, saturation))


def _number(value) -> int | None:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _capability_state(state: State, cap: dict) -> State:
    space, name, value = cap.get("namespace"), cap.get("name"), cap.get("value")
    if space == "Alexa.PowerController" and name == "powerState":
        return replace(state, on=str(value).upper() == "ON")
    if space == "Alexa.BrightnessController" and name == "brightness":
        return replace(state, brightness=_number(value))
    if space == "Alexa.ColorController" and name == "color" and isinstance(value, dict):
        return replace(state, color=_color(value))
    if space == "Alexa.ColorTemperatureController" and name == "colorTemperatureInKelvin":
        return replace(state, white=_number(value))
    if space == "Alexa.ThermostatController" and name == "targetSetpoint":
        return replace(state, target=_degrees(value))
    if space == "Alexa.TemperatureSensor" and name == "temperature":
        return replace(state, temperature=_degrees(value))
    if space == "Alexa.ModeController" and name == "mode" and isinstance(cap.get("instance"), str) \
            and isinstance(value, str):
        return replace(state, modes={**state.modes, cap["instance"]: value})
    if space == "Alexa.EndpointHealth" and name == "connectivity":
        status = value.get("value") if isinstance(value, dict) else value
        return replace(state, online=str(status).upper() != "UNREACHABLE")
    return state


def _entity_id(entry: dict) -> str | None:
    entity = entry.get("entity")
    ident = entity.get("entityId") if isinstance(entity, dict) else None
    return ident if isinstance(ident, str) else None


def _device_state(entry: dict) -> State:
    state = State()
    for raw in entry.get("capabilityStates") or []:
        try:
            cap = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            continue
        if isinstance(cap, dict):
            state = _capability_state(state, cap)
    return state


def parse_states(data: dict) -> dict[str, State]:
    if not isinstance(data, dict):
        return {}
    states = {}
    for entry in data.get("deviceStates") or []:
        ident = _entity_id(entry) if isinstance(entry, dict) else None
        if ident is not None:
            states[ident] = _device_state(entry)
    for error in data.get("errors") or []:
        ident = _entity_id(error) if isinstance(error, dict) else None
        if ident is not None:
            states[ident] = replace(states.get(ident) or State(), online=False)
    return states


def _parameters(device: AlexaDevice, action: str, value) -> dict:
    if action == TURN_ON:
        return {"action": "turnOn"}
    if action == TURN_OFF:
        return {"action": "turnOff"}
    if action == BRIGHTNESS:
        return {"action": "setBrightness", "brightness": str(int(value))}
    if action == COLOR:
        return {"action": "setColor", "colorName": colors.nearest(str(value))}
    if action == WHITE:
        return {"action": "setColorTemperature", "colorTemperatureName": colors.white_for(int(value))}
    if action == TEMPERATURE:
        return {"action": "setTargetTemperature", "targetTemperature.value": str(round(float(value))),
                "targetTemperature.scale": "celsius"}
    if action == MODE:
        return {"action": "setModeValue", "instance": device.mode_instance(str(value)), "mode": str(value)}
    raise SmartHomeError(f"ação desconhecida: {action}", 400)


def control_body(device: AlexaDevice, action: str, value=None) -> dict:
    return {"controlRequests": [{"entityId": device.native_id, "entityType": device.entity_type,
                                 "parameters": _parameters(device, action, value)}]}


def bridge_device_names() -> set[str]:
    try:
        from mylinux.alexa_bridge import commands
        from mylinux.alexa_bridge.service import Settings

        return {fold(command.name) for command in commands.parse(Settings.load().commands) or []}
    except Exception:  # noqa: BLE001
        return set()


def is_bridge_device(device: Device, bridge_names: set[str]) -> bool:
    return device.manufacturer == BRIDGE_MANUFACTURER or fold(device.name) in bridge_names


class Alexa:
    kind: ClassVar[str] = "alexa"
    title: ClassVar[str] = "Conta Alexa"
    fields: ClassVar[tuple[Field, ...]] = ()
    amazon: ClassVar[Amazon] = Amazon()

    def __init__(self, provider_id: str, account: Account) -> None:
        self.id = provider_id
        self.account = account
        self._devices: tuple[float, list[AlexaDevice]] | None = None
        self._states: dict[str, State] = {}
        self._states_at = 0.0

    @property
    def name(self) -> str:
        return self.account.name or "Alexa"

    @property
    def needs_sign_in(self) -> bool:
        return not self.account.is_linked

    @classmethod
    def create(cls, provider_id: str, values: dict) -> Alexa:
        try:
            start = SignInStart("", str(values["device_id"]), str(values["verifier"]))
            code = str(values["code"])
        except KeyError:
            raise SmartHomeError("Entre pela janela da Amazon para ligar a conta.", 400) from None
        try:
            account = cls.amazon.register(start, code, values.get("cookies") or {})
        except AccountError as exc:
            raise SmartHomeError(str(exc)) from exc
        return cls(provider_id, account)

    @classmethod
    def from_config(cls, data: dict) -> Alexa:
        return cls(str(data["id"]), Account.from_dict(data.get("account")))

    def to_config(self) -> dict:
        return {"id": self.id, "account": self.account.to_dict()}

    def devices(self, fresh: bool = False) -> list[Device]:
        now = self.amazon.clock()
        if fresh or not self._devices or now - self._devices[0] >= LIST_CACHE_S:
            self._devices = (now, parse_devices(self._fetch_items(), self.id))
        bridge_names = bridge_device_names()
        for device in self._devices[1]:
            device.hidden = is_bridge_device(device, bridge_names)
        return list(self._devices[1])

    def _fetch_items(self) -> list:
        data = self._call("POST", "/nexus/v1/graphql", {"query": GRAPHQL_DEVICES})
        endpoints = ((data or {}).get("data") or {}).get("endpoints") if isinstance(data, dict) else None
        items = endpoints.get("items") if isinstance(endpoints, dict) else None
        if not isinstance(items, list):
            raise SmartHomeError("A Alexa mandou a lista de aparelhos num formato que o MyLinux não conhece.")
        return items

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]:
        if not devices:
            return {}
        now = self.amazon.clock()
        cached = now - self._states_at < STATE_CACHE_S and all(d.id in self._states for d in devices)
        if fresh or not cached:
            body = {"stateRequests": [{"entityId": d.native_id, "entityType": d.entity_type} for d in devices]}
            by_native = parse_states(self._call("POST", "/api/phoenix/state", body))
            self._states = {d.id: by_native[d.native_id] for d in devices if d.native_id in by_native}
            self._states_at = now
        return {d.id: self._states[d.id] for d in devices if d.id in self._states}

    def control(self, device: Device, action: str, value: object = None) -> None:
        data = self._call("PUT", "/api/phoenix/state", control_body(device, action, value))
        errors = data.get("errors") if isinstance(data, dict) else None
        if errors:
            code = errors[0].get("code") if isinstance(errors[0], dict) else None
            log.warning("alexa: %s on %s: %s", action, device.name, errors)
            if code in UNREACHABLE_CODES:
                self._states[device.id] = replace(self._states.get(device.id) or State(), online=False)
                raise DeviceUnreachable(device.name)
            raise SmartHomeError(f"A Alexa não conseguiu mudar {device.name} ({code or 'erro'})")
        self._states[device.id] = applied(self._states.get(device.id) or State(), device, action, value)
        self._states_at = self.amazon.clock()

    def _ready(self) -> Account:
        if not self.account.refresh_token:
            raise SmartHomeError(SIGN_IN_FIRST, 409)
        if self.account.needs_sign_in:
            raise SmartHomeError(SIGN_IN_AGAIN, 409)
        if self.amazon.needs_renewal(self.account):
            self._renew()
        return self.account

    def _renew(self) -> None:
        try:
            self.amazon.renew(self.account)
        except AccountError as exc:
            raise SmartHomeError(str(exc), 409 if self.account.needs_sign_in else 502) from exc

    def _call(self, method: str, path: str, body: dict | None = None):
        account = self._ready()
        data = json.dumps(body).encode() if body is not None else None
        for attempt in (1, 2):
            try:
                answer = self.amazon.send(method, f"https://{account.api_host}{path}", alexa_headers(account), data)
            except AccountError as exc:
                raise SmartHomeError(str(exc)) from exc
            if answer.status in (401, 403) and attempt == 1:
                log.info("alexa: answered %s; renewing the cookies", answer.status)
                self._renew()
                continue
            if answer.status >= 400:
                log.warning("alexa: %s %s -> HTTP %s %s", method, path, answer.status, answer.body[:300])
                raise SmartHomeError("A Alexa recusou o pedido. Tente de novo; se continuar, entre de novo na conta.")
            return answer.json()
        raise SmartHomeError("A Alexa recusou o acesso. Entre de novo na conta no MyLinux do PC.", 409)
