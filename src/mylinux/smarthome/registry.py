from __future__ import annotations

import logging
import secrets
import threading
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

from mylinux.smarthome import colors, items, store
from mylinux.smarthome.providers import KINDS, load_kind
from mylinux.smarthome.providers.base import (
    ACTIONS,
    BRIGHTNESS,
    COLOR,
    LIGHT,
    MODE,
    TEMPERATURE,
    TOGGLE,
    TURN_OFF,
    TURN_ON,
    WHITE,
    Device,
    DeviceUnreachable,
    Field,
    Provider,
    SmartHomeError,
    State,
    applied,
)
from mylinux.smarthome.text import fold, fold_words

log = logging.getLogger("mylinux")

ALEXA = "alexa"
NO_PROVIDERS = "Nenhum dispositivo conectado. Adicione um na página Casa do MyLinux no PC."
KIND_UNAVAILABLE = "Esse tipo de dispositivo não está disponível neste PC."
_UNREAD = object()


class ProviderKind(NamedTuple):
    kind: str
    title: str
    fields: tuple[Field, ...]


def find_mode(device: Device, value: object) -> tuple[str, str] | None:
    if not isinstance(value, str):
        return None
    instance = device.mode_instance(value)
    if instance is not None:
        return instance, value
    wanted = fold(value)
    found = [(mode.instance, option) for mode in device.modes for option, label in mode.options
             if fold(label) == wanted]
    return found[0] if len(found) == 1 else None


def mode_label(device: Device, option: str) -> str:
    return next((label for mode in device.modes for value, label in mode.options if value == option), option)


def _brightness(device: Device, value: object) -> int:
    if not device.brightness:
        raise SmartHomeError(f"{device.name} não tem brilho", 400)
    try:
        level = int(value)
    except (TypeError, ValueError):
        raise SmartHomeError("brilho vai de 1 a 100", 400) from None
    if not 1 <= level <= 100:
        raise SmartHomeError("brilho vai de 1 a 100", 400)
    return level


def _color(device: Device, value: object) -> str:
    if not device.color:
        raise SmartHomeError(f"{device.name} não muda de cor", 400)
    hex_color = colors.hex_of(value)
    if hex_color is None:
        names = ", ".join(c[1].lower() for c in colors.PALETTE)
        raise SmartHomeError(f"cor desconhecida (vale {names}, um nome de cor em inglês ou #rrggbb)", 400)
    return hex_color


def _white(device: Device, value: object) -> int:
    if not device.white:
        raise SmartHomeError(f"{device.name} não muda o tom do branco", 400)
    kelvin = colors.white_kelvin(value)
    if kelvin is None or not colors.WHITES[0][2] <= kelvin <= colors.WHITES[-1][2]:
        names = ", ".join(w[1].lower() for w in colors.WHITES)
        raise SmartHomeError(f"tom de branco desconhecido (vale {names})", 400)
    return kelvin


def _temperature(device: Device, value: object) -> float:
    if not device.temperature:
        raise SmartHomeError(f"{device.name} não tem temperatura", 400)
    low, high = device.temperature_range
    out_of_range = SmartHomeError(f"temperatura vai de {low} a {high} °C", 400)
    try:
        degrees = round(float(str(value).replace(",", ".")), 1)
        whole = round(degrees)
    except (TypeError, ValueError, OverflowError):
        raise out_of_range from None
    if not low <= whole <= high:
        raise out_of_range
    return degrees


def _mode(device: Device, value: object) -> str:
    if not device.modes:
        raise SmartHomeError(f"{device.name} não tem modos", 400)
    found = find_mode(device, value)
    if found is None:
        names = ", ".join(label.lower() for mode in device.modes for _value, label in mode.options)
        raise SmartHomeError(f"modo desconhecido (vale {names})", 400)
    return found[1]


NORMALIZERS = {BRIGHTNESS: _brightness, COLOR: _color, WHITE: _white, TEMPERATURE: _temperature, MODE: _mode}


def normalized(device: Device, action: str, value: object) -> object:
    if action in (TURN_ON, TURN_OFF):
        return None
    normalize = NORMALIZERS.get(action)
    if normalize is None:
        raise SmartHomeError(f"ação desconhecida: {action}", 400)
    return normalize(device, value)


