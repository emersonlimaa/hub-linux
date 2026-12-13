from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import asdict, dataclass, field, fields

from mylinux.dock.appearance import ALWAYS_VISIBLE, HIDDEN, HIDES_FOR_WINDOWS
from mylinux.paths import CONFIG_DIR, DATA_DIR
from mylinux.screen import panel as top_panel

USER_DIR = CONFIG_DIR / "looks"
IMPORT_DIR = DATA_DIR / "imported-looks"
USER_ID_PREFIX = "user-"

DEFAULT_BUTTONS = ":minimize,maximize,close"
MAC_BUTTONS = "close,minimize,maximize:"

GENERATED = "generated"
BUBBLES = "bubbles"
WAVES = "waves"
AURORA = "aurora"
DIAGONAL = "diagonal"
LAYERS = "layers"
PATTERNS = (WAVES, AURORA, BUBBLES, DIAGONAL, LAYERS)

DEFAULT_LOOK_ID = "ubuntu"


def generated_wallpaper(pattern: str = BUBBLES, **extra) -> dict:
    return {"kind": GENERATED, "pattern": pattern, **extra}


@dataclass
class Look:
    id: str
    name: str
    description: str
    accent: str
    tone: str
    amount: int
    dark: bool = True
    panel: dict = field(default_factory=lambda: {"style": top_panel.DEFAULT, "opacity": 1.0})
    dock: dict = field(default_factory=dict)
    buttons: str = DEFAULT_BUTTONS
    clock: dict = field(default_factory=lambda: {"weekday": True, "seconds": False})
    corners: dict | None = None
    widgets: list = field(default_factory=list)
    wallpaper: dict = field(default_factory=generated_wallpaper)
    builtin: bool = True

    @property
    def has_weather(self) -> bool:
        return any(w.get("type") == "weather" for w in self.widgets)


def _widget(kind: str, anchor: str, style: str, scale: float = 1.0, margin=(56, 64), **options) -> dict:
    return {"type": kind, "anchor": anchor, "margin": list(margin), "style": style, "scale": scale, "options": options}


DOCK_BOTTOM = {
    "position": "BOTTOM", "icon_size": 48, "visibility": HIDES_FOR_WINDOWS,
    "extend": False, "background": "FIXED", "opacity": 0.6,
}

