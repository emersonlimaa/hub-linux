import math

from mylinux.design import data, icons


def test_relative_and_absolute_path():
    assert icons.parse_path("M3 10.5 12 3l9 7.5V20h-5z") == [
        ("M", 3, 10.5), ("L", 12, 3), ("L", 21, 10.5), ("L", 21, 20), ("L", 16, 20), ("Z",)]
    ops = icons.parse_path("M1 1c.7.5 1.1 1.3 1.1 2.2")
    assert ops[1][0] == "C" and ops[1][1:3] == (1.7, 1.5)


def test_smooth_and_quadratic_curves():
    ops = icons.parse_path("M0 0C1 1 2 1 3 0S5 -1 6 0")
    assert ops[2][:3] == ("C", 4, -1)
    ops = icons.parse_path("M0 0Q3 3 6 0T12 0")
    assert ops[1] == ("C", 2, 2, 4, 2, 6, 0)
    assert ops[2][1:3] == (8, -2) and ops[2][5:] == (12, 0)


def test_arc_becomes_curves_and_reaches_the_end():
    ops = icons.parse_path("M12 3a9 9 0 1 0 0 18")
    assert all(op[0] == "C" for op in ops[1:])
    assert math.isclose(ops[-1][5], 12, abs_tol=1e-6) and math.isclose(ops[-1][6], 21, abs_tol=1e-6)
    assert len(ops) == 3 and ops[1][5] < 12


def test_every_icon_fits_the_square():
    for name in icons.ICONS:
        shapes = icons.shapes(name)
        assert shapes, name
        for ops, _fill in shapes:
            for op in ops:
                assert all(-1 <= v <= 25 for v in op[1:]), (name, op)


def test_unknown_name_draws_nothing():
    assert icons.shapes("missing") == []


def test_every_device_has_its_drawing():
    for name in set(data.DEVICE_ICONS.values()) | {data.DEFAULT_DEVICE_ICON}:
        assert icons.shapes(name), name
