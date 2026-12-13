from __future__ import annotations

from mylinux.smarthome import colors
from mylinux.smarthome.providers.base import (
    AIR_CONDITIONER,
    FAN,
    LIGHT,
    PLUG,
    SWITCH,
    THERMOSTAT,
    TV,
    Device,
    State,
)

KIND_LABELS = {LIGHT: "Lâmpada", PLUG: "Tomada", SWITCH: "Interruptor", FAN: "Ventilador", TV: "TV",
               AIR_CONDITIONER: "Ar-condicionado", THERMOSTAT: "Termostato"}


def kind_label(kind: str) -> str:
    return KIND_LABELS.get(kind, "Aparelho")


def choices() -> dict:
    return {
        "colors": [{"id": c[0], "name": c[1], "hex": c[2]} for c in colors.QUICK],
        "palette": [{"id": c[0], "name": c[1], "hex": c[2]} for c in colors.PALETTE],
        "whites": [{"id": w[0], "name": w[1], "kelvin": w[2], "hex": w[3]} for w in colors.WHITES],
    }


def _temperature(device: Device, state: State) -> dict | None:
    if not device.temperature and state.temperature is None:
        return None
    low, high = device.temperature_range
    return {"target": state.target, "ambient": state.temperature, "min": low, "max": high}


def _modes(device: Device, state: State) -> list[dict]:
    return [{"id": mode.instance, "name": mode.label, "current": state.modes.get(mode.instance),
             "options": [{"id": value, "name": label} for value, label in mode.options]}
            for mode in device.modes]


def device_item(device: Device, state: State) -> dict:
    color_name = colors.nearest(state.color) if state.color else None
    return {
        "id": device.id,
        "name": device.name,
        "type": device.kind,
        "typeName": kind_label(device.kind),
        "manufacturer": device.manufacturer,
        "capabilities": {"brightness": device.brightness, "color": device.color, "white": device.white,
                         "temperature": device.temperature, "modes": bool(device.modes)},
        "on": state.on,
        "brightness": state.brightness,
        "color": colors.dot(color_name) if color_name else None,
        "colorName": color_name,
        "colorLabel": colors.label(color_name) if color_name else None,
        "kelvin": state.white,
        "reachable": state.online,
        "temperature": _temperature(device, state),
        "modes": _modes(device, state),
    }


def _degrees(value: float) -> str:
    return f"{value:.0f} °C" if float(value).is_integer() else f"{value:.1f} °C".replace(".", ",")


def _details(item: dict) -> list[str]:
    details = []
    if item["brightness"] is not None and item["capabilities"]["brightness"]:
        details.append(f"{item['brightness']}%")
    if item["color"]:
        details.append(item.get("colorLabel") or "Colorida")
    elif item["kelvin"]:
        details.append(f"Branco {item['kelvin']} K")
    target = (item.get("temperature") or {}).get("target")
    if target is not None:
        details.append(_degrees(target))
    for mode in item.get("modes") or []:
        label = next((o["name"] for o in mode["options"] if o["id"] == mode["current"]), None)
        if label:
            details.append(label)
    return details


def _power(item: dict) -> list[str]:
    light = item["type"] == LIGHT
    if not item["reachable"]:
        return ["Não responde"]
    if item["on"] is None:
        return ["Sem estado"]
    if not item["on"]:
        return ["Desligada" if light else "Desligado"]
    return ["Acesa" if light else "Ligado", *_details(item)]


def summary(item: dict) -> str:
    parts = [item["typeName"], *_power(item)]
    ambient = (item.get("temperature") or {}).get("ambient")
    if item["reachable"] and ambient is not None:
        parts.append(f"sala {_degrees(ambient)}")
    return " · ".join(parts)
