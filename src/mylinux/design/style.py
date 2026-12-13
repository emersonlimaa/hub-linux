from __future__ import annotations

import logging
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Adw, Gdk, Gtk, PangoCairo  # noqa: E402

from mylinux.design import prefs  # noqa: E402

log = logging.getLogger("mylinux")

FONT = Path(__file__).resolve().parent / "fonts" / "PlusJakartaSans.ttf"
FAMILY = "Plus Jakarta Sans"
PRIORITY = Gtk.STYLE_PROVIDER_PRIORITY_USER + 2
LIGHT_CLASS = "light"
COLOR_CLASS_PREFIX = "ml-rgb-"

PALETTES = {
    "dark": {
        "bg": "#0b0c0f", "rail": "#0f1014", "surface": "#15171c", "surface2": "#1c1f25", "surface3": "#262a32",
        "border": "rgba(255,255,255,0.07)", "border2": "rgba(255,255,255,0.14)",
        "fg": "#f2f3f5", "fg2": "#9ba1ab", "fg3": "#6b717c",
        "good": "#3ccf8e", "warning": "#f5b547", "danger": "#ff6b6b",
        "shadow": "rgba(0,0,0,0.45)", "veil": "rgba(0,0,0,0.42)", "track": "rgba(255,255,255,0.09)",
    },
    "light": {
        "bg": "#f3f4f7", "rail": "#ffffff", "surface": "#ffffff", "surface2": "#f0f1f4", "surface3": "#e6e8ec",
        "border": "rgba(15,23,42,0.08)", "border2": "rgba(15,23,42,0.16)",
        "fg": "#12141a", "fg2": "#5d6470", "fg3": "#8d939d",
        "good": "#14945a", "warning": "#b97a08", "danger": "#d64545",
        "shadow": "rgba(15,23,42,0.14)", "veil": "rgba(15,23,42,0.28)", "track": "rgba(15,23,42,0.08)",
    },
}

_font_loaded: bool | None = None


def load_font() -> bool:
    global _font_loaded
    if _font_loaded is None:
        try:
            _font_loaded = bool(PangoCairo.FontMap.get_default().add_font_file(str(FONT)))
        except Exception as exc:  # noqa: BLE001
            log.warning("MyLinux: a fonte não carregou: %s", exc)
            _font_loaded = False
    return _font_loaded


def _adwaita_colors(p: dict) -> dict[str, str]:
    return {
        "window-bg-color": p["bg"], "window-fg-color": p["fg"],
        "view-bg-color": p["surface"], "view-fg-color": p["fg"],
        "card-bg-color": p["surface"], "card-fg-color": p["fg"],
        "headerbar-bg-color": p["bg"], "headerbar-fg-color": p["fg"], "headerbar-backdrop-color": p["bg"],
        "headerbar-border-color": p["fg"], "headerbar-shade-color": "transparent",
        "sidebar-bg-color": p["rail"], "sidebar-fg-color": p["fg"], "sidebar-backdrop-color": p["rail"],
        "secondary-sidebar-bg-color": p["rail"], "secondary-sidebar-fg-color": p["fg"],
        "secondary-sidebar-backdrop-color": p["rail"],
        "dialog-bg-color": p["surface"], "dialog-fg-color": p["fg"],
        "popover-bg-color": p["surface2"], "popover-fg-color": p["fg"],
        "thumbnail-bg-color": p["surface2"], "thumbnail-fg-color": p["fg"],
        "overview-bg-color": p["bg"], "overview-fg-color": p["fg"],
        "success-color": p["good"], "warning-color": p["warning"], "error-color": p["danger"],
        "destructive-color": p["danger"],
    }


def _variables(p: dict) -> str:
    lines = [f"--ml-{k}: {v};" for k, v in p.items()]
    lines += [f"--{k}: {v};" for k, v in _adwaita_colors(p).items()]
    return " ".join(lines)


def palette_css() -> str:
    return (f"window.mylinux {{ {_variables(PALETTES['dark'])} font-family: \"{FAMILY}\", sans-serif; }}\n"
            f"window.mylinux.light {{ {_variables(PALETTES['light'])} }}\n")


