from __future__ import annotations

import importlib
import logging

log = logging.getLogger("mylinux")

KINDS = {
    "alexa": "mylinux.smarthome.providers.alexa:Alexa",
    "home_assistant": "mylinux.smarthome.providers.home_assistant:HomeAssistant",
    "hue": "mylinux.smarthome.providers.hue:Hue",
    "tuya": "mylinux.smarthome.providers.tuya:Tuya",
    "webhook": "mylinux.smarthome.providers.webhook:Webhook",
}


def load_kind(path: str) -> type | None:
    module_name, _, class_name = path.partition(":")
    try:
        module = importlib.import_module(module_name)
    except ImportError as exc:
        log.info("smarthome: %s unavailable: %s", path, exc)
        return None
    except Exception:  # noqa: BLE001
        log.exception("smarthome: %s failed to load", path)
        return None
    return getattr(module, class_name, None)
