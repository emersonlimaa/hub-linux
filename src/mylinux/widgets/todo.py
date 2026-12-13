from __future__ import annotations

import json
import os
import uuid

from mylinux.paths import DATA_DIR

TODO_FILE = DATA_DIR / "todo.json"


def _new_id() -> str:
    return uuid.uuid4().hex[:8]


def load() -> list[dict]:
    try:
        items = json.loads(TODO_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(items, list):
        return []
    return [
        {"id": str(i.get("id") or _new_id()), "text": i["text"], "done": bool(i.get("done"))}
        for i in items
        if isinstance(i, dict) and isinstance(i.get("text"), str)
    ]


def save(items: list[dict]) -> None:
    TODO_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = TODO_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, TODO_FILE)


def add(text: str) -> list[dict]:
    items = load()
    text = text.strip()
    if text:
        items.append({"id": _new_id(), "text": text, "done": False})
        save(items)
    return items


def toggle(item_id: str) -> list[dict]:
    items = load()
    for item in items:
        if item["id"] == item_id:
            item["done"] = not item["done"]
    save(items)
    return items


def remove(item_id: str) -> list[dict]:
    items = [i for i in load() if i["id"] != item_id]
    save(items)
    return items


def clear_done() -> list[dict]:
    items = [i for i in load() if not i["done"]]
    save(items)
    return items
