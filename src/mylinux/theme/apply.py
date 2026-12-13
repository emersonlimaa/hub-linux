from __future__ import annotations

import json
import logging
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

from gi.repository import Gio

from mylinux import shell as extension
from mylinux.paths import DATA_DIR
from mylinux.theme import flatpak, gtk3, gtk4, material, shell, source, system, terminal
from mylinux.theme.color import Color
from mylinux.theme.config import ThemeConfig
from mylinux.theme.palette import scheme

log = logging.getLogger("mylinux.theme")

STATE_FILE = DATA_DIR / "theme-state.json"
SLOT_PREFIX = "mylinux-"
SLOTS = ("a", "b")
SETTINGS_KEYS = ("gtk-theme", "icon-theme", "accent-color")
USER_THEME_KEY = "user-theme"

TARGET_LABELS = {
    "gtk4": "apps GTK 4",
    "gtk3": "apps GTK 3",
    "shell": "Shell",
    "icons": "ícones",
    "flatpak": "Flatpak",
    "terminal": "terminal",
}


def _string_dict(raw: object) -> dict[str, str]:
    return {str(k): str(v) for k, v in dict(raw or {}).items()}


@dataclass
class State:
    applied: bool = False
    slot: str = ""
    dark: bool | None = None
    original: dict[str, str] = field(default_factory=dict)
    flatpak: bool = False
    terminal: dict[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls) -> "State":
        try:
            raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        return cls(
            applied=bool(raw.get("applied", False)),
            slot=str(raw.get("slot", "")),
            dark=raw.get("dark") if isinstance(raw.get("dark"), bool) else None,
            original=_string_dict(raw.get("original")),
            flatpak=bool(raw.get("flatpak", False)),
            terminal=_string_dict(raw.get("terminal")),
        )

    def save(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")


def target_labels(config: ThemeConfig) -> list[str]:
    targets = config.targets
    return [label for key, label in TARGET_LABELS.items() if getattr(targets, key)] or ["nada"]


def current_settings() -> dict[str, str]:
    iface = system.interface()
    values = {key: iface.get_string(key) for key in ("color-scheme", *SETTINGS_KEYS)}
    user_theme = system.user_theme_settings()
    values[USER_THEME_KEY] = user_theme.get_string("name") if user_theme else "(sem User Themes)"
    return values


def _slot_name(slot: str) -> str:
    return f"{SLOT_PREFIX}{slot}"


def _write_index(folder: Path, name: str, icon_theme: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.theme").write_text(
        "[Desktop Entry]\n"
        "Type=X-GNOME-Metatheme\n"
        f"Name={name}\n"
        "Comment=Tema gerado pelo MyLinux\n"
        "Encoding=UTF-8\n\n"
        "[X-GNOME-Metatheme]\n"
        f"GtkTheme={name}\n"
        f"IconTheme={icon_theme}\n",
        encoding="utf-8",
    )


def _wallpaper_palettes(config: ThemeConfig) -> material.Palettes | None:
    path = source.current_wallpaper()
    if path is None:
        return None
    try:
        return material.from_image(path, config.variant, config.seed)
    except material.ImageError as exc:
        log.warning("cores do papel de parede: %s; usando as cores escolhidas", exc)
        return None


def resolve(config: ThemeConfig) -> material.Palettes:
    if config.follows_wallpaper:
        palettes = _wallpaper_palettes(config)
        if palettes is not None:
            config.accent, config.tone, config.amount = material.theme_values(palettes)
            config.preset = ""
            return palettes
    return material.from_theme(config.accent, config.tone, config.amount)


def publish_palette(palettes: material.Palettes) -> None:
    if extension.installed_version() is None:
        return
    extension.write_json(
        "palette",
        {"variant": palettes.variant, "dark": material.roles(palettes, True), "light": material.roles(palettes, False)},
    )


def _restore_key(iface: Gio.Settings, state: State, key: str, dark: bool) -> None:
    original = state.original.get(key)
    if not original:
        return
    if key == "gtk-theme":
        original = system.follow_yaru(original, dark, system.SYSTEM_THEMES)
    elif key == "icon-theme":
        original = system.follow_yaru(original, dark, system.SYSTEM_ICONS)
    iface.set_string(key, original)


def _restore_user_theme(user_theme: Gio.Settings | None, state: State) -> None:
    if user_theme is not None:
        user_theme.set_string("name", state.original.get(USER_THEME_KEY, ""))


class _Applier:
    def __init__(self, config: ThemeConfig, palettes: material.Palettes) -> None:
        self.config = config
        self.targets = config.targets
        self.palettes = palettes
        self.dark = system.is_dark()
        self.state = State.load()
        self.iface = system.interface()
        self.user_theme = system.user_theme_settings()
        self.accent = Color.parse(config.accent)
        self.tone = Color.parse(config.tone)
        self.slot = "b" if self.state.slot == "a" else "a"
        self.name = _slot_name(self.slot)
        self.folder = system.THEMES_DIR / self.name
        self.done: list[str] = []

    def run(self) -> list[str]:
        if not self.state.applied:
            self._remember_originals()
        dark_scheme = scheme(self.config.accent, self.config.tone, self.config.amount, True)
        light_scheme = scheme(self.config.accent, self.config.tone, self.config.amount, False)

        self._gtk4(dark_scheme, light_scheme)
        icon_theme = system.yaru_icon_theme(self.accent, self.dark) or self.iface.get_string("icon-theme")
        self._icons(icon_theme)
        if self.targets.gtk3 or self.targets.shell:
            shutil.rmtree(self.folder, ignore_errors=True)
            _write_index(self.folder, self.name, icon_theme)
        self._gtk3()
        self._shell(dark_scheme if self.dark else light_scheme)
        self._flatpak()
        self._terminal()

        publish_palette(self.palettes)
        Gio.Settings.sync()
        self._save_state()
        return self.done

    def _remember_originals(self) -> None:
        self.state.original = {key: self.iface.get_string(key) for key in SETTINGS_KEYS}
        self.state.original[USER_THEME_KEY] = self.user_theme.get_string("name") if self.user_theme else ""

    def _restore(self, *keys: str) -> None:
        if self.state.applied:
            for key in keys:
                _restore_key(self.iface, self.state, key, self.dark)

    def _gtk4(self, dark_scheme, light_scheme) -> None:
        if not self.targets.gtk4:
            gtk4.remove()
            return
        gtk4.install(gtk4.build(dark_scheme, light_scheme))
        self.done.append("apps GTK 4: abra de novo os que já estavam abertos")

    def _icons(self, icon_theme: str) -> None:
        if not self.targets.icons:
            self._restore("icon-theme", "accent-color")
            return
        self.iface.set_string("accent-color", system.nearest_gnome_accent(self.accent))
        self.iface.set_string("icon-theme", icon_theme)
        self.done.append(f"ícones: {icon_theme}")

    def _gtk3(self) -> None:
        if not self.targets.gtk3:
            self._restore("gtk-theme")
            return
        try:
            gtk3.build(self.folder, self.accent, self.tone, self.config.amount, self.dark)
            gtk3.copy_gtk4(self.folder, self.accent, self.dark)
        except gtk3.Gtk3ThemeError as exc:
            self.done.append(f"apps GTK 3: {exc}")
            return
        self.iface.set_string("gtk-theme", self.name)
        self.done.append("apps GTK 3")

    def _shell(self, current) -> None:
        if not self.targets.shell:
            if self.state.applied:
                _restore_user_theme(self.user_theme, self.state)
            return
        if self.user_theme is None:
            self.done.append("Shell: instale a extensão User Themes")
            return
        if system.user_theme_state() == system.USER_THEME_DISABLED:
            system.enable_user_theme()
        try:
            css = shell.build(current, self.tone, self.config.amount)
        except shell.ShellThemeError as exc:
            self.done.append(f"Shell: {exc}")
            return
        target = self.folder / "gnome-shell" / "gnome-shell.css"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(css, encoding="utf-8")
        self.user_theme.set_string("name", self.name)
        self.done.append("Shell")

    def _flatpak(self) -> None:
        if self.targets.flatpak and flatpak.available():
            if flatpak.grant():
                self.state.flatpak = True
                self.done.append("Flatpak")
        elif self.state.flatpak:
            flatpak.revoke()
            self.state.flatpak = False

    def _terminal(self) -> None:
        if self.targets.terminal and terminal.available():
            before = terminal.apply(self.palettes)
            if not self.state.terminal:
                self.state.terminal = before
            self.done.append("terminal")
        elif self.state.terminal:
            terminal.restore(self.state.terminal)
            self.state.terminal = {}

    def _save_state(self) -> None:
        self.state.applied = True
        self.state.slot = self.slot
        self.state.dark = self.dark
        self.state.save()
        log.info("tema aplicado (%s, %s)", self.name, "escuro" if self.dark else "claro")


def apply(config: ThemeConfig) -> list[str]:
    palettes = resolve(config)
    if config.follows_wallpaper:
        config.save()
    return _Applier(config, palettes).run()


def follow_scheme() -> bool:
    state = State.load()
    if not state.applied or state.dark == system.is_dark():
        return False
    apply(ThemeConfig.load())
    return True


def reset() -> list[str]:
    state = State.load()
    dark = system.is_dark()
    iface = system.interface()
    done: list[str] = []

    if gtk4.remove():
        done.append("apps GTK 4 sem o MyLinux (abra de novo os que estavam abertos)")

    if state.applied:
        for key in SETTINGS_KEYS:
            _restore_key(iface, state, key, dark)
        _restore_user_theme(system.user_theme_settings(), state)
        done.append("tema, ícones e Shell como antes")

    if state.flatpak:
        flatpak.revoke()
        done.append("Flatpak sem as permissões do MyLinux")

    if state.terminal or terminal.is_installed():
        terminal.restore(state.terminal)
        done.append("terminal com a paleta de antes")

    Gio.Settings.sync()

    for slot in SLOTS:
        shutil.rmtree(system.THEMES_DIR / _slot_name(slot), ignore_errors=True)

    State().save()
    return done or ["já estava no padrão"]
