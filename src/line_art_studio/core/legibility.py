"""Tells whether a photo will still read once it is drawn with one line.

A line picture can only show what is larger than a couple of line spacings. So the photo is averaged
over cells of that size; what the averaging removes is detail the print cannot hold, and what is left
must still have light and dark in it.
"""
from __future__ import annotations

from .image import GrayImage

CELL_PER_SPACING = 2.0  # one light-to-dark change needs about two neighboring lines
LOW_SHARE, HIGH_SHARE = 0.05, 0.95
FLAT_SPREAD = 0.30  # cells this close in tone print as one gray field
FINE_DEVIATION = 0.15  # gray after averaging, but this lively before it: the detail is there, only too small
LOST_SHARE = 0.45  # a portrait loses a third and reads well; lettering and crowds lose far more

GOOD, TOO_FINE, TOO_FLAT = "good", "too_fine", "too_flat"


def _cell_means(image: GrayImage, columns: int, rows: int) -> tuple:
    """The mean tone of each cell and the picture's variance inside the cells."""
    sums, squares, counts = ([0] * (columns * rows) for _ in range(3))
    column_of = [min(columns - 1, x * columns // image.width) for x in range(image.width)]
    for y in range(image.height):
        base = min(rows - 1, y * rows // image.height) * columns
        row = image.data[y * image.width:(y + 1) * image.width]
        for x, value in enumerate(row):
            cell = base + column_of[x]
            sums[cell] += value
            squares[cell] += value * value
            counts[cell] += 1
    filled = [index for index, count in enumerate(counts) if count]
    means = [sums[index] / counts[index] for index in filled]
    inside = sum(squares[index] - sums[index] ** 2 / counts[index] for index in filled) / sum(counts)
    return means, inside


def _variance(values: list) -> float:
    mean = sum(values) / len(values)
    return sum((value - mean) ** 2 for value in values) / len(values)


def read(image: GrayImage, width: float, height: float, spacing: float) -> dict:
    """`spread`: tone range left after drawing, 0..1. `lost`: share of the detail finer than the line."""
    cell = spacing * CELL_PER_SPACING
    columns = max(2, min(image.width, round(width / cell)))
    rows = max(2, min(image.height, round(height / cell)))
    means, inside = _cell_means(image, columns, rows)
    ordered = sorted(means)
    last = len(ordered) - 1
    spread = (ordered[round(last * HIGH_SHARE)] - ordered[round(last * LOW_SHARE)]) / 255
    kept = _variance(means)
    lost = (inside / (inside + kept)) ** 0.5 if inside + kept else 0.0
    if spread < FLAT_SPREAD:
        verdict = TOO_FINE if inside ** 0.5 / 255 > FINE_DEVIATION else TOO_FLAT
    else:
        verdict = TOO_FINE if lost > LOST_SHARE else GOOD
    return {"verdict": verdict, "spread": round(spread, 3), "lost": round(lost, 3)}
