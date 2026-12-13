from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from dataclasses import fields as dataclass_fields
from typing import ClassVar

from mylinux.smarthome.providers.base import (
    FAN,
    LIGHT,
    OTHER,
    PLUG,
    SWITCH,
    TURN_ON,
    Device,
    Field,
    SmartHomeError,
    State,
)
from mylinux.smarthome.providers.http_json import request
from mylinux.smarthome.providers.recent import STATES_MAX_AGE_S, Recent
from mylinux.smarthome.providers.values import checked_action, checked_values, http_url, resolve_toggle

DEVICE_KINDS = {"light": LIGHT, "plug": PLUG, "switch": SWITCH, "fan": FAN, "other": OTHER}
METHODS = ("GET", "POST")
NATIVE_ID = "main"
ON_WORDS = frozenset({"on", "true", "1", "yes"})
URL_LABELS = {
    "on_url": "Endereço para ligar",
    "off_url": "Endereço para desligar",
    "state_url": "Endereço do estado",
}


@dataclass(frozen=True)
class WebhookSettings:
    name: str
    device_kind: str
    on_url: str
    off_url: str
    method: str = "GET"
    body: str = ""
    state_url: str = ""
    state_key: str = ""


class Webhook:
    kind: ClassVar[str] = "webhook"
    title: ClassVar[str] = "Webhook"
    fields: ClassVar[tuple[Field, ...]] = (
        Field("name", "Nome", placeholder="Luz da varanda"),
        Field("kind", "Tipo", kind="choice", choices=(
            ("light", "Lâmpada"), ("plug", "Tomada"), ("switch", "Interruptor"), ("fan", "Ventilador"),
            ("other", "Outro"),
        )),
        Field("on_url", URL_LABELS["on_url"], placeholder="http://aparelho.local/ligar"),
        Field("off_url", URL_LABELS["off_url"], placeholder="http://aparelho.local/desligar"),
        Field("method", "Método", kind="choice", choices=tuple((method, method) for method in METHODS)),
        Field("body", "Corpo do pedido (só POST)", required=False, placeholder='{"on": true}'),
        Field("state_url", URL_LABELS["state_url"], required=False, placeholder="http://aparelho.local/estado"),
        Field("state_key", "Chave do estado no JSON", required=False, placeholder="on"),
    )

    def __init__(self, provider_id: str, settings: WebhookSettings) -> None:
        self.id = provider_id
        self.name = settings.name
        self.settings = settings
        self._last_on: bool | None = None
        self._remote_on = Recent(self._read_on)

    @classmethod
    def create(cls, provider_id: str, values: dict) -> Webhook:
        checked = checked_values(cls.fields, values)
        for name, label in URL_LABELS.items():
            if checked[name]:
                http_url(checked[name], label)
        if checked["body"] and checked["method"] != "POST":
            raise SmartHomeError("O corpo do pedido só é enviado com o método POST.", 400)
        provider = cls(provider_id, WebhookSettings(
            name=checked["name"], device_kind=checked["kind"], on_url=checked["on_url"],
            off_url=checked["off_url"], method=checked["method"], body=checked["body"],
            state_url=checked["state_url"], state_key=checked["state_key"],
        ))
        if provider.settings.state_url:
            provider._remote_on.get(STATES_MAX_AGE_S, fresh=True)
        return provider

    @classmethod
    def from_config(cls, data: dict) -> Webhook:
        names = [item.name for item in dataclass_fields(WebhookSettings)]
        return cls(data["id"], WebhookSettings(**{name: data[name] for name in names if name in data}))

    def to_config(self) -> dict:
        return {"id": self.id, **asdict(self.settings)}

    def devices(self, fresh: bool = False) -> list[Device]:
        return [self._device()]

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]:
        device = self._device()
        if all(item.id != device.id for item in devices):
            return {}
        if not self.settings.state_url:
            return {device.id: State(on=self._last_on)}
        try:
            return {device.id: State(on=self._remote_on.get(STATES_MAX_AGE_S, fresh))}
        except SmartHomeError:
            return {device.id: State(online=False)}

    def control(self, device: Device, action: str, value: object = None) -> None:
        checked_action(device, action, value)
        action = resolve_toggle(self, device, action)
        turning_on = action == TURN_ON
        try:
            self._send(self.settings.on_url if turning_on else self.settings.off_url)
        finally:
            self._remote_on.forget()
        self._last_on = turning_on

    def _device(self) -> Device:
        return Device(
            id=f"{self.id}:{NATIVE_ID}",
            name=self.settings.name,
            kind=DEVICE_KINDS.get(self.settings.device_kind, OTHER),
            provider=self.id,
        )

    def _source(self) -> str:
        return f"de {self.settings.name}"

    def _send(self, url: str) -> None:
        if self.settings.method != "POST":
            request("GET", url, source=self._source())
            return
        body = self.settings.body.encode()
        headers = {"Content-Type": content_type(self.settings.body)} if body else {}
        request("POST", url, source=self._source(), body=body, headers=headers)

    def _read_on(self) -> bool | None:
        raw = request("GET", self.settings.state_url, source=self._source())
        return reported_on(raw, self.settings.state_key)


def content_type(body: str) -> str:
    try:
        json.loads(body)
    except ValueError:
        return "text/plain; charset=utf-8"
    return "application/json"


def reported_on(raw: bytes, key: str) -> bool | None:
    text = raw.decode("utf-8", "replace").strip()
    try:
        data = json.loads(text)
    except ValueError:
        data = text
    if key:
        if not isinstance(data, dict) or key not in data:
            return None
        data = data[key]
    return switch_value(data)


def switch_value(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().casefold() in ON_WORDS
    return None
