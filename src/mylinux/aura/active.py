from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mylinux.aura import library, paths
from mylinux.aura.files import read_json, write_json
from mylinux.aura.library import Item
from mylinux.aura.settings import Settings

SPEC_VERSION = 1
PHOTO3D_GLSL = paths.PACKAGE_DATA / "photo3d.glsl"


def spec_for(item: Item, settings: Settings) -> dict:
    base = {"version": SPEC_VERSION, "id": item.id, "type": item.type, "name": item.name, "music": item.music,
            **settings.for_engine()}
    if item.type == library.SHADER:
        return {**base, "glsl": item.path.read_text(encoding="utf-8")}
    if item.type == library.VIDEO:
        return {**base, "video": str(item.path)}
    if item.type == library.PHOTO3D:
        return {**base, "image": str(item.path), "glsl": PHOTO3D_GLSL.read_text(encoding="utf-8")}
    raise ValueError(f"tipo desconhecido: {item.type}")


def apply(item: Item, settings: Settings | None = None, target: Path | None = None) -> dict:
    spec = spec_for(item, settings or Settings.load())
    write_json(target or paths.ACTIVE, spec)
    return spec


def stop(target: Path | None = None) -> None:
    write_json(target or paths.ACTIVE, {"version": SPEC_VERSION, "type": None})


def current(source: Path | None = None) -> dict | None:
    spec = read_json(source or paths.ACTIVE)
    return spec if isinstance(spec, dict) and spec.get("type") else None


def reapply(settings: Settings, target: Path | None = None) -> bool:
    spec = current(target)
    if spec is None:
        return False
    write_json(target or paths.ACTIVE, {**spec, **settings.for_engine()})
    return True


@dataclass(frozen=True)
class State:
    active: bool
    name: str = ""
    paused: bool = False
    reason: str = ""
    error: str = ""
    engine: bool = True

    def describe(self) -> str:
        if not self.engine:
            return "O motor do fundo vivo não respondeu. Ele vem com a extensão do MyLinux."
        if self.error:
            return f"Não deu para mostrar {self.name or 'o fundo'}: {self.error}"
        if not self.active:
            return "Nenhum fundo vivo agora"
        if self.paused:
            return f"{self.name}: pausado ({self.reason})"
        return f"{self.name}: no ar"


def state(source: Path | None = None) -> State:
    data = read_json(source or paths.STATE)
    if not isinstance(data, dict):
        return State(active=False, engine=False)
    return State(
        active=bool(data.get("active")),
        name=str(data.get("name") or ""),
        paused=bool(data.get("paused")),
        reason=str(data.get("reason") or ""),
        error=str(data.get("error") or ""),
    )
