from __future__ import annotations

import colorsys
import re

HEX_COLOR = re.compile(r"#?([0-9a-fA-F]{6})")
WHITE_POINT_XY = (0.3127, 0.329)


def rgb_of(hex_color: str) -> tuple[int, int, int]:
    match = HEX_COLOR.fullmatch(hex_color.strip())
    if match is None:
        raise ValueError(hex_color)
    digits = match.group(1)
    return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)


def hex_of(red: float, green: float, blue: float) -> str:
    return "#" + "".join(f"{max(0, min(255, round(channel))):02x}" for channel in (red, green, blue))


def hex_of_hsv(hue_degrees: float, saturation: float, value: float = 1.0) -> str:
    red, green, blue = colorsys.hsv_to_rgb((hue_degrees % 360) / 360, _unit(saturation), _unit(value))
    return hex_of(red * 255, green * 255, blue * 255)


def xy_of(rgb: tuple[int, int, int]) -> tuple[float, float]:
    red, green, blue = (_linear(channel / 255) for channel in rgb)
    cie_x = red * 0.664511 + green * 0.154324 + blue * 0.162028
    cie_y = red * 0.283881 + green * 0.668433 + blue * 0.047685
    cie_z = red * 0.000088 + green * 0.072310 + blue * 0.986039
    total = cie_x + cie_y + cie_z
    if total == 0:
        return WHITE_POINT_XY
    return round(cie_x / total, 4), round(cie_y / total, 4)


def rgb_of_xy(x: float, y: float) -> tuple[int, int, int]:
    if y <= 0:
        return 255, 255, 255
    cie_x = x / y
    cie_z = (1 - x - y) / y
    linear = (
        cie_x * 1.656492 - 0.354851 - cie_z * 0.255038,
        -cie_x * 0.707196 + 1.655397 + cie_z * 0.036152,
        cie_x * 0.051713 - 0.121364 + cie_z * 1.011530,
    )
    peak = max(linear)
    if peak <= 0:
        return 255, 255, 255
    corrected = [_gamma(max(0.0, channel / peak)) for channel in linear]
    top = max(corrected)
    return tuple(round(channel / top * 255) for channel in corrected)


def mired_of(kelvin: float) -> int:
    return round(1_000_000 / kelvin)


def kelvin_of(mired: float) -> int:
    return round(1_000_000 / mired)


def _unit(value: float) -> float:
    return max(0.0, min(1.0, value))


def _linear(channel: float) -> float:
    return ((channel + 0.055) / 1.055) ** 2.4 if channel > 0.04045 else channel / 12.92


def _gamma(channel: float) -> float:
    return 1.055 * channel ** (1 / 2.4) - 0.055 if channel > 0.0031308 else 12.92 * channel
