from __future__ import annotations

import shutil
import socket
import subprocess
from typing import ClassVar

from mylinux.smarthome.providers.base import (
    BRIGHTNESS,
    COLOR,
    LIGHT,
    PLUG,
    TURN_OFF,
    TURN_ON,
    WHITE,
    Device,
    Field,
    SmartHomeError,
    State,
)
from mylinux.smarthome.providers.color_space import hex_of, kelvin_of, mired_of, rgb_of_xy, xy_of
from mylinux.smarthome.providers.http_json import TIMEOUT_S, request_json, unexpected_message
from mylinux.smarthome.providers.recent import DEVICES_MAX_AGE_S, STATES_MAX_AGE_S, Recent
from mylinux.smarthome.providers.values import (
    checked_action,
    checked_values,
    host_name,
    native_id,
    resolve_toggle,
)

SOURCE = "da ponte Hue"
DISCOVERY_URL = "https://discovery.meethue.com/"
MDNS_COMMAND = ("avahi-browse", "-rpt", "_hue._tcp")
APP_NAME = "mylinux"
DEVICE_NAME_LIMIT = 19
LINK_BUTTON_NOT_PRESSED = 101
UNAUTHORIZED_USER = 1
BRIGHTNESS_MAX = 254
MIRED_RANGE = (153, 500)


class Hue:
    kind: ClassVar[str] = "hue"
    title: ClassVar[str] = "Philips Hue"
    fields: ClassVar[tuple[Field, ...]] = (
        Field("host", "IP da ponte", placeholder="192.168.0.10"),
    )

    def __init__(self, provider_id: str, host: str, key: str) -> None:
        self.id = provider_id
        self.name = self.title
        self.host = host
        self.key = key
        self._lights = Recent(self._read_lights)

    @classmethod
    def create(cls, provider_id: str, values: dict) -> Hue:
        host = host_name(checked_values(cls.fields, values)["host"], "IP da ponte")
        provider = cls(provider_id, host, register(host))
        provider.devices(fresh=True)
        return provider

    @classmethod
    def from_config(cls, data: dict) -> Hue:
        return cls(data["id"], data["host"], data["key"])

    @classmethod
    def discover(cls) -> list[str]:
        return mdns_bridges() or cloud_bridges()

    def to_config(self) -> dict:
        return {"id": self.id, "host": self.host, "key": self.key}

    def devices(self, fresh: bool = False) -> list[Device]:
        lights = self._lights.get(DEVICES_MAX_AGE_S, fresh)
        return [light_device(self.id, number, light) for number, light in lights.items()]

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]:
        lights = self._lights.get(STATES_MAX_AGE_S, fresh)
        states: dict[str, State] = {}
        for device in devices:
            number = native_id(self.id, device)
            if number is not None:
                light = lights.get(number)
                states[device.id] = light_state(light) if light else State(online=False)
        return states

    def control(self, device: Device, action: str, value: object = None) -> None:
        value = checked_action(device, action, value)
        action = resolve_toggle(self, device, action)
        number = device.id.removeprefix(f"{self.id}:")
        body = light_command(action, value, self._mired_range(number) if action == WHITE else MIRED_RANGE)
        try:
            answer = self._api("PUT", f"/lights/{number}/state", body)
        finally:
            self._lights.forget()
        failure = first_failure(answer)
        if failure is not None:
            raise bridge_error(failure, f"A ponte Hue não conseguiu mudar {device.name}.")

    def _mired_range(self, number: str) -> tuple[int, int]:
        light = self._lights.get(DEVICES_MAX_AGE_S).get(number) or {}
        limits = ((light.get("capabilities") or {}).get("control") or {}).get("ct") or {}
        low, high = limits.get("min"), limits.get("max")
        if isinstance(low, int) and isinstance(high, int) and 0 < low < high:
            return low, high
        return MIRED_RANGE

    def _read_lights(self) -> dict[str, dict]:
        answer = self._api("GET", "/lights")
        if isinstance(answer, list):
            raise bridge_error(answer[0] if answer else None, unexpected_message(SOURCE))
        if not isinstance(answer, dict):
            raise SmartHomeError(unexpected_message(SOURCE))
        return {number: light for number, light in answer.items()
                if isinstance(light, dict) and isinstance(light.get("state"), dict)}

    def _api(self, method: str, path: str, payload: object = None) -> object:
        return request_json(method, f"http://{self.host}/api/{self.key}{path}", source=SOURCE, payload=payload)


