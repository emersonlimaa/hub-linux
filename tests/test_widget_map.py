import pytest

from mylinux.mural.layout import Monitor
from mylinux.widgets import model
from mylinux.widgets.deskmap import MARGIN, _snap, monitor_name

PRIMARY = Monitor("DP-3", 1920, 0, 2560, 1440, 1.0, 0, True, "ACME", "View27")


def test_clamp_keeps_the_widget_inside_like_the_extension():
    assert model.clamp(2500, 1400, 200, 220, 2560, 1440) == (2360, 1220)
    assert model.clamp(-30, -5, 200, 220, 2560, 1440) == (0, 0)
    assert model.clamp(50, 50, 3000, 2000, 2560, 1440) == (0, 0)


@pytest.mark.parametrize(
    ("x", "y", "words"),
    [
        (0, 1216, "embaixo à esquerda"),
        (1180, 610, "no centro"),
        (2350, 0, "em cima à direita"),
        (1200, 0, "em cima, no meio"),
    ],
)
def test_region_names_the_spot_by_the_widget_center(x, y, words):
    assert model.region(x, y, 207, 224, 2560, 1440) == words


def test_anchors_respect_the_margin():
    assert model.anchor(0, 0, 200, 100, 2560, 1440, MARGIN) == (MARGIN, MARGIN)
    assert model.anchor(1, 1, 200, 100, 2560, 1440, MARGIN) == (1180, 670)
    assert model.anchor(2, 2, 200, 100, 2560, 1440, MARGIN) == (2560 - 200 - MARGIN, 1440 - 100 - MARGIN)


def test_snap_sticks_to_margin_and_center_and_reports_guides():
    x, y, guides = _snap(30, 668, 200, 100, PRIMARY, reach=12)
    assert (x, y) == (MARGIN, 670)
    assert guides == (("v", MARGIN), ("h", 720))
    assert _snap(400, 300, 200, 100, PRIMARY, reach=12) == (400, 300, ())


def test_monitor_name_prefers_the_model():
    assert monitor_name(PRIMARY) == "ACME View27"
    assert monitor_name(Monitor("HDMI-1", 0, 0, 1920, 1080, 1.0, 0, False)) == "HDMI-1"


def test_snap_to_the_far_edge_only():
    x, y, guides = _snap(2330, 300, 200, 100, PRIMARY, reach=12)
    assert (x, y) == (2560 - 200 - MARGIN, 300)
    assert guides == (("v", 2560 - MARGIN),)
