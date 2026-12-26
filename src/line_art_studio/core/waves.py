"""Frequency waves: rows of one line that swing higher and closer together where the picture is dark."""
from __future__ import annotations

import math

from . import canvas, shapes, stipple, tour
from .art import ArtError, Line, Machine, Params
from .image import GrayImage

ROW_PITCH = 5.0  # row to row, in closest spacings: one spacing stays free between neighboring rows' crests
SHORTEST_SWING = 1.12  # width of a half wave at full darkness, in closest spacings, so its two sides stay apart
WIDEST_SWING = 2.6  # width of a half wave in light parts
FULL_SWING = 0.55  # darkness from which a wave swings its full height; lighter waves flatten
FLAT = 0.02  # darkness that is left as a straight line
LOOKS_ACROSS = 3  # places read across a half wave
LOOKS_UP = (0.2, 0.6, 1.0)  # and at these parts of its height
STEPS_PER_SWING = 7
SQUARENESS = 2.0  # how steep the sides of a close wave are; a flat one is a plain sine
MAX_POINTS = 160000


def _row_room(planes: list, y: float, amplitude: float, inset: float) -> tuple | None:
    """The x range where the whole wave height fits; the outline is convex, so its ends decide."""
    rooms = [shapes.span(planes, y + offset, inset) for offset in (-amplitude, 0.0, amplitude)]
    if any(room is None for room in rooms):
        return None
    low, high = max(room[0] for room in rooms), min(room[1] for room in rooms)
    return (low, high) if low < high else None


def _swing_shape() -> list:
    """Heights 0..1 over one half wave: steep sides and a round top."""
    top = math.tanh(SQUARENESS)
    return [math.tanh(SQUARENESS * math.sin(math.pi * step / STEPS_PER_SWING)) / top for step in range(1, STEPS_PER_SWING + 1)]


SWING = _swing_shape()


def _row(dark: list, grid: int, half: float, y: float, room: tuple, closest: float, amplitude: float) -> list:
    """One row in grid coordinates, left to right, starting on its center line.

    The upper and the lower half of every wave follow the picture on their own side of the row, so the
    picture is read twice per row. The darker side sets how close the waves are, each side its own height.
    """
    low, high = room
    row_y = half - y
    side = 2 * half

    def seen(x: float, width: float, direction: int) -> float:
        total = 0.0
        for across in range(LOOKS_ACROSS):
            at = half + x + width * (across + 0.5) / LOOKS_ACROSS
            for up in LOOKS_UP:
                total += canvas.darkness_at(dark, grid, side, at, row_y - direction * up * amplitude)
        return total / (LOOKS_ACROSS * len(LOOKS_UP))

    x, direction = low, 1
    points = [(half + x, row_y)]
    shortest = SHORTEST_SWING * closest
    steepest = 2 * amplitude / shortest  # rise and fall over the width of the closest half wave
    while x < high - shortest / 2:
        near, far = seen(x, 2 * shortest, direction), seen(x, 2 * shortest, -direction)
        darker = max(near, far)
        steepness = steepest * darker
        height = min(1.0, darker / FULL_SWING)
        width = max(shortest, min(WIDEST_SWING * closest, 2 * amplitude * height / max(steepness, 1e-6)))
        width = min(width, high - x)
        own = 0.0 if near < FLAT else min(1.0, steepest * near * width / (2 * amplitude))
        for step, rise in enumerate(SWING, 1):
            points.append((half + x + width * step / STEPS_PER_SWING, row_y - direction * amplitude * own * rise))
        x += width
        direction = -direction
    points.append((half + high, row_y))
    return points


def generate(params: Params, image: GrayImage | None, _machine: Machine, stop: stipple.Stop = stipple.never) -> Line:
    """Rows from the top, every other one run backwards, so they join into one line."""
    if image is None:
        raise ArtError("Pick an image first.")
    dark, grid = canvas.darkness_grid(image, params)
    half = canvas.half_side(params)
    closest = canvas.closest(params)
    reach = canvas.reach(params)[1]
    count = max(1, round((2 * reach + closest) / (ROW_PITCH * closest)))
    pitch = (2 * reach + closest) / count  # the rows fill the whole height
    amplitude = (pitch - closest) / 2
    top = (count - 1) * pitch / 2
    planes = shapes.half_planes(params.outline)
    points, rows = [], 0
    for index in range(count):
        stop()
        y = top - index * pitch
        room = _row_room(planes, y, amplitude, params.inset)
        if room is None:
            continue
        row = _row(dark, grid, half, y, room, closest, amplitude)
        points.extend(row[::-1] if rows % 2 else row)
        rows += 1
        if len(points) > MAX_POINTS:
            raise ArtError("These waves need too many points. Use a smaller size or a larger detail spacing.")
    points = tour.clean(canvas.keep_inside(points, half, params), params.line_width, stop)
    if len(points) < 2:
        raise ArtError("The shape is too small for waves at this detail spacing.")
    return canvas.to_line(points, half, params)