def accent_css(accent_id: str) -> str:
    on_dark, on_light = prefs.accent_color(accent_id, True), prefs.accent_color(accent_id, False)
    if on_dark is None:
        return ""
    return (f"window.mylinux {{ --accent-bg-color: {on_dark}; --accent-color: {on_dark}; --accent-fg-color: #0b0c0f; }}\n"
            f"window.mylinux.light {{ --accent-bg-color: {on_light}; --accent-color: {on_light}; "
            f"--accent-fg-color: #ffffff; }}\n")


CSS = """
window.mylinux { background-color: var(--ml-bg); color: var(--ml-fg); }
window.mylinux .ml-num { font-feature-settings: "tnum"; letter-spacing: -0.02em; }
window.mylinux .ml-dim { color: var(--ml-fg2); }
window.mylinux .ml-faint { color: var(--ml-fg3); }
.ml-badge { min-width: 20px; min-height: 20px; border-radius: 10px; padding: 0 6px; background-color: var(--ml-warning);
  color: #1a1205; font-size: 11.5px; font-weight: 700; }
.ml-navbar { background-color: var(--ml-surface); border: 1px solid var(--ml-border2); border-radius: 22px; padding: 6px;
  box-shadow: 0 18px 50px var(--ml-shadow), 0 2px 8px var(--ml-shadow); }
button.ml-tab { min-height: 46px; padding: 0 14px; border-radius: 16px; color: var(--ml-fg2); font-weight: 600; font-size: 13.5px;
  background: none; border: none; box-shadow: none; }
button.ml-tab:hover { background-color: var(--ml-surface2); color: var(--ml-fg); }
button.ml-tab.current { background-color: color-mix(in srgb, var(--accent-bg-color) 16%, transparent); color: var(--ml-fg); }
button.ml-tab.current .ml-icon { color: var(--accent-color); }
.ml-navbar.narrow button.ml-tab { padding: 0 12px; }
.ml-navbar-separator { margin: 10px 4px; min-width: 1px; background-color: var(--ml-border2); }
.ml-top { padding: 18px 28px 0; min-height: 46px; }
.ml-title { font-size: 26px; font-weight: 700; letter-spacing: -0.02em; }
.ml-sections { padding: 4px; background-color: var(--ml-surface); border: 1px solid var(--ml-border); border-radius: 15px; }
.ml-sections button { min-height: 36px; padding: 0 14px; border-radius: 11px; color: var(--ml-fg2); font-weight: 500;
  font-size: 14px; background: none; box-shadow: none; transition: background-color 120ms, color 120ms; }
.ml-sections button:hover { color: var(--ml-fg); }
.ml-sections button.current { background-color: var(--ml-surface3); color: var(--ml-fg); font-weight: 600; }
button.ml-chip { min-height: 36px; padding: 0 14px; border-radius: 999px; border: 1px solid var(--ml-border);
  background-color: var(--ml-surface); color: var(--ml-fg2); font-size: 13.5px; font-weight: 500; box-shadow: none; }
button.ml-chip:hover { color: var(--ml-fg); border-color: var(--ml-border2); }
.ml-dot { min-width: 8px; min-height: 8px; border-radius: 50%; background-color: var(--ml-good);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--ml-good) 20%, transparent); }
.ml-dot.off { background-color: var(--ml-fg3); box-shadow: none; }
.ml-dot.danger { background-color: var(--ml-danger); box-shadow: 0 0 0 3px color-mix(in srgb, var(--ml-danger) 20%, transparent); }
.ml-dot.warning { background-color: var(--ml-warning); box-shadow: 0 0 0 3px color-mix(in srgb, var(--ml-warning) 20%, transparent); }
button.ml-command-mini { min-height: 40px; min-width: 240px; padding: 0 8px 0 14px; border-radius: 13px; background-color: var(--ml-surface);
  border: 1px solid var(--ml-border); color: var(--ml-fg3); font-size: 14px; font-weight: 400; box-shadow: none; }
button.ml-command-mini.narrow { min-width: 0; }
button.ml-command-mini:hover { border-color: var(--ml-border2); color: var(--ml-fg2); }
.ml-kbd { font-size: 11px; font-weight: 600; color: var(--ml-fg2); border: 1px solid var(--ml-border2); border-radius: 6px; padding: 3px 6px; }
.ml-window-buttons { margin-left: 4px; }
.ml-area headerbar { background: none; box-shadow: none; min-height: 40px; padding: 0 22px; }
.ml-inline-selector { margin: 8px 28px 0; }
.ml-area banner > revealer > widget { margin: 12px 28px 0; padding: 6px 6px 6px 16px; border-radius: 14px;
  background-color: var(--ml-surface2); border: 1px solid var(--ml-border2); color: var(--ml-fg); }
.ml-area banner > revealer > widget label { font-weight: 500; }
.ml-thumbnail { border-radius: 8px; }
.ml-content { padding: 18px 28px 40px; }
.ml-block { background-color: var(--ml-surface); border: 1px solid var(--ml-border); border-radius: 22px; padding: 18px;
  transition: border-color 150ms, background-color 150ms; }
.ml-block.tappable:hover { border-color: var(--ml-border2); }
.ml-block.plain { background: none; border: none; padding: 0; border-radius: 0; }
.ml-block-title { font-size: 14px; font-weight: 600; color: var(--ml-fg2); }
button.ml-action { color: var(--ml-fg2); font-size: 13.5px; font-weight: 600; padding: 6px 8px; margin: -6px -8px -6px 0;
  border-radius: 9px; background: none; box-shadow: none; min-height: 0; }
button.ml-action:hover { color: var(--ml-fg); background-color: var(--ml-surface2); }
menubutton.ml-info > button { color: var(--ml-fg3); min-width: 22px; min-height: 22px; padding: 0; border-radius: 50%; background: none; box-shadow: none; }
menubutton.ml-info > button:hover { color: var(--ml-fg); background-color: var(--ml-surface2); }
.ml-focus { background-image: linear-gradient(135deg, color-mix(in srgb, var(--accent-bg-color) 16%, var(--ml-surface)), var(--ml-surface) 60%);
  border-color: color-mix(in srgb, var(--accent-bg-color) 22%, var(--ml-border)); }
.ml-focus.danger { background-image: linear-gradient(135deg, color-mix(in srgb, var(--ml-danger) 15%, var(--ml-surface)), var(--ml-surface) 60%);
  border-color: color-mix(in srgb, var(--ml-danger) 26%, var(--ml-border)); }
.ml-focus-label { font-size: 13px; font-weight: 600; color: var(--ml-fg2); }
.ml-focus-title { font-size: 24px; font-weight: 700; letter-spacing: -0.02em; }
.ml-focus-supporting { color: var(--ml-fg2); }
button.ml-button { min-height: 44px; padding: 0 20px; border-radius: 13px; font-weight: 600; font-size: 14.5px;
  background-color: var(--ml-surface3); color: var(--ml-fg); box-shadow: none; }
button.ml-button:hover { background-color: color-mix(in srgb, var(--ml-surface3) 88%, var(--ml-fg)); }
button.ml-button.primary { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }
button.ml-button.primary:hover { background-color: color-mix(in srgb, var(--accent-bg-color) 88%, white); }
button.ml-button.danger { background-color: color-mix(in srgb, var(--ml-danger) 18%, var(--ml-surface2)); color: var(--ml-danger); }
button.ml-button.small { min-height: 36px; padding: 0 14px; font-size: 13.5px; border-radius: 11px; }
button.ml-button.text { background: none; color: var(--ml-fg2); padding: 0 10px; }
button.ml-button.text:hover { color: var(--ml-fg); background-color: var(--ml-surface2); }
button.ml-icon-button { min-width: 40px; min-height: 40px; padding: 0; border-radius: 12px; color: var(--ml-fg2); background: none; box-shadow: none; }
button.ml-icon-button:hover { background-color: var(--ml-surface2); color: var(--ml-fg); }
button.ml-icon-button.tinted { background-color: var(--ml-surface2); min-width: 44px; min-height: 44px; border-radius: 14px; }
button.ml-icon-button.small { min-width: 36px; min-height: 36px; }
button.ml-icon-button.primary { background-color: var(--accent-bg-color); color: var(--accent-fg-color); }
button.ml-command { min-height: 56px; padding: 0 8px 0 18px; border-radius: 18px; background-color: var(--ml-surface);
  border: 1px solid var(--ml-border); color: var(--ml-fg3); font-size: 15.5px; font-weight: 400; box-shadow: none; }
button.ml-command:hover { border-color: var(--ml-border2); }
.ml-list .ml-row { padding-left: 0; padding-right: 0; }
.ml-row { min-height: 52px; padding: 8px 6px; border-radius: 12px; }
.ml-row + .ml-row { border-top: 1px solid var(--ml-border); border-radius: 0; }
button.ml-row { background: none; box-shadow: none; font-weight: 400; }
button.ml-row:hover { background-color: var(--ml-surface2); }
.ml-row-name { font-weight: 500; }
.ml-row-subtitle { color: var(--ml-fg2); font-size: 13px; }
.ml-row-data { color: var(--ml-fg2); font-size: 13.5px; }
.ml-stripe { min-width: 3px; border-radius: 3px; background-color: var(--ml-fg3); margin: 4px 0; }
.ml-stripe.accent { background-color: var(--accent-bg-color); }
.ml-stripe.warning { background-color: var(--ml-warning); }
.ml-stripe.danger { background-color: var(--ml-danger); }
.ml-stripe.good { background-color: var(--ml-good); }
.ml-tag { min-height: 24px; padding: 0 9px; border-radius: 999px; font-size: 12px; font-weight: 600;
  background-color: var(--ml-surface2); color: var(--ml-fg2); }
.ml-tag.good { background-color: color-mix(in srgb, var(--ml-good) 16%, transparent); color: var(--ml-good); }
.ml-tag.warning { background-color: color-mix(in srgb, var(--ml-warning) 16%, transparent); color: var(--ml-warning); }
.ml-tag.danger { background-color: color-mix(in srgb, var(--ml-danger) 16%, transparent); color: var(--ml-danger); }
.ml-tag.accent { background-color: color-mix(in srgb, var(--accent-bg-color) 15%, transparent); color: var(--accent-bg-color); }
.ml-ring { color: var(--accent-bg-color); }
.ml-ring.hot { color: var(--ml-warning); }
.ml-ring-value { font-size: 17px; font-weight: 700; }
.ml-ring-label { color: var(--ml-fg2); font-size: 12.5px; font-weight: 500; }
.ml-ring-detail { color: var(--ml-fg3); font-size: 11.5px; font-feature-settings: "tnum"; }
button.ml-icon-button.power { min-width: 32px; min-height: 32px; border-radius: 10px; }
button.ml-icon-button.power.confirm { background-color: alpha(var(--ml-danger), 0.16); color: var(--ml-danger); }
.ml-footer { color: var(--ml-fg2); font-size: 13px; }
.ml-footer-strong { color: var(--ml-fg); font-weight: 600; font-size: 13px; }
.ml-big-number { font-size: 40px; font-weight: 700; letter-spacing: -0.03em; }
.ml-big-number-total { color: var(--ml-fg2); font-weight: 600; }
levelbar.ml-meter trough { min-height: 6px; border-radius: 3px; background-color: var(--ml-surface3); border: none; box-shadow: none; padding: 0; }
levelbar.ml-meter block.filled { border-radius: 3px; background-color: var(--accent-bg-color); border: none; }
levelbar.ml-meter block.empty { background: none; border: none; }
.ml-light { min-height: 128px; }
.ml-lamp { min-width: 44px; min-height: 44px; border-radius: 14px; background-color: var(--ml-surface2); color: var(--ml-fg2);
  transition: background-color 200ms, color 200ms, box-shadow 200ms; }
.ml-light-name { font-weight: 600; font-size: 15.5px; }
.ml-light-text { color: var(--ml-fg2); font-size: 13px; }
scale.ml-brightness { padding: 6px 0; margin: 0 -2px; }
scale.ml-brightness trough { min-height: 6px; border-radius: 3px; background-color: var(--ml-surface3); }
scale.ml-brightness highlight { border-radius: 3px; background-color: var(--ml-fg3); }
scale.ml-brightness slider { min-width: 18px; min-height: 18px; margin: -6px; border-radius: 50%; background-color: #ffffff;
  box-shadow: 0 1px 4px rgba(0,0,0,0.35); border: none; }
button.ml-project { padding: 12px 14px; border-radius: 14px; background-color: var(--ml-surface2); border: 1px solid transparent;
  box-shadow: none; }
button.ml-project:hover { border-color: var(--ml-border2); background-color: var(--ml-surface3); }
.ml-project-name { font-weight: 600; font-size: 14.5px; color: var(--ml-fg); }
.ml-project-subtitle { color: var(--ml-fg2); font-size: 12.5px; }
.ml-climate-modes { margin-top: 6px; }
.ml-climate.on { background-image: radial-gradient(ellipse 75% 70% at 50% 30%, rgba(96,196,255,0.16), transparent); }
.ml-climate-degree { font-size: 18px; color: var(--ml-fg2); font-weight: 600; }
button.ml-lamp.round { min-width: 68px; min-height: 68px; padding: 0; border-radius: 50%; border: none; box-shadow: none;
  background-color: var(--ml-surface2); color: var(--ml-fg2); }
button.ml-lamp.round:hover { background-color: var(--ml-surface3); color: var(--ml-fg); }
.ml-light .ml-light-name { font-size: 15px; }
.ml-light.unresponsive button.ml-lamp { opacity: 0.45; }
.ml-climate-temperature { font-size: 46px; font-weight: 700; letter-spacing: -0.03em; }
button.ml-icon-button.round { border-radius: 50%; }
menubutton.ml-color-item > button { min-width: 32px; min-height: 32px; padding: 0; border-radius: 50%; background-color: var(--ml-surface2);
  border: 1px solid var(--ml-border); box-shadow: none; }
menubutton.ml-color-item > button:hover, menubutton.ml-color-item > button:checked { background-color: var(--ml-surface3); border-color: var(--ml-border2); }
.ml-swatch { min-width: 18px; min-height: 18px; border-radius: 50%; background-color: var(--ml-fg3);
  box-shadow: inset 0 0 0 1px rgba(255,255,255,0.18); }
menubutton.ml-color-item > button:disabled .ml-swatch { opacity: 0.35; }
menubutton.ml-choice > button { min-height: 34px; padding: 0 10px 0 13px; border-radius: 11px; background-color: var(--ml-surface2);
  color: var(--ml-fg); font-size: 13px; font-weight: 600; border: none; box-shadow: none; }
menubutton.ml-choice > button:hover, menubutton.ml-choice > button:checked { background-color: var(--ml-surface3); }
popover.ml-popover > contents { padding: 12px; border-radius: 16px; }
.ml-popover-title { font-size: 12px; font-weight: 600; color: var(--ml-fg2); }
button.ml-popover-option { min-height: 36px; min-width: 176px; padding: 0 10px; border-radius: 10px; background: none; box-shadow: none;
  font-weight: 500; color: var(--ml-fg); }
button.ml-popover-option:hover { background-color: var(--ml-surface3); }
button.ml-popover-option .ml-current-mark { opacity: 0; color: var(--accent-color); }
button.ml-popover-option.current { color: var(--accent-color); font-weight: 600; }
button.ml-popover-option.current .ml-current-mark { opacity: 1; }
.ml-cover { min-width: 56px; min-height: 56px; border-radius: 15px;
  background-image: linear-gradient(135deg, #f6a75c, #e8547a 40%, #7d6bff 75%, #3fc4d6); }
.ml-music-title { font-size: 16px; font-weight: 700; }
.ml-music-subtitle { color: var(--ml-fg2); font-size: 13px; }
button.ml-play { min-width: 48px; min-height: 48px; border-radius: 50%; padding: 0; background-color: var(--ml-fg); color: var(--ml-bg); box-shadow: none; }
button.ml-play:hover { background-color: color-mix(in srgb, var(--ml-fg) 90%, var(--ml-bg)); }
button.ml-play:disabled { background-color: var(--ml-surface3); color: var(--ml-fg3); }
.ml-music button.ml-icon-button:disabled { color: var(--ml-fg3); }
.ml-volume button.ml-icon-button.small { min-width: 32px; min-height: 32px; border-radius: 50%; }
.ml-volume-value { min-width: 32px; color: var(--ml-fg2); font-size: 12.5px; font-weight: 600; font-feature-settings: "tnum"; }
scale.ml-volume-scale trough { min-height: 6px; border-radius: 3px; background-color: var(--ml-surface3); }
scale.ml-volume-scale highlight { border-radius: 3px; background-color: var(--accent-bg-color); }
scale.ml-volume-scale slider { min-width: 20px; min-height: 20px; margin: -7px; border-radius: 50%; background-color: #ffffff;
  box-shadow: 0 1px 4px rgba(0,0,0,0.35); border: none; }
button.ml-scene { padding: 14px; min-height: 96px; border-radius: 16px; background-color: var(--ml-surface2);
  border: 1px solid transparent; box-shadow: none; font-weight: 400; transition: background-color 150ms, border-color 150ms; }
button.ml-scene:hover { border-color: var(--ml-border2); }
button.ml-scene .ml-icon { color: var(--ml-fg2); }
.ml-scene-name { font-weight: 600; font-size: 14.5px; }
.ml-scene-subtitle { color: var(--ml-fg2); font-size: 12.5px; }
button.ml-scene.active { background-color: color-mix(in srgb, var(--accent-bg-color) 15%, transparent);
  border-color: color-mix(in srgb, var(--accent-bg-color) 40%, transparent); }
button.ml-scene.active .ml-icon, button.ml-scene.active .ml-scene-subtitle { color: var(--accent-bg-color); }
button.ml-server { padding: 13px 15px; border-radius: 16px; background-color: var(--ml-surface2); border: 1px solid transparent;
  box-shadow: none; font-weight: 400; }
button.ml-server:hover { border-color: var(--ml-border2); background-color: var(--ml-surface3); }
button.ml-server.off { background-color: transparent; border-color: var(--ml-border); }
button.ml-server.off:hover { border-color: var(--ml-border2); }
button.ml-server.off .ml-server-name { color: var(--ml-fg2); font-weight: 500; }
button.ml-server.failed { border-color: color-mix(in srgb, var(--ml-danger) 45%, transparent); }
.ml-server-name { font-weight: 600; font-size: 14.5px; color: var(--ml-fg); }
.ml-server-subtitle { color: var(--ml-fg2); font-size: 12.5px; }
levelbar.ml-meter.warning block.filled { background-color: var(--ml-warning); }
levelbar.ml-meter.danger block.filled { background-color: var(--ml-danger); }
.ml-pip { min-width: 14px; min-height: 14px; border-radius: 5px; background-color: color-mix(in srgb, var(--ml-good) 85%, transparent); }
.ml-pip.failed { background-color: var(--ml-danger); }
.ml-pip.starting, .ml-pip.stopping { background-color: var(--accent-bg-color); }
.ml-pip.off { background-color: var(--ml-surface3); }
.ml-scrim { background-color: var(--ml-veil); }
.ml-panel { background-color: var(--ml-surface); border: 1px solid var(--ml-border); border-radius: 24px;
  box-shadow: 0 18px 50px var(--ml-shadow); margin: 12px; }
.ml-panel-header { padding: 16px 16px 6px 20px; }
.ml-panel-title { font-size: 19px; font-weight: 700; letter-spacing: -0.01em; }
.ml-panel-body { padding: 8px 20px 20px; }
.ml-panel-footer { padding: 14px 20px 20px; border-top: 1px solid var(--ml-border); }
.ml-panel-heading { font-size: 13px; font-weight: 600; color: var(--ml-fg2); }
button.ml-color-button { min-width: 40px; min-height: 40px; border-radius: 50%; padding: 0; box-shadow: inset 0 0 0 1px rgba(255,255,255,0.15); }
button.ml-suggestion { min-height: 34px; padding: 0 12px; border-radius: 11px; background-color: var(--ml-surface2);
  color: var(--ml-fg2); font-size: 13px; font-weight: 500; box-shadow: none; }
button.ml-suggestion:hover { color: var(--ml-fg); }
.ml-bubble { padding: 10px 14px; border-radius: 16px; background-color: var(--ml-surface2); }
.ml-message.mine .ml-bubble { background-color: var(--accent-bg-color); color: var(--accent-fg-color); border-bottom-right-radius: 6px; }
.ml-message.pc .ml-bubble { border-bottom-left-radius: 6px; }
.ml-message-meta { font-size: 11.5px; color: var(--ml-fg3); }
.ml-composer { padding: 6px 6px 6px 14px; border-radius: 16px; background-color: var(--ml-surface2); border: 1px solid var(--ml-border); }
.ml-composer text, .ml-composer entry { background: none; box-shadow: none; border: none; outline: none; min-height: 40px; }
.ml-segments { padding: 3px; border-radius: 12px; background-color: var(--ml-surface2); }
.ml-segments button { min-height: 32px; padding: 0 11px; border-radius: 9px; font-size: 13px; font-weight: 600;
  color: var(--ml-fg2); background: none; box-shadow: none; }
.ml-segments button.current { background-color: var(--ml-surface); color: var(--ml-fg); box-shadow: 0 1px 3px rgba(0,0,0,0.2); }
.ml-editing .ml-block { border: 1px solid color-mix(in srgb, var(--accent-bg-color) 45%, transparent); }
.ml-editing .ml-block.plain { border-radius: 22px; padding: 12px; }
.ml-sizes-name { font-weight: 700; font-size: 15px; }
.ml-sizes-current { color: var(--ml-fg2); font-size: 12.5px; }
@keyframes ml-rise { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
.ml-enter > * { animation: ml-rise 320ms cubic-bezier(0.22, 1, 0.36, 1) both; }
"""


