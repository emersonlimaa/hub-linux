import time

import pytest

from mylinux.phone import script_runner, scripts
from mylinux.phone.scripts import Script


def gtk_ready():
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk

    Adw.init()
    if Gdk.Display.get_default() is None:
        pytest.skip("sem tela")


class Window:
    def __init__(self):
        self.toasts = []

    def toast(self, message):
        self.toasts.append(message)


class Hands:
    def __init__(self):
        self.calls = []

    def back(self):
        self.calls.append("back")


@pytest.fixture(autouse=True)
def scripts_file(tmp_path, monkeypatch):
    monkeypatch.setattr(scripts, "FILE", tmp_path / "phone" / "scripts.json")
    monkeypatch.setattr(script_runner, "LOCK_FILE", tmp_path / "script.lock")


def test_step_form_builds_a_valid_tap():
    gtk_ready()
    from mylinux.remote.phone_scripts import StepDialog

    dialog = StepDialog("tap", {"type": "tap"}, lambda step: None)
    assert not dialog.confirm.get_sensitive() and "Diga em que tocar" in dialog.confirm.get_tooltip_text()
    target, text, index = [row for field in dialog.fields for row in field.rows]
    target.set_selected(list(scripts.TAP_TARGETS).index("description"))
    text.set_text("Tirar foto")
    index.set_value(2)
    assert dialog.confirm.get_sensitive()
    assert scripts.check_step(dialog.step()) == {"type": "tap", "description": "Tirar foto", "index": 1}


def test_step_form_starts_from_the_step_being_edited():
    gtk_ready()
    from mylinux.remote.phone_scripts import StepDialog

    dialog = StepDialog("wait", {"type": "wait", "seconds": 3}, lambda step: None)
    assert dialog.step() == {"type": "wait", "seconds": 3} and dialog.confirm.get_sensitive()
    swipe = StepDialog("swipe", {"type": "swipe", "direction": "left"}, lambda step: None)
    assert swipe.step() == {"type": "swipe", "direction": "left"}


def test_script_dialog_adds_moves_and_removes_steps():
    gtk_ready()
    from mylinux.remote.phone_scripts import ScriptDialog

    dialog = ScriptDialog(Script("", "", []), lambda script: None)
    assert not dialog.save_button.get_sensitive()
    dialog.add_step("back")
    dialog.add_step("home")
    dialog.move_step(1, -1)
    assert dialog.script.steps == [{"type": "home"}, {"type": "back"}]
    assert not dialog.save_button.get_sensitive()
    dialog.name_row.set_text("Sair")
    assert dialog.save_button.get_sensitive()
    dialog.remove_step(0)
    dialog.remove_step(0)
    assert not dialog.save_button.get_sensitive()


def test_group_lists_scripts_and_runs_one_with_a_final_toast(monkeypatch):
    gtk_ready()
    from gi.repository import GLib

    from mylinux.remote.phone_scripts import EMPTY_TITLE, PhoneScriptsGroup

    window = Window()
    group = PhoneScriptsGroup(window)
    assert [row.get_title() for row in group.rows] == [EMPTY_TITLE]

    saved = scripts.put(Script("", "Voltar & sair", [{"type": "back"}]))
    group.refresh()
    assert group.rows[0].get_title() == "Voltar &amp; sair" and group.rows[0].get_subtitle() == "1 passo"

    hands = Hands()
    monkeypatch.setattr(script_runner, "ready_hands", lambda: hands)
    group.run_script(saved)
    deadline = time.monotonic() + 5
    while not window.toasts and time.monotonic() < deadline:
        GLib.MainContext.default().iteration(False)
    assert window.toasts == ["“Voltar & sair” terminou: 1 passo"] and hands.calls == ["back"]
