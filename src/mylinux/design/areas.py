from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    id: str
    label: str
    icon: str
    inner: tuple[tuple[str, str], ...] = ()
    name: str = ""


@dataclass(frozen=True)
class Area:
    id: str
    title: str
    subtitle: str
    icon: str
    sections: tuple[Section, ...]

    @property
    def section_ids(self) -> tuple[str, ...]:
        return tuple(s.id for s in self.sections)


HOME = "home"

AREAS: tuple[Area, ...] = (
    Area(HOME, "Início", "O PC, a casa e o seu dia", "home", (Section(HOME, "Início", "home"),)),
    Area("pc", "PC", "O uso, o que está ligado, as rotinas e a tela", "pc", (
        Section("monitor", "Monitor", "cpu"),
        Section("status", "Status", "eye"),
        Section("routines", "Rotinas", "bolt"),
        Section("screen", "Tela", "window"),
        Section("transfer", "Transferência", "clip"),
    )),
    Area("smarthome", "Casa", "As luzes, o ar e os aparelhos da casa", "light", (
        Section("smarthome", "Aparelhos", "light"),
        Section("alexa_bridge", "Alexa", "speaker"),
    )),
    Area("work", "Trabalho", "O que fazer hoje e as sessões do Claude", "check", (
        Section("today", "Hoje", "calendar"),
        Section("claude", "Sessões", "chat"),
    )),
    Area("servers", "Servidores", "O que está no ar e os downloads", "server", (
        Section("servers", "No ar", "server"),
        Section("downloads", "Downloads", "download"),
    )),
    Area("visual", "Visual", "Temas, cores, barra, widgets e papéis de parede", "palette", (
        Section("looks", "Temas", "star"),
        Section("theme", "Cores", "palette"),
        Section("bar", "Barra e dock", "dock", inner=(("dock", "Dock"),), name="Barra"),
        Section("widgets", "Widgets", "grid"),
        Section("wallpapers", "Papéis", "image", inner=(("mural", "Por monitor"), ("aura", "Vivo")), name="Galeria"),
        Section("webapps", "Web apps", "globe"),
    )),
    Area("access", "Acesso", "O celular e as formas de pedir ao PC", "antenna", (
        Section("remote", "Celular", "phone"),
        Section("ask", "Pedir e voz", "mic"),
    )),
)

SETTINGS = Area("settings", "Ajustes", "O tema e a cor de destaque da janela", "settings", ())


def area(area_id: str) -> Area | None:
    if area_id == SETTINGS.id:
        return SETTINGS
    return next((a for a in AREAS if a.id == area_id), None)


def section_of(area_: Area, feature_id: str) -> Section | None:
    return next((s for s in area_.sections if s.id == feature_id or any(feature_id == i for i, _l in s.inner)), None)


def inner_ids() -> list[str]:
    return [inner_id for a in AREAS for s in a.sections for inner_id, _label in s.inner]


def place(feature_id: str) -> tuple[Area, str, str | None] | None:
    for a in AREAS:
        section = section_of(a, feature_id)
        if section is not None:
            return a, section.id, None if section.id == feature_id else feature_id
    if feature_id == SETTINGS.id:
        return SETTINGS, SETTINGS.id, None
    return None