def register(host: str) -> str:
    device_name = socket.gethostname()[:DEVICE_NAME_LIMIT] or "pc"
    answer = request_json("POST", f"http://{host}/api", source=SOURCE,
                          payload={"devicetype": f"{APP_NAME}#{device_name}"})
    entry = answer[0] if isinstance(answer, list) and answer else None
    success = entry.get("success") if isinstance(entry, dict) else None
    key = success.get("username") if isinstance(success, dict) else None
    if isinstance(key, str) and key:
        return key
    raise bridge_error(entry, "A ponte Hue recusou o cadastro do MyLinux.")


def first_failure(answer: object) -> dict | None:
    entries = answer if isinstance(answer, list) else []
    return next((entry for entry in entries if isinstance(entry, dict) and "error" in entry), None)


def bridge_error(entry: object, fallback: str) -> SmartHomeError:
    error = entry.get("error") if isinstance(entry, dict) else None
    code = error.get("type") if isinstance(error, dict) else None
    if code == LINK_BUTTON_NOT_PRESSED:
        return SmartHomeError("Aperte o botão da ponte Hue e tente de novo.", 409)
    if code == UNAUTHORIZED_USER:
        return SmartHomeError("A ponte Hue não reconhece mais o MyLinux. Remova a ponte e adicione de novo.", 409)
    return SmartHomeError(fallback)


def light_device(provider_id: str, number: str, light: dict) -> Device:
    state = light["state"]
    name = light.get("name")
    return Device(
        id=f"{provider_id}:{number}",
        name=name if isinstance(name, str) and name else f"Hue {number}",
        kind=PLUG if "plug" in str(light.get("type", "")).lower() else LIGHT,
        provider=provider_id,
        brightness="bri" in state,
        color="xy" in state,
        white="ct" in state,
    )


def light_state(light: dict) -> State:
    raw = light["state"]
    on = raw.get("on")
    state = State(on=on if isinstance(on, bool) else None, online=raw.get("reachable") is not False)
    brightness = raw.get("bri")
    if isinstance(brightness, int):
        state.brightness = round(brightness * 100 / BRIGHTNESS_MAX)
    xy = raw.get("xy")
    mired = raw.get("ct")
    if raw.get("colormode") in ("xy", "hs") and isinstance(xy, list) and len(xy) == 2:
        state.color = hex_of(*rgb_of_xy(*xy))
    elif raw.get("colormode") == "ct" and isinstance(mired, int) and mired > 0:
        state.white = kelvin_of(mired)
    return state


def light_command(action: str, value: object, mired_range: tuple[int, int]) -> dict:
    if action == TURN_ON:
        return {"on": True}
    if action == TURN_OFF or (action == BRIGHTNESS and value == 0):
        return {"on": False}
    if action == BRIGHTNESS:
        return {"on": True, "bri": max(1, round(value * BRIGHTNESS_MAX / 100))}
    if action == COLOR:
        return {"on": True, "xy": list(xy_of(value))}
    low, high = mired_range
    return {"on": True, "ct": min(high, max(low, mired_of(value)))}


def mdns_bridges() -> list[str]:
    if shutil.which(MDNS_COMMAND[0]) is None:
        return []
    try:
        result = subprocess.run(MDNS_COMMAND, capture_output=True, text=True, timeout=TIMEOUT_S, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    hosts = []
    for line in result.stdout.splitlines():
        parts = line.split(";")
        if len(parts) > 8 and parts[0] == "=" and parts[2] == "IPv4" and parts[7]:
            hosts.append(parts[7])
    return list(dict.fromkeys(hosts))


def cloud_bridges() -> list[str]:
    try:
        answer = request_json("GET", DISCOVERY_URL, source="do serviço de descoberta da Hue")
    except SmartHomeError:
        return []
    if not isinstance(answer, list):
        return []
    hosts = [entry.get("internalipaddress") for entry in answer if isinstance(entry, dict)]
    return list(dict.fromkeys(host for host in hosts if isinstance(host, str) and host))