def _color_rules(color: str) -> str:
    css_class = color_class_name(color)
    return (
        f".ml-light.lit.{css_class} {{ background-image: radial-gradient(ellipse 80% 70% at 50% 32%, "
        f"color-mix(in srgb, {color} 26%, transparent), transparent); "
        f"border-color: color-mix(in srgb, {color} 34%, var(--ml-border)); }}\n"
        f".ml-light.lit.{css_class} .ml-lamp {{ background-color: {color}; color: #16130c; "
        f"box-shadow: 0 0 22px color-mix(in srgb, {color} 55%, transparent); }}\n"
        f".ml-light.lit.{css_class} .ml-lamp.round {{ box-shadow: 0 0 0 6px color-mix(in srgb, {color} 16%, transparent), "
        f"0 0 36px color-mix(in srgb, {color} 55%, transparent); }}\n"
        f".ml-swatch.{css_class} {{ background-color: {color}; }}\n"
        f".ml-light.lit.{css_class} scale.ml-brightness highlight {{ background-color: {color}; }}\n"
        f"button.ml-color-button.{css_class} {{ background-color: {color}; }}\n"
        f"button.ml-color-button.{css_class}.current {{ box-shadow: 0 0 0 2px var(--ml-surface), 0 0 0 4px {color}; }}\n"
    )


