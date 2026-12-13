from __future__ import annotations

from pathlib import Path

from gi.repository import GLib

from mylinux.theme.palette import FOREGROUND_VARS, Scheme

GTK4_DIR = Path(GLib.get_user_config_dir()) / "gtk-4.0"
CSS_NAME = "mylinux.css"

HEADER = "/* Gerado pelo MyLinux. Não edite: as mudanças somem no próximo Aplicar. */\n\n"
BEGIN = "/* mylinux: início — gerado; para tirar, use Restaurar no mylinux */"
END = "/* mylinux: fim */"


def _variables(scheme: Scheme) -> list[str]:
    lines = [f"--{name}: {color.css()};" for name, color in scheme.backgrounds.items()]
    lines += [f"--{name}: {scheme.foreground.css()};" for name in FOREGROUND_VARS]
    lines.append(f"--accent-color: {scheme.accent_text.css()};")
    return lines


def _mode_block(scheme: Scheme) -> str:
    mode = "dark" if scheme.dark else "light"
    body = "\n".join(f"    {line}" for line in _variables(scheme))
    return f"@media (prefers-color-scheme: {mode}) {{\n  :root {{\n{body}\n  }}\n}}\n"


def build(dark: Scheme, light: Scheme) -> str:
    accent = dark.accent.css()
    accent_fg = dark.accent_fg.css()
    return (
        HEADER
        + ":root {\n"
        f"  --accent-bg-color: {accent};\n"
        f"  --accent-fg-color: {accent_fg};\n"
        f"  --yaru-accent-bg-color: {accent};\n"
        "}\n\n"
        f"@define-color accent_bg_color {accent};\n"
        f"@define-color accent_fg_color {accent_fg};\n\n"
        + _mode_block(dark)
        + "\n"
        + _mode_block(light)
    )


def _strip_block(text: str) -> str:
    start = text.find(BEGIN)
    if start < 0:
        return text
    end = text.find(END, start)
    if end < 0:
        return text
    end += len(END)
    if text[end : end + 1] == "\n":
        end += 1
    return text[:start] + text[end:]


def install(css: str, folder: Path | None = None) -> Path:
    folder = folder or GTK4_DIR
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / CSS_NAME
    target.write_text(css, encoding="utf-8")

    user_css = folder / "gtk.css"
    existing = user_css.read_text(encoding="utf-8") if user_css.exists() else ""
    block = f'{BEGIN}\n@import url("{CSS_NAME}");\n{END}\n'
    user_css.write_text(block + _strip_block(existing), encoding="utf-8")
    return target


def _remove_import(user_css: Path) -> bool:
    if not user_css.exists():
        return False
    text = user_css.read_text(encoding="utf-8")
    rest = _strip_block(text)
    if rest == text:
        return False
    if rest.strip():
        user_css.write_text(rest, encoding="utf-8")
    else:
        user_css.unlink()
    return True


def remove(folder: Path | None = None) -> bool:
    folder = folder or GTK4_DIR
    changed = _remove_import(folder / "gtk.css")
    target = folder / CSS_NAME
    if target.exists():
        target.unlink()
        changed = True
    return changed


def is_installed(folder: Path | None = None) -> bool:
    folder = folder or GTK4_DIR
    user_css = folder / "gtk.css"
    return user_css.exists() and BEGIN in user_css.read_text(encoding="utf-8")


def installed_css() -> Path:
    return GTK4_DIR / CSS_NAME
