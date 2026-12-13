from __future__ import annotations

import copy

from mylinux import shell

MODULES = {
    "media": ("Música", "A música tocando, com a letra na barra", "audio-x-generic-symbolic"),
    "resources": ("Recursos", "Processador, memória e temperatura", "utilities-system-monitor-symbolic"),
    "weather": ("Clima", "Temperatura agora e a previsão no menu", "weather-few-clouds-symbolic"),
    "netspeed": ("Rede", "Velocidade de download e upload", "network-transmit-receive-symbolic"),
    "caffeine": ("Cafeína", "Um clique impede a tela de apagar e o PC de suspender", "my-caffeine-on-symbolic"),
    "claude": ("Uso do Claude", "Tokens do Claude Code na janela de 5 horas", "utilities-terminal-symbolic"),
    "downloads": ("Downloads", "Quantos downloads estão em andamento e a velocidade; some quando nada baixa",
                  "folder-download-symbolic"),
    "games": ("Jogos", "O jogo aberto e os downloads da Steam; o menu tem os jogos recentes", "input-gaming-symbolic"),
    "today": ("Hoje", "O que as sessões do Claude deixaram para você fazer; o menu lista e marca feito",
              "object-select-symbolic"),
    "smarthome": ("Casa", "As luzes, as tomadas e o ar-condicionado: liga, desliga, brilho, temperatura e modo pelo menu",
                  "go-home-symbolic"),
    "phone": ("Celular", "A bateria do celular do cabo; o menu tem volume, música, brilho, não perturbe, Wi-Fi e "
              "Bluetooth", "phone-symbolic"),
}

BOXES = {"left": "Esquerda", "center": "Centro, ao lado do relógio", "right": "Direita"}

DEFAULTS = {
    "media": {"box": "center", "options": {"lyrics": True, "lyricsInBar": True, "maxWidth": 20}},
    "resources": {"box": "right", "options": {"cpu": True, "ram": True, "temp": False}},
    "weather": {"box": "center", "options": {"city": "", "lat": None, "lon": None}},
    "netspeed": {"box": "right", "options": {}},
    "caffeine": {"box": "right", "options": {}},
    "claude": {"box": "right", "options": {"limit": 0}},
    "downloads": {"box": "right", "options": {}},
    "games": {"box": "right", "options": {"always": True}},
    "smarthome": {"box": "right", "options": {"summary": True}},
    "today": {"box": "right", "options": {}},
    "phone": {"box": "right", "options": {}},
}

SERVICE_MODULES = ("claude", "downloads", "games", "smarthome", "phone")
WATCHED_MODULES = ("claude", "games", "phone")


def _module(kind: str, raw: dict) -> dict:
    base = copy.deepcopy(DEFAULTS[kind])
    return {
        "type": kind,
        "enabled": bool(raw.get("enabled")),
        "box": raw.get("box") if raw.get("box") in BOXES else base["box"],
        "options": {**base["options"], **dict(raw.get("options") or {})},
    }


def load() -> list[dict]:
    saved = shell.read_json("bar", {}).get("modules", [])
    modules, seen = [], set()
    for raw in saved if isinstance(saved, list) else []:
        kind = raw.get("type") if isinstance(raw, dict) else None
        if kind not in MODULES or kind in seen:
            continue
        seen.add(kind)
        modules.append(_module(kind, raw))
    for kind in MODULES:
        if kind not in seen:
            modules.append({"type": kind, "enabled": False, **copy.deepcopy(DEFAULTS[kind])})
    return modules


def save(modules: list[dict]) -> None:
    shell.write_json("bar", {"modules": modules})


def enabled_kinds() -> set[str]:
    return {m["type"] for m in load() if m["enabled"]}


def enabled(kind: str) -> bool:
    return kind in enabled_kinds()
