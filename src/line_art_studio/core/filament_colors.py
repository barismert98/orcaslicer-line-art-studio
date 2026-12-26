"""Picks the two loaded filaments that show a line picture best."""
from __future__ import annotations

from itertools import combinations

RED_WEIGHT, GREEN_WEIGHT, BLUE_WEIGHT = 0.2126, 0.7152, 0.0722  # Rec. 709 luminance


def lightness(color: str) -> float:
    """0 for black, 1 for white, from "#RRGGBB"."""
    red, green, blue = (int(color[start:start + 2], 16) / 255 for start in (1, 3, 5))
    return RED_WEIGHT * red + GREEN_WEIGHT * green + BLUE_WEIGHT * blue


def best_pair(colors: list) -> tuple:
    """Slots (from 1) for base and line: the greatest difference in lightness, with the lighter one as base.

    Dark lines on a light base draw a photo the way ink does. One filament takes both parts.
    """
    if len(colors) < 2:
        return 1, 1
    first, second = max(
        combinations(range(len(colors)), 2),
        key=lambda pair: abs(lightness(colors[pair[0]]) - lightness(colors[pair[1]])),
    )
    if lightness(colors[first]) < lightness(colors[second]):
        first, second = second, first
    return first + 1, second + 1
