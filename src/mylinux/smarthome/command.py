from __future__ import annotations

import re

from mylinux.smarthome import colors
from mylinux.smarthome.providers.base import (
    BRIGHTNESS,
    COLOR,
    LIGHT,
    MODE,
    TEMPERATURE,
    TURN_OFF,
    TURN_ON,
    Device,
    SmartHomeError,
)
from mylinux.smarthome.registry import find_mode, mode_label
from mylinux.smarthome.text import fold

ON = ("acende", "acenda", "acender", "liga", "ligue", "ligar")
OFF = ("apaga", "apague", "apagar", "desliga", "desligue", "desligar")
SET = ("deixa", "deixe", "poe", "ponha", "coloca", "coloque", "muda", "mude")
ARTICLES = r"(?:a |o |as |os |da |do )?"
ALL_LIGHTS = {"as luzes", "luzes", "todas as luzes", "todas as lampadas", "as lampadas", "tudo", "a casa toda"}

_SET = "|".join(SET)
_SWITCH = re.compile(rf"^(?P<verb>{'|'.join(ON + OFF)}) {ARTICLES}(?P<target>.+)$")
_LEVEL = re.compile(rf"^(?:{_SET}) {ARTICLES}(?P<target>.+?) (?:em|no|na|a|pra|para) (?P<n>\d{{1,3}}) ?(?:%|por cento)?$")
_COLOR_NAMES = sorted({v for c in colors.PALETTE for v in (fold(c[1]), fold(c[1]).replace("-", " "))},
                      key=len, reverse=True)
_COLOR = re.compile(rf"^(?:{_SET}) {ARTICLES}(?P<target>.+?) (?:de|em|no|pra|para) "
                    rf"(?P<color>{'|'.join(re.escape(n) for n in _COLOR_NAMES)})$")
_DEGREES = re.compile(rf"^(?:(?:{_SET}) )?{ARTICLES}(?:temperatura d[oa] )?(?P<target>.+?) (?:em|a|pra|para|no|na) "
                      r"(?P<n>\d{2}) ?(?:graus|°c?|ºc?)$")
_TEMPERATURE = re.compile(rf"^(?:{_SET}) {ARTICLES}temperatura d[oa] (?P<target>.+?) (?:em|a|pra|para) (?P<n>\d{{2}})$")
_MODE = re.compile(rf"^(?:{_SET}) {ARTICLES}(?P<target>.+?) (?:no|na|em|pra|para) (?:modo )?(?P<mode>[a-z][a-z -]*)$")


def parse(text: str) -> tuple[str, str, str | None] | None:
    phrase = re.sub(r"^(?:por favor,? )", "", fold(text).rstrip(".!? "))
    if m := _DEGREES.match(phrase) or _TEMPERATURE.match(phrase):
        return TEMPERATURE, m["target"], m["n"]
    if m := _LEVEL.match(phrase):
        return BRIGHTNESS, m["target"], m["n"]
    if m := _COLOR.match(phrase):
        return COLOR, m["target"], m["color"]
    if m := _MODE.match(phrase):
        return MODE, m["target"], m["mode"]
    if m := _SWITCH.match(phrase):
        return (TURN_ON if m["verb"] in ON else TURN_OFF), m["target"], None
    return None


def run(smarthome, text: str) -> dict | None:
    found = parse(text)
    if found is None or not smarthome.is_linked():
        return None
    return execute(smarthome, *found)


def _all_lights(smarthome, action: str) -> dict | None:
    from mylinux.ask.store import FAILED, OPENED

    lights = [d for d in smarthome.devices() if d.kind == LIGHT]
    if not lights:
        return None
    done, failed = [], []
    for device in lights:
        try:
            smarthome.control(device.id, action)
            done.append(device.name)
        except SmartHomeError:
            failed.append(device.name)
    reply = f"{'Acesas' if action == TURN_ON else 'Apagadas'}: {', '.join(done)}" if done else "Nenhuma luz respondeu"
    if failed:
        reply += f". Não responderam: {', '.join(failed)}"
    return {"state": OPENED if done else FAILED, "reply": reply, "opened": done}


def _reply(device: Device, item: dict, action: str, value: str | None) -> str:
    light = device.kind == LIGHT
    if action == TURN_ON:
        return f"{item['name']} {'acesa' if light else 'ligado'}"
    if action == TURN_OFF:
        return f"{item['name']} {'apagada' if light else 'desligado'}"
    if action == BRIGHTNESS:
        return f"{item['name']} em {item['brightness']}%"
    if action == TEMPERATURE:
        return f"{item['name']} em {int(float(value))} °C"
    if action == MODE:
        return f"{item['name']}: {mode_label(device, find_mode(device, value)[1])}"
    return f"{item['name']} em {value}"


def execute(smarthome, action: str, target: str, value: str | None) -> dict | None:
    from mylinux.ask.store import FAILED, NOTHING, OPENED

    try:
        if target in ALL_LIGHTS and action in (TURN_ON, TURN_OFF):
            return _all_lights(smarthome, action)
        try:
            device = smarthome.find(target)
        except SmartHomeError as exc:
            if exc.status == 404:
                return None
            return {"state": NOTHING, "reply": str(exc)}
        if action == BRIGHTNESS and device.temperature and not device.brightness:
            action = TEMPERATURE
        if action == MODE and find_mode(device, value) is None:
            return None
        item = smarthome.control(device.id, action, value)
    except SmartHomeError as exc:
        return {"state": FAILED, "reply": str(exc)}
    return {"state": OPENED, "reply": _reply(device, item, action, value), "opened": [item["name"]]}