BUILTIN: tuple[Look, ...] = (
    Look(
        DEFAULT_LOOK_ID,
        "Ubuntu",
        "O jeito do Ubuntu, laranja, com a dock à esquerda e um relógio grande.",
        "#e95420", "#e95420", 0,
        panel={"style": top_panel.DEFAULT, "opacity": 1.0},
        dock={
            "position": "LEFT", "icon_size": 48, "visibility": ALWAYS_VISIBLE,
            "extend": True, "background": "DEFAULT", "opacity": 0.8,
        },
        widgets=[_widget("clock", "top-right", "transparent", 1.3)],
        wallpaper=generated_wallpaper(AURORA),
    ),
    Look(
        "mac",
        "Mac",
        "Como o macOS atual no modo escuro: barra transparente com a data, dock de vidro embaixo, "
        "botões das janelas à esquerda, cantos arredondados e widgets de vidro.",
        "#0a84ff", "#7d7f8c", 6,
        panel={"style": top_panel.TRANSPARENT, "opacity": 1.0},
        dock={
            "position": "BOTTOM", "icon_size": 52, "visibility": ALWAYS_VISIBLE, "extend": False,
            "background": "FIXED", "opacity": 0.16, "color": "#ffffff",
        },
        buttons=MAC_BUTTONS,
        clock={"weekday": True, "seconds": False, "date": True},
        corners={"enabled": True, "radius": 12, "hideFullscreen": True},
        widgets=[
            _widget("calendar", "top-left", "glass", margin=(40, 48)),
            _widget("weather", "top-left", "glass", margin=(40, 48)),
        ],
        wallpaper=generated_wallpaper(
            LAYERS, colors=["#050a18", "#14295e", "#3d82ff", "#6a5cf2", "#a368f0", "#26245e"]
        ),
    ),
    Look(
        "ocean",
        "Oceano",
        "Azul profundo, barra flutuante e dock embaixo, com relógio, calendário e clima.",
        "#3584e4", "#1c71d8", 30,
        panel={"style": top_panel.FLOATING, "opacity": 0.85},
        dock=DOCK_BOTTOM,
        widgets=[
            _widget("clock", "top-right", "transparent", 1.2),
            _widget("calendar", "top-right", "glass"),
            _widget("weather", "bottom-left", "glass", margin=(56, 120)),
        ],
        wallpaper=generated_wallpaper(WAVES),
    ),
    Look(
        "forest",
        "Floresta",
        "Verde calmo, barra na cor do tema, uma nota para o dia e o uso do sistema.",
        "#3a944a", "#26a269", 25,
        panel={"style": top_panel.COLOR, "opacity": 1.0},
        dock={**DOCK_BOTTOM, "icon_size": 44, "background": "DYNAMIC"},
        widgets=[
            _widget("clock", "top-left", "transparent", 1.2),
            _widget(
                "note", "top-right", "dark", title="Hoje", text="Edite esta nota no MyLinux, em Widgets.", color="green"
            ),
            _widget("system", "bottom-left", "dark", margin=(56, 120)),
        ],
        wallpaper=generated_wallpaper(BUBBLES),
    ),
    Look(
        "midnight",
        "Meia-noite",
        "Quase preto com azul, barra transparente, dock que só aparece quando chamada.",
        "#62a0ea", "#1a5fb4", 55,
        panel={"style": top_panel.TRANSPARENT, "opacity": 1.0},
        dock={
            "position": "BOTTOM", "icon_size": 40, "visibility": HIDDEN,
            "extend": False, "background": "FIXED", "opacity": 0.5,
        },
        widgets=[
            _widget("clock", "top-center", "transparent", 1.7, margin=(0, 90)),
            _widget("system", "bottom-left", "glass", margin=(56, 72)),
            _widget("calendar", "top-right", "glass", margin=(56, 72)),
        ],
        wallpaper=generated_wallpaper(AURORA),
    ),
    Look(
        "material",
        "Material",
        "No estilo do end4: relógio biscoito, música com letra, tarefas e sistema em blocos, nas cores do tema.",
        "#8a8fe0", "#5b5fa8", 30,
        panel={"style": top_panel.FLOATING, "opacity": 0.9},
        dock={**DOCK_BOTTOM, "icon_size": 44, "opacity": 0.7},
        widgets=[
            _widget("clock", "top-left", "transparent", margin=(72, 64), look="cookie", seconds=True),
            _widget("media", "top-right", "theme"),
            _widget("todo", "top-right", "theme"),
            _widget("system", "bottom-left", "theme", margin=(72, 120), look="blocks"),
        ],
        wallpaper=generated_wallpaper(AURORA),
    ),
    Look(
        "studio",
        "Estúdio",
        "Claro e limpo, botões das janelas à esquerda e dock embaixo, estilo Mac.",
        "#3584e4", "#6f8396", 10,
        dark=False,
        panel={"style": top_panel.COLOR, "opacity": 0.8},
        dock={**DOCK_BOTTOM, "icon_size": 52, "opacity": 0.7},
        buttons=MAC_BUTTONS,
        widgets=[
            _widget("weather", "top-right", "light"),
            _widget("calendar", "top-right", "light"),
            _widget("clock", "top-left", "light"),
        ],
        wallpaper=generated_wallpaper(WAVES),
    ),
    Look(
        "cotton-candy",
        "Algodão-doce",
        "Rosa e lilás, barra flutuante, uma nota rosa e o mês à vista.",
        "#d56199", "#c061cb", 25,
        panel={"style": top_panel.FLOATING, "opacity": 0.9},
        dock=DOCK_BOTTOM,
        widgets=[
            _widget("note", "top-left", "dark", title="Lembrete", text="Beber água e alongar", color="pink"),
            _widget("clock", "top-right", "transparent", 1.2),
            _widget("calendar", "top-right", "dark"),
        ],
        wallpaper=generated_wallpaper(BUBBLES),
    ),
    Look(
        "retro",
        "Retrô",
        "Âmbar quente, dock à esquerda de ponta a ponta e um relógio grande no canto.",
        "#e5a50a", "#c64600", 20,
        panel={"style": top_panel.COLOR, "opacity": 1.0},
        dock={
            "position": "LEFT", "icon_size": 44, "visibility": ALWAYS_VISIBLE,
            "extend": True, "background": "FIXED", "opacity": 0.8,
        },
        widgets=[
            _widget("clock", "bottom-center", "transparent", 1.6, margin=(0, 72)),
            _widget("system", "top-right", "dark"),
        ],
        wallpaper=generated_wallpaper(DIAGONAL),
    ),
    Look(
        "minimalist",
        "Minimalista",
        "Cinza grafite, quase nada na tela: a hora no alto e a dock escondida.",
        "#6f8396", "#6f8396", 15,
        panel={"style": top_panel.TRANSPARENT, "opacity": 1.0},
        dock={
            "position": "BOTTOM", "icon_size": 36, "visibility": HIDDEN,
            "extend": False, "background": "FIXED", "opacity": 0.5,
        },
        clock={"weekday": False, "seconds": False},
        widgets=[_widget("clock", "top-center", "transparent", 1.4, margin=(0, 110))],
        wallpaper=generated_wallpaper(DIAGONAL),
    ),
)

GALLERY = ("mac", "ocean", "material", "midnight", "studio")


def gallery() -> list[Look]:
    by_id = {look.id: look for look in BUILTIN}
    return [by_id[look_id] for look_id in GALLERY if look_id in by_id]


def from_dict(raw: dict) -> Look:
    known = {f.name for f in fields(Look)}
    return Look(**{key: value for key, value in raw.items() if key in known})


def user_looks() -> list[Look]:
    looks = []
    for path in sorted(USER_DIR.glob("*.json")):
        try:
            looks.append(from_dict(json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError, TypeError):
            continue
    return looks


def save_user_look(look: Look) -> None:
    USER_DIR.mkdir(parents=True, exist_ok=True)
    look.builtin = False
    (USER_DIR / f"{look.id}.json").write_text(
        json.dumps(asdict(look), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def delete_user_look(look: Look) -> None:
    (USER_DIR / f"{look.id}.json").unlink(missing_ok=True)
    shutil.rmtree(IMPORT_DIR / look.id, ignore_errors=True)


def new_id() -> str:
    return f"{USER_ID_PREFIX}{uuid.uuid4().hex[:8]}"


def find(look_id: str) -> Look | None:
    return next((look for look in (*BUILTIN, *user_looks()) if look.id == look_id), None)
