import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio  # noqa: E402

from mylinux.ui import combo_row, spin_row, switch_row  # noqa: E402

Adw.init()


@pytest.fixture
def interface():
    return Gio.Settings.new_with_backend("org.gnome.desktop.interface", Gio.memory_settings_backend_new())


def test_switch_row(interface):
    row = switch_row(interface, "clock-show-seconds", "Segundos")
    row.set_active(True)
    assert interface.get_boolean("clock-show-seconds") is True


def test_combo_row_keeps_unknown_value(interface):
    interface.set_string("color-scheme", "prefer-light")
    row = combo_row(interface, "color-scheme", "Modo", [("default", "Padrão"), ("prefer-dark", "Escuro")])
    assert row.get_model().get_n_items() == 3
    row.set_selected(1)
    assert interface.get_string("color-scheme") == "prefer-dark"


def test_spin_row_double_with_factor(interface):
    row = spin_row(interface, "text-scaling-factor", "Texto", 80, 150, 5, factor=100)
    assert row.get_value() == 100
    row.set_value(125)
    assert abs(interface.get_double("text-scaling-factor") - 1.25) < 1e-9
