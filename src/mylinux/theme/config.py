from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields

from mylinux.paths import CONFIG_DIR
from mylinux.theme.color import Color

CONFIG_FILE = CONFIG_DIR / "theme.json"

MANUAL = "manual"
WALLPAPER = "wallpaper"
SOURCES = (MANUAL, WALLPAPER)


@dataclass
class Targets:
    gtk4: bool = True
    gtk3: bool = True
    shell: bool = True
    icons: bool = True
    flatpak: bool = True
    terminal: bool = True

    def update_from(self, raw: object) -> None:
        if not isinstance(raw, dict):
            return
        for item in fields(self):
            if isinstance(raw.get(item.name), bool):
                setattr(self, item.name, raw[item.name])


def _int_or(value: object, fallback: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


@dataclass
class ThemeConfig:
    accent: str = "#7764d8"
    tone: str = "#7764d8"
    amount: int = 0
    preset: str = ""
    source: str = MANUAL
    variant: str = "auto"
    seed: int = 0
    targets: Targets = field(default_factory=Targets)

    @property
    def follows_wallpaper(self) -> bool:
        return self.source == WALLPAPER

    def use_preset(self, preset) -> None:
        self.accent = preset.accent
        self.tone = preset.tone
        self.amount = preset.amount
        self.preset = preset.id

    @classmethod
    def load(cls) -> "ThemeConfig":
        if not CONFIG_FILE.exists():
            return cls.first_run()
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls.first_run()
        if not isinstance(raw, dict):
            return cls.first_run()
        return cls.from_dict(raw)

    @classmethod
    def from_dict(cls, raw: dict) -> "ThemeConfig":
        config = cls()
        for name in ("accent", "tone"):
            try:
                setattr(config, name, Color.parse(str(raw.get(name, ""))).hex())
            except ValueError:
                pass
        config.amount = max(0, min(100, _int_or(raw.get("amount", 0), config.amount)))
        config.preset = str(raw.get("preset", ""))
        config.source = WALLPAPER if raw.get("source") == WALLPAPER else MANUAL
        config.variant = str(raw.get("variant", "auto"))
        config.seed = max(0, _int_or(raw.get("seed", 0), config.seed))
        config.targets.update_from(raw.get("targets"))
        return config

    @classmethod
    def first_run(cls) -> "ThemeConfig":
        from mylinux.theme import system

        accent = system.current_accent()
        return cls(accent=accent, tone=accent, amount=0)

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
