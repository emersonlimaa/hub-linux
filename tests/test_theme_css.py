import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mylinux.theme import flatpak, gtk3, gtk4, shell
from mylinux.theme.color import Color
from mylinux.theme.palette import PRESETS, find_preset, scheme

ROOT = Path(__file__).resolve().parent.parent
SHELL_LIBS = ("/usr/lib/gnome-shell", "/usr/lib/x86_64-linux-gnu/mutter-18")


def _schemes(preset_id: str):
    preset = find_preset(preset_id)
    return preset, scheme(preset.accent, preset.tone, preset.amount, True), scheme(
        preset.accent, preset.tone, preset.amount, False
    )


def test_gtk4_css_parses():
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk

    for preset in PRESETS:
        _p, dark, light = _schemes(preset.id)
        errors = []
        provider = Gtk.CssProvider()
        provider.connect("parsing-error", lambda _p, _s, err: errors.append(err.message))
        provider.load_from_string(gtk4.build(dark, light))
        assert errors == [], preset.id


def test_gtk4_block_keeps_user_css(tmp_path):
    user = tmp_path / "gtk.css"
    user.write_text("window { opacity: 0.99; }\n")
    _p, dark, light = _schemes("ocean")

    gtk4.install(gtk4.build(dark, light), tmp_path)
    gtk4.install(gtk4.build(dark, light), tmp_path)
    text = user.read_text()
    assert text.startswith(gtk4.BEGIN)
    assert text.count(gtk4.BEGIN) == 1
    assert "opacity: 0.99" in text

    assert gtk4.remove(tmp_path)
    assert user.read_text() == "window { opacity: 0.99; }\n"
    assert not (tmp_path / gtk4.CSS_NAME).exists()


def test_gtk4_remove_deletes_file_it_created(tmp_path):
    _p, dark, light = _schemes("grape")
    gtk4.install(gtk4.build(dark, light), tmp_path)
    gtk4.remove(tmp_path)
    assert not (tmp_path / "gtk.css").exists()


@pytest.mark.skipif(not Path("/usr/share/themes/Yaru-purple-dark").exists(), reason="sem Yaru")
@pytest.mark.parametrize("dark", [True, False])
def test_gtk3_theme_parses(tmp_path, dark):
    preset, _d, _l = _schemes("forest")
    gtk3.build(tmp_path, Color.parse(preset.accent), Color.parse(preset.tone), preset.amount, dark)

    css = tmp_path / "gtk-3.0" / "gtk.css"
    assert (tmp_path / "gtk-3.0" / ("assets-dark" if dark else "assets-light")).is_dir()

    separate_gtk3_process = (
        "import sys, gi\n"
        "gi.require_version('Gtk', '3.0')\n"
        "from gi.repository import Gtk\n"
        "p = Gtk.CssProvider()\n"
        "p.load_from_path(sys.argv[1])\n"
        "print('ok')\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", separate_gtk3_process, str(css)], capture_output=True, text=True, check=False
    )
    assert result.stdout.strip() == "ok", result.stderr

    yaru_purple = "#7460d4"
    assert yaru_purple not in css.read_text()


@pytest.mark.skipif(shutil.which("gjs") is None, reason="sem gjs")
@pytest.mark.parametrize("preset_id", ["ubuntu", "midnight", "amber"])
@pytest.mark.parametrize("dark", [True, False])
def test_shell_css_parses_with_st(tmp_path, preset_id, dark):
    preset, dark_scheme, light_scheme = _schemes(preset_id)
    try:
        css = shell.build(dark_scheme if dark else light_scheme, Color.parse(preset.tone), preset.amount)
    except shell.ShellThemeError:
        pytest.skip("sem o tema do Shell")

    assert "-st-accent-color" not in css
    target = tmp_path / "gnome-shell.css"
    target.write_text(css)

    env = {
        "GI_TYPELIB_PATH": ":".join(SHELL_LIBS),
        "LD_LIBRARY_PATH": ":".join(SHELL_LIBS),
        "PATH": "/usr/bin:/bin",
    }
    result = subprocess.run(
        ["gjs", "-m", str(ROOT / "tools" / "check_shell_css.js"), str(target)],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if "Typelib file for namespace 'St'" in result.stderr:
        pytest.skip("sem o St do GNOME Shell")
    assert result.stdout.strip() == "ok", result.stdout + result.stderr


def test_flatpak_revoke_keeps_other_permissions(tmp_path, monkeypatch):
    overrides = tmp_path / "global"
    overrides.write_text(
        "[Context]\nfilesystems=xdg-config/gtk-3.0:ro;xdg-config/gtk-4.0:ro;xdg-data/themes:ro;~/Music:ro;\n"
    )
    monkeypatch.setattr(flatpak, "OVERRIDES", overrides)
    flatpak.revoke()
    text = overrides.read_text()
    assert "gtk-4.0" not in text
    assert "~/Music:ro" in text


def test_flatpak_revoke_removes_file_it_filled(tmp_path, monkeypatch):
    overrides = tmp_path / "global"
    overrides.write_text("[Context]\nfilesystems=xdg-config/gtk-3.0:ro;xdg-config/gtk-4.0:ro;xdg-data/themes:ro;\n")
    monkeypatch.setattr(flatpak, "OVERRIDES", overrides)
    flatpak.revoke()
    assert not overrides.exists()


def test_every_preset_id_is_unique_and_findable():
    ids = [preset.id for preset in PRESETS]
    assert len(ids) == len(set(ids))
    assert all(find_preset(preset_id).id == preset_id for preset_id in ids)
    assert find_preset("missing") is None


def test_gtk4_css_has_both_modes_and_the_accent():
    preset, dark, light = _schemes("ocean")
    css = gtk4.build(dark, light)
    assert "@media (prefers-color-scheme: dark)" in css
    assert "@media (prefers-color-scheme: light)" in css
    assert f"--accent-bg-color: {Color.parse(preset.accent).hex()};" in css
