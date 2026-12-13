from __future__ import annotations

import importlib
from dataclasses import dataclass
from types import ModuleType


@dataclass(frozen=True)
class Feature:
    id: str
    title: str
    subtitle: str
    icon: str
    module: str

    def load(self) -> ModuleType:
        return importlib.import_module(self.module)


FEATURES: tuple[Feature, ...] = (
    Feature("home", "Início", "O PC agora e o seu dia, numa tela só", "user-home-symbolic", "mylinux.home"),
    Feature("looks", "Temas", "Visuais prontos para começar", "starred-symbolic", "mylinux.looks"),
    Feature("theme", "Cores", "Cor de destaque e tom do sistema inteiro", "color-select-symbolic", "mylinux.theme"),
    Feature("screen", "Tela", "Barra superior, janelas e área de trabalho", "video-display-symbolic", "mylinux.screen"),
    Feature("dock", "Dock", "Pastas e aparência da dock", "view-app-grid-symbolic", "mylinux.dock"),
    Feature("bar", "Barra", "Música com letra, recursos, clima… na barra", "preferences-desktop-display-symbolic",
            "mylinux.bar"),
    Feature("widgets", "Widgets", "Relógio, notas, clima… na área de trabalho", "view-grid-symbolic",
            "mylinux.widgets"),
    Feature("wallpapers", "Papéis de parede", "Galeria, on-line, troca automática e com forma",
            "folder-pictures-symbolic", "mylinux.wallpapers"),
    Feature("webapps", "Web apps", "Sites que abrem como app, com ícone próprio", "web-browser-symbolic",
            "mylinux.webapps"),
    Feature("status", "Status", "Serviços, rede, atualizações e o que está ligado", "emblem-ok-symbolic",
            "mylinux.status"),
    Feature("downloads", "Downloads", "qBittorrent, Transmission e aria2, neste PC ou em outro",
            "folder-download-symbolic", "mylinux.downloads"),
    Feature("today", "Hoje", "O que fazer hoje, tirado das sessões do Claude Code nas pastas que você escolher",
            "object-select-symbolic", "mylinux.today"),
    Feature("claude", "Claude", "O que as sessões do Claude Code estão fazendo; responder", "internet-chat-symbolic",
            "mylinux.claude"),
    Feature("ask", "Pedir ao PC", "Escreva o que abrir (um site, uma live, um app) e o PC abre", "system-run-symbolic",
            "mylinux.ask"),
    Feature("transfer", "Área de transferência", "O que você copia no PC e no celular, nos dois",
            "edit-paste-symbolic", "mylinux.transfer"),
    Feature("smarthome", "Casa", "Luzes, tomadas e o ar da casa, no PC e no celular", "go-home-symbolic",
            "mylinux.smarthome"),
    Feature("alexa_bridge", "PC na Alexa", "\"Alexa, mute o PC\": o PC como aparelho da Alexa",
            "audio-volume-muted-symbolic", "mylinux.alexa_bridge"),
    Feature("monitor", "Monitor", "Processador, memória, discos, peças e apps", "speedometer-symbolic",
            "mylinux.monitor"),
    Feature("routines", "Rotinas", "Modo gamer, trabalho… abrem tudo num clique", "media-playlist-repeat-symbolic",
            "mylinux.routines"),
    Feature("remote", "Controle remoto", "Controle o PC pelo celular, no mesmo Wi-Fi", "phone-symbolic",
            "mylinux.remote"),
    Feature("servers", "Servidores", "O seu home lab: outros PCs, servidores SSH e serviços web",
            "network-server-symbolic", "mylinux.servers"),
    Feature("mural", "Mural", "Papel de parede por monitor", "preferences-desktop-wallpaper-symbolic",
            "mylinux.mural"),
    Feature("aura", "Fundo vivo", "Animado, com música, vídeo ou foto em 3D", "media-playlist-shuffle-symbolic",
            "mylinux.aura"),
)


def find(feature_id: str) -> Feature | None:
    return next((f for f in FEATURES if f.id == feature_id), None)
