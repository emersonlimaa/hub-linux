from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("check_css_classes", ROOT / "tools" / "check_css_classes.py")
check_css_classes = sys.modules.setdefault(SPEC.name, importlib.util.module_from_spec(SPEC))
SPEC.loader.exec_module(check_css_classes)

SAMPLE = '''
from gi.repository import Gtk

CSS = """
.ml-card { padding: 4px; }
.ml-card.good { color: green; }
.ml-forgotten { color: red; }
"""
TONES = {"ok": "good", "bad": "danger"}


def label(text, *classes):
    return Gtk.Label(label=text, css_classes=list(classes))


def card(state):
    widget = label("x", "ml-card", "ml-missing")
    widget.add_css_class(TONES.get(state, ""))
    return widget
'''


def _report(tmp_path: Path, source: str) -> tuple[list[str], list[str]]:
    path = tmp_path / "mylinux" / "sample.py"
    path.parent.mkdir()
    path.write_text(source, encoding="utf-8")
    return check_css_classes.Checker([path]).report()


def test_package_classes_are_defined_and_used():
    assert check_css_classes.Checker(sorted(check_css_classes.PACKAGE.rglob("*.py"))).report() == ([], [])


def test_reports_undefined_classes_through_helpers_and_lookups(tmp_path):
    undefined, _unused = _report(tmp_path, SAMPLE)
    assert undefined == ["danger", "ml-missing"]


def test_reports_unused_classes(tmp_path):
    _undefined, unused = _report(tmp_path, SAMPLE)
    assert unused == ["ml-forgotten"]


def test_dynamic_prefixes_match(tmp_path):
    source = '''
CSS = f""".ml-rgb-{"ab"} {{ color: red; }}"""
PREFIX = "ml-rgb-"


def paint(widget, color):
    widget.add_css_class(f"{PREFIX}{color}")
'''
    assert _report(tmp_path, source) == ([], [])


def test_stock_classes_are_allowed(tmp_path):
    source = '''
def build(widget):
    widget.add_css_class("dim-label")
    widget.add_css_class(f"title-{2}")
'''
    assert _report(tmp_path, source) == ([], [])
