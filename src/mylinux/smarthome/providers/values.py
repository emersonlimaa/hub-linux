from __future__ import annotations

import math
import re
import unicodedata
from typing import Callable
from urllib.parse import urlsplit

from mylinux.smarthome.providers.base import (
    ACTIONS,
    BRIGHTNESS,
    COLOR,
    MODE,
    TEMPERATURE,
    TOGGLE,
    TURN_OFF,
    TURN_ON,
    WHITE,
    WHITE_RANGE_K,
    Device,
    Field,
    Provider,
    SmartHomeError,
)
from mylinux.smarthome.providers.color_space import HEX_COLOR, rgb_of

POWER_ACTIONS = (TURN_ON, TURN_OFF, TOGGLE)
ACCEPTED_KELVIN = (1000, 12000)
HOST_NAME = re.compile(r"[A-Za-z0-9.\-]+(:\d{1,5})?|\[[0-9A-Fa-f:]+\](:\d{1,5})?")
MISSING_CAPABILITY = {
    BRIGHTNESS: ("brightness", "{name} não tem brilho."),
    COLOR: ("color", "{name} não muda de cor."),
    WHITE: ("white", "{name} não muda o tom do branco."),
    TEMPERATURE: ("temperature", "{name} não tem temperatura."),
    MODE: ("modes", "{name} não tem modos."),
}


def checked_values(fields: tuple[Field, ...], values: dict) -> dict[str, str]:
    checked: dict[str, str] = {}
    for field in fields:
        text = _text(values.get(field.name))
        if not text and field.required:
            raise SmartHomeError(f"Preencha o campo {field.label}.", 400)
        if text and field.choices and text not in {choice for choice, _label in field.choices}:
            raise SmartHomeError(f"Escolha uma opção válida em {field.label}.", 400)
        checked[field.name] = text
    return checked


def http_url(text: str, label: str) -> str:
    try:
        parts = urlsplit(text)
        valid = parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        valid = False
    if not valid:
        raise SmartHomeError(f"{label}: use um endereço que comece com http:// ou https://.", 400)
    return text


def host_name(text: str, label: str) -> str:
    host = text.strip().removeprefix("http://").removeprefix("https://").rstrip("/")
    if not HOST_NAME.fullmatch(host):
        raise SmartHomeError(f"{label}: use só o IP ou o nome do aparelho na rede.", 400)
    return host


def native_id(provider_id: str, device: Device) -> str | None:
    prefix = f"{provider_id}:"
    return device.id.removeprefix(prefix) if device.id.startswith(prefix) else None


def checked_action(device: Device, action: str, value: object) -> object:
    if action not in ACTIONS:
        raise SmartHomeError(f"Ação desconhecida: {action}.", 400)
    if action in POWER_ACTIONS:
        if not device.power:
            raise SmartHomeError(f"{device.name} não liga nem desliga.", 400)
        return None
    capability, message = MISSING_CAPABILITY[action]
    if not getattr(device, capability):
        raise SmartHomeError(message.format(name=device.name), 400)
    return VALUE_PARSERS[action](device, value)


def resolve_toggle(provider: Provider, device: Device, action: str) -> str:
    if action != TOGGLE:
        return action
    state = provider.states([device], fresh=True).get(device.id)
    return TURN_OFF if state is not None and state.on else TURN_ON


def brightness_percent(_device: Device, value: object) -> int:
    number = _number(value)
    if number is None or not 0 <= number <= 100:
        raise SmartHomeError("O brilho vai de 0 a 100.", 400)
    return round(number)


def color_rgb(_device: Device, value: object) -> tuple[int, int, int]:
    if not isinstance(value, str) or HEX_COLOR.fullmatch(value.strip()) is None:
        raise SmartHomeError("Cor inválida: use #rrggbb.", 400)
    return rgb_of(value)


def white_kelvin(_device: Device, value: object) -> int:
    number = _number(value)
    low, high = WHITE_RANGE_K
    if number is None or not ACCEPTED_KELVIN[0] <= number <= ACCEPTED_KELVIN[1]:
        raise SmartHomeError(f"O branco vai de {low} a {high} K.", 400)
    return round(min(high, max(low, number)))


def temperature_celsius(device: Device, value: object) -> float:
    number = _number(value)
    low, high = device.temperature_range
    if number is None or not low <= number <= high:
        raise SmartHomeError(f"A temperatura vai de {low} a {high} °C.", 400)
    return round(number, 1)


def mode_choice(device: Device, value: object) -> tuple[str, str]:
    choices = [(mode.instance, option, label) for mode in device.modes for option, label in mode.options]
    for instance, option, _label in choices:
        if value == option:
            return instance, option
    wanted = _folded(value) if isinstance(value, str) else ""
    for instance, option, label in choices:
        if wanted and _folded(label) == wanted:
            return instance, option
    names = ", ".join(label.lower() for _instance, _option, label in choices)
    raise SmartHomeError(f"Modo desconhecido (vale {names}).", 400)


VALUE_PARSERS: dict[str, Callable[[Device, object], object]] = {
    BRIGHTNESS: brightness_percent,
    COLOR: color_rgb,
    WHITE: white_kelvin,
    TEMPERATURE: temperature_celsius,
    MODE: mode_choice,
}


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str):
        try:
            number = float(value.strip().replace(",", "."))
        except ValueError:
            return None
    else:
        return None
    return number if math.isfinite(number) else None


def _folded(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return " ".join(plain.casefold().replace("-", " ").split())
