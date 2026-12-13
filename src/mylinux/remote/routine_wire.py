from __future__ import annotations

import re

HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
DEFAULT_COLOR_INDEX = 4


class RoutineInputError(ValueError):
    pass


def item_out(item) -> dict:
    return {
        "type": item.kind, "app": item.app, "open": item.open, "then": item.then, "sites": item.urls,
        "browser": item.browser, "profile": item.profile, "as_app": item.as_app, "command": item.command,
        "monitor": item.monitor, "place": item.place,
    }


def routine_out(routine) -> dict:
    return {
        "id": routine.id,
        "name": routine.name,
        "icon": routine.icon,
        "color": routine.color,
        "dnd": routine.dnd,
        "power": routine.power,
        "shortcut": routine.shortcut,
        "items": [item_out(i) for i in routine.items],
    }


def _app_item(raw: dict, item: dict) -> None:
    if not str(raw.get("app", "")).strip():
        raise RoutineInputError("escolha o app")
    item["app"] = str(raw["app"])
    item["open"] = str(raw.get("open", "")).strip()
    item["then"] = str(raw.get("then", "")).strip()


def _sites_item(raw: dict, item: dict) -> None:
    from mylinux.routines import model

    item["urls"] = [model.normalize_url(str(u)) for u in raw.get("sites") or [] if str(u).strip()]
    item["browser"] = str(raw.get("browser", ""))
    item["profile"] = str(raw.get("profile", "")).strip()
    item["as_app"] = bool(raw.get("as_app")) and bool(item["urls"])


def _command_item(raw: dict, item: dict) -> None:
    if not str(raw.get("command", "")).strip():
        raise RoutineInputError("escreva o comando")
    item["command"] = str(raw["command"]).strip()
    item["place"] = ""


ITEM_READERS = {"app": _app_item, "sites": _sites_item}


def item_in(raw) -> dict:
    from mylinux.routines import model

    if not isinstance(raw, dict) or raw.get("type") not in model.KINDS:
        raise RoutineInputError("item de rotina inválido")
    kind = raw["type"]
    item = {"kind": kind, "monitor": str(raw.get("monitor", "")), "place": str(raw.get("place", ""))}
    ITEM_READERS.get(kind, _command_item)(raw, item)
    return item


def routine_in(body: dict, routine_id: str):
    from mylinux.routines import model

    name = str(body.get("name", "")).strip()
    if not name:
        raise RoutineInputError("dê um nome para a rotina")
    items = [item_in(raw) for raw in body.get("items") or []]
    icon = str(body.get("icon", ""))
    color = str(body.get("color", ""))
    return model.Routine.from_dict({
        "id": routine_id,
        "name": name,
        "icon": icon if icon in model.ICONS else model.ICONS[-1],
        "color": color if HEX_COLOR.fullmatch(color) else model.COLORS[DEFAULT_COLOR_INDEX],
        "items": items,
        "dnd": bool(body.get("dnd")),
        "power": str(body.get("power", "")),
        "shortcut": bool(body.get("shortcut", True)),
    })
