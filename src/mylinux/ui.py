from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

_loaded: set[int] = set()
_user_css: Gtk.CssProvider | None = None


def add_css(css: str) -> None:
    key = hash(css)
    if key in _loaded:
        return
    _loaded.add(key)

    provider = Gtk.CssProvider()
    provider.load_from_string(css)
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


_following_scheme = False


def _follow_app_scheme(provider: Gtk.CssProvider) -> None:
    dark = Adw.StyleManager.get_default().get_dark()
    provider.set_property(
        "prefers-color-scheme", Gtk.InterfaceColorScheme.DARK if dark else Gtk.InterfaceColorScheme.LIGHT
    )


def reload_user_css(path=None) -> None:
    global _user_css, _following_scheme
    display = Gdk.Display.get_default()
    if _user_css is not None:
        Gtk.StyleContext.remove_provider_for_display(display, _user_css)
        _user_css = None
    if path is not None and path.exists():
        provider = Gtk.CssProvider()
        _follow_app_scheme(provider)
        provider.load_from_path(str(path))
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        _user_css = provider
        if not _following_scheme:
            Adw.StyleManager.get_default().connect(
                "notify::dark", lambda *_: _user_css is not None and _follow_app_scheme(_user_css)
            )
            _following_scheme = True


def settings_for(schema_id: str) -> Gio.Settings | None:
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup(schema_id, True) is None:
        return None
    return Gio.Settings.new(schema_id)


def switch_row(settings: Gio.Settings, key: str, title: str, subtitle: str = "") -> Adw.SwitchRow:
    row = Adw.SwitchRow(title=title, subtitle=subtitle)
    settings.bind(key, row, "active", Gio.SettingsBindFlags.DEFAULT)
    return row


def combo_row(
    settings: Gio.Settings, key: str, title: str, choices: list[tuple[str, str]], subtitle: str = ""
) -> Adw.ComboRow:
    values = [value for value, _label in choices]
    labels = [label for _value, label in choices]
    current = settings.get_string(key)
    if current not in values:
        values.append(current)
        labels.append("Personalizado")

    row = Adw.ComboRow(title=title, subtitle=subtitle, model=Gtk.StringList.new(labels))
    row.set_selected(values.index(current))
    row.connect("notify::selected", lambda r, _p: settings.set_string(key, values[r.get_selected()]))
    return row


def spin_row(
    settings: Gio.Settings, key: str, title: str, low: float, high: float, step: float, factor: float = 1
) -> Adw.SpinRow:
    is_double = settings.get_value(key).get_type_string() == "d"
    row = Adw.SpinRow.new_with_range(low, high, step)
    row.set_title(title)
    row.set_value(settings.get_double(key) * factor if is_double else settings.get_int(key) * factor)

    def changed(r, _p) -> None:
        value = r.get_value() / factor
        if is_double:
            settings.set_double(key, value)
        else:
            settings.set_int(key, round(value))

    row.connect("notify::value", changed)
    return row