def color_class_name(color: str) -> str:
    return f"{COLOR_CLASS_PREFIX}{color.lower().lstrip('#')}"


class Visual:
    def __init__(self, window: Gtk.Window) -> None:
        self.window = window
        load_font()
        display = Gdk.Display.get_default()
        self._base = Gtk.CssProvider()
        self._base.connect("parsing-error", _css_error)
        self._base.load_from_string(palette_css() + CSS)
        Gtk.StyleContext.add_provider_for_display(display, self._base, PRIORITY)
        self._accent = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(display, self._accent, PRIORITY + 1)
        self._colors = Gtk.CssProvider()
        self._colors_seen: set[str] = set()
        Gtk.StyleContext.add_provider_for_display(display, self._colors, PRIORITY + 1)
        window.add_css_class("mylinux")
        self._style = Adw.StyleManager.get_default()
        self._style.connect("notify::dark", lambda *_: self._follow_scheme())
        self.apply()

    def apply(self) -> None:
        schemes = {"dark": Adw.ColorScheme.FORCE_DARK, "light": Adw.ColorScheme.FORCE_LIGHT}
        self._style.set_color_scheme(schemes.get(prefs.theme(), Adw.ColorScheme.DEFAULT))
        self._accent.load_from_string(accent_css(prefs.accent()) or "window.mylinux {}")
        self._follow_scheme()

    @property
    def is_dark(self) -> bool:
        return self._style.get_dark()

    def _follow_scheme(self) -> None:
        if self.is_dark:
            self.window.remove_css_class(LIGHT_CLASS)
        else:
            self.window.add_css_class(LIGHT_CLASS)

    def color_class(self, color: str) -> str:
        color = color.lower()
        if color not in self._colors_seen:
            self._colors_seen.add(color)
            rules = "".join(_color_rules(c) for c in sorted(self._colors_seen))
            self._colors.load_from_string(rules)
        return color_class_name(color)

    def paint(self, widget: Gtk.Widget, color: str) -> None:
        for css_class in widget.get_css_classes():
            if css_class.startswith(COLOR_CLASS_PREFIX):
                widget.remove_css_class(css_class)
        widget.add_css_class(self.color_class(color))


def _css_error(_provider, section, error) -> None:
    log.warning("MyLinux: CSS %s: %s", section.to_string() if section else "?", error.message)