def _match(devices: list[Device], wanted: str) -> Device | None:
    for device in devices:
        if device.id == wanted:
            return device
    target = fold_words(wanted)
    exact = [d for d in devices if fold_words(d.name) == target]
    words = [d for d in devices if target and f" {target} " in f" {fold_words(d.name)} "]
    partial = [d for d in devices if target and target in fold_words(d.name)]
    found = exact or words or partial
    if len(found) > 1:
        raise SmartHomeError(f"Mais de um aparelho com \"{wanted}\": {', '.join(d.name for d in found)}", 400)
    return found[0] if found else None


def _sorted(devices: list[Device]) -> list[Device]:
    return sorted(devices, key=lambda d: (d.kind != LIGHT, d.name.casefold()))


def _needs_sign_in(provider: Provider) -> bool:
    return bool(getattr(provider, "needs_sign_in", False))


def _guarded(provider: Provider, call, *args):
    try:
        return call(*args)
    except SmartHomeError:
        raise
    except Exception as exc:
        log.exception("smarthome: %s (%s) failed", provider.id, provider.kind)
        raise SmartHomeError(f"{provider.name} não respondeu como esperado.") from exc


class SmartHome:
    def __init__(self, path: Path | None = None, kinds: dict[str, str | type] | None = None) -> None:
        self._path = path
        self._kinds: dict[str, str | type] = dict(KINDS if kinds is None else kinds)
        self._classes: dict[str, type | None] = {}
        self._lock = threading.RLock()
        self._provider_locks: dict[str, threading.RLock] = {}
        self._entries: dict[str, dict] = {}
        self._providers: dict[str, Provider] = {}
        self._stamp: object = _UNREAD
        self._last_devices: dict[str, list[Device]] = {}
        self._states: dict[str, State] = {}

    def _file(self) -> Path:
        return self._path or store.providers_path()

    def kind_class(self, kind: str) -> type | None:
        with self._lock:
            if kind not in self._classes:
                spec = self._kinds.get(kind)
                self._classes[kind] = load_kind(spec) if isinstance(spec, str) else spec
            return self._classes[kind]

    def _sync(self) -> None:
        with self._lock:
            current = store.stamp(self._file())
            if current == self._stamp:
                return
            self._stamp = current
            entries: dict[str, dict] = {}
            providers: dict[str, Provider] = {}
            for index, entry in enumerate(store.read(self._file()) if current is not None else []):
                provider = self._restore(entry)
                key = provider.id if provider is not None else str(entry["config"].get("id") or f"entry-{index}")
                entries[key] = entry
                if provider is not None:
                    providers[key] = provider
            for provider_id, provider in self._providers.items():
                if providers.get(provider_id) is not provider:
                    self._forget(provider_id)
            self._entries, self._providers = entries, providers

    def _restore(self, entry: dict) -> Provider | None:
        current = self._providers.get(str(entry["config"].get("id")))
        if current is not None and current.kind == entry["kind"] and self._entries.get(current.id) == entry:
            return current
        cls = self.kind_class(entry["kind"])
        if cls is None:
            return None
        try:
            return cls.from_config(entry["config"])
        except Exception:  # noqa: BLE001
            log.exception("smarthome: could not load a %s connection", entry["kind"])
            return None

    def _write(self) -> None:
        store.write(self._file(), list(self._entries.values()))
        self._stamp = store.stamp(self._file())

    def _forget(self, provider_id: str) -> None:
        for device in self._last_devices.pop(provider_id, []):
            self._states.pop(device.id, None)

    def _persist(self, provider: Provider) -> None:
        entry = {"kind": provider.kind, "config": provider.to_config()}
        with self._lock:
            if self._entries.get(provider.id) == entry:
                return
            self._sync()
            if self._providers.get(provider.id) is not provider:
                return
            self._entries[provider.id] = entry
            self._write()

    def _install(self, provider: Provider) -> None:
        with self._lock:
            self._sync()
            self._forget(provider.id)
            self._providers[provider.id] = provider
            self._entries[provider.id] = {"kind": provider.kind, "config": provider.to_config()}
            self._write()

    def _new_id(self, kind: str) -> str:
        with self._lock:
            while True:
                candidate = f"{kind}-{secrets.token_hex(3)}"
                if candidate not in self._entries:
                    return candidate

    def _provider(self, provider_id: str) -> Provider | None:
        with self._lock:
            return self._providers.get(provider_id)

    def _lock_of(self, provider: Provider) -> threading.RLock:
        with self._lock:
            return self._provider_locks.setdefault(provider.id, threading.RLock())

    def provider_kinds(self) -> list[ProviderKind]:
        found = []
        for kind in self._kinds:
            cls = self.kind_class(kind)
            if cls is not None:
                found.append(ProviderKind(kind, cls.title, tuple(cls.fields)))
        return found

    def providers(self) -> list[Provider]:
        self._sync()
        with self._lock:
            return list(self._providers.values())

    def add_provider(self, kind: str, values: dict, replacing: str | None = None) -> Provider:
        cls = self.kind_class(kind)
        if cls is None:
            raise SmartHomeError(KIND_UNAVAILABLE, 400)
        provider_id = replacing or self._new_id(kind)
        try:
            provider = cls.create(provider_id, values)
        except SmartHomeError:
            raise
        except Exception as exc:
            log.exception("smarthome: could not create a %s connection", kind)
            raise SmartHomeError(f"Não deu para conectar: {exc}") from exc
        self._install(provider)
        return provider

    def remove_provider(self, provider_id: str) -> None:
        with self._lock:
            self._sync()
            if self._entries.pop(provider_id, None) is None:
                return
            self._providers.pop(provider_id, None)
            self._forget(provider_id)
            self._write()

    def _alexa(self) -> Provider | None:
        return next((p for p in self.providers() if p.kind == ALEXA), None)

    def _alexa_class(self) -> type:
        cls = self.kind_class(ALEXA)
        if cls is None:
            raise SmartHomeError(KIND_UNAVAILABLE, 400)
        return cls

    @property
    def amazon(self):
        return self._alexa_class().amazon

    def account(self):
        alexa = self._alexa()
        return alexa.account if alexa is not None else None

    def signed_in(self, account) -> None:
        current = self._alexa()
        self._install(self._alexa_class()(current.id if current else self._new_id(ALEXA), account))

    def sign_out(self) -> None:
        current = self._alexa()
        if current is not None:
            self.remove_provider(current.id)

    def is_linked(self) -> bool:
        return any(not _needs_sign_in(p) for p in self.providers())

    def account_summary(self) -> dict:
        account = self.account()
        summary = {"linked": self.is_linked(), "needsSignIn": False, "name": "", "domain": ""}
        if account is not None and account.refresh_token:
            summary.update(needsSignIn=account.needs_sign_in, name=account.name, domain=account.domain)
        return summary

    def _provider_devices(self, provider: Provider, fresh: bool) -> list[Device]:
        with self._lock_of(provider):
            try:
                devices = _guarded(provider, provider.devices, fresh)
            finally:
                self._persist(provider)
        with self._lock:
            self._last_devices[provider.id] = devices
        return devices

    def _gather(self, fresh: bool, listing: bool) -> tuple[list[Device], dict[str, SmartHomeError]]:
        devices: list[Device] = []
        errors: dict[str, SmartHomeError] = {}
        for provider in self.providers():
            if listing and _needs_sign_in(provider):
                continue
            try:
                devices.extend(self._provider_devices(provider, fresh))
            except SmartHomeError as exc:
                errors[provider.id] = exc
                if listing:
                    devices.extend(self._last_devices.get(provider.id, []))
        return _sorted(devices), errors

    def _read_states(self, devices: list[Device], fresh: bool) -> tuple[dict[str, State], dict[str, SmartHomeError]]:
        groups: dict[str, list[Device]] = {}
        for device in devices:
            groups.setdefault(device.provider, []).append(device)
        found: dict[str, State] = {}
        errors: dict[str, SmartHomeError] = {}
        for provider_id, group in groups.items():
            provider = self._provider(provider_id)
            if provider is None:
                continue
            try:
                with self._lock_of(provider):
                    try:
                        found.update(_guarded(provider, provider.states, group, fresh))
                    finally:
                        self._persist(provider)
            except SmartHomeError as exc:
                errors[provider_id] = exc
        with self._lock:
            self._states.update(found)
        return found, errors

    def devices(self, fresh: bool = False) -> list[Device]:
        found, errors = self._gather(fresh, listing=False)
        if errors and not found:
            raise next(iter(errors.values()))
        return found

    def states(self, devices: list[Device], fresh: bool = False) -> dict[str, State]:
        found, errors = self._read_states(devices, fresh)
        if errors:
            raise next(iter(errors.values()))
        return found

    def find(self, ident_or_name: str) -> Device:
        if not self.providers():
            raise SmartHomeError(NO_PROVIDERS, 409)
        devices, errors = self._gather(False, listing=False)
        device = _match(devices, ident_or_name)
        if device is not None:
            return device
        if errors:
            raise next(iter(errors.values()))
        raise SmartHomeError(f"Nenhum aparelho chamado \"{ident_or_name}\"", 404)

    def _state(self, device: Device) -> State:
        with self._lock:
            return self._states.get(device.id) or State()

    def _set_state(self, device: Device, state: State) -> None:
        with self._lock:
            self._states[device.id] = state

    def control(self, ident: str, action: str, value: object = None) -> dict:
        if action not in ACTIONS:
            raise SmartHomeError(f"ação desconhecida: {action}", 400)
        device = self.find(ident)
        provider = self._provider(device.provider)
        if provider is None:
            raise SmartHomeError(f"Nenhum aparelho chamado \"{ident}\"", 404)
        with self._lock_of(provider):
            if action == TOGGLE:
                current = self.states([device]).get(device.id)
                action = TURN_OFF if current and current.on else TURN_ON
            value = normalized(device, action, value)
            try:
                _guarded(provider, provider.control, device, action, value)
            except DeviceUnreachable:
                self._set_state(device, replace(self._state(device), online=False))
                raise
            finally:
                self._persist(provider)
            self._set_state(device, applied(self._state(device), device, action, value))
        return self.item(device)

    def snapshot(self, targets: list[tuple[str, str]]) -> dict[str, dict]:
        devices: dict[str, Device] = {}
        for ident, name in targets:
            for key in (ident, name):
                try:
                    device = self.find(key)
                except SmartHomeError:
                    continue
                devices[device.id] = device
                break
        states, errors = self._read_states(list(devices.values()), fresh=True)
        if errors and not states:
            raise next(iter(errors.values()))
        return {device.id: _snapshot(device, states[device.id]) for device in devices.values()
                if device.id in states and states[device.id].online and states[device.id].on is not None}

    def item(self, device: Device) -> dict:
        return items.device_item(device, self._state(device))

    def list(self, fresh: bool = False) -> dict:
        data = {"account": self.account_summary(), "devices": [], **items.choices(), "error": None}
        if not self.is_linked():
            return data
        devices, errors = self._gather(fresh, listing=True)
        shown = [d for d in devices if not d.hidden]
        _found, state_errors = self._read_states([d for d in shown if d.provider not in errors], fresh)
        errors.update(state_errors)
        data["devices"] = [self.item(d) for d in shown]
        data["error"] = "\n".join(dict.fromkeys(e.message for e in errors.values())) or None
        data["account"] = self.account_summary()
        return data


def _snapshot(device: Device, state: State) -> dict:
    return {
        "name": device.name,
        "type": device.kind,
        "on": state.on,
        "brightness": state.brightness if device.brightness else None,
        "color": state.color if device.color and state.color else None,
        "white": state.white if device.white and not state.color and state.white else None,
        "temperature": state.target if device.temperature else None,
        "modes": dict(state.modes) if device.modes else {},
    }


_shared: SmartHome | None = None
_shared_lock = threading.Lock()


def shared() -> SmartHome:
    global _shared
    with _shared_lock:
        if _shared is None:
            _shared = SmartHome()
        return _shared
