"""Chooses the points the line will visit: many where the picture is dark, few where it is light."""
from __future__ import annotations

import math
import random
from typing import Callable

MIN_DARK = 0.04  # lighter than this stays empty
OUTSIDE = -1.0  # a grid value for pixels beyond the art's outline
SPACING_RANGE = 8  # the widest spacing, as a multiple of the densest
PIXELS_PER_SPACING = 3  # of the grid the points are picked from
MAX_PIXELS = 1000  # its longest side
DISC_SHARE = 0.86  # free disc around a new point, as a part of the wanted spacing: spreading opens the rest
TONE_STEPS = 24  # darker pixels are served first, in this many steps, so a dark edge stays full
SPREAD_ROUNDS = 6
SPREAD_NEIGHBORS = 6
SPREAD_TARGET = 1.12  # points push each other apart up to this many wanted spacings
STAYS_DARK = 0.6  # a point may not move to a place lighter than this part of where it began, so edges stay sharp
SPREAD_PUSH = 0.45  # share of the missing gap one point covers in a round
TYPICAL_FILL = 0.95  # points per square of the wanted spacing
KEEP_FRACTION = 0.84  # spreading may not leave two points closer than this part of the densest spacing


class Canceled(Exception):
    """A newer request replaced this one."""


Stop = Callable[[], None]


def never() -> None:
    return None


def estimate_points(dark: list, grid: int, side: float, spacing: float) -> int:
    """How many points the picture will need. Spacing goes with 1 / darkness."""
    total = sum(d * d for d in dark if d >= MIN_DARK)
    return int(TYPICAL_FILL * total * (side / grid) ** 2 / (spacing * spacing))


def _wanted_spacing(darkness: float, spacing: float) -> float:
    """The line's ink per area goes with 1 / spacing, so spacing is the densest one over darkness."""
    return min(spacing * SPACING_RANGE, spacing / darkness)


def _scatter(dark: list, grid: int, side: float, spacing: float, stop: Stop) -> list:
    """Points in random order, each keeping a disc free around itself, until no pixel is free."""
    rng = random.Random(1)
    size = max(8, min(MAX_PIXELS, int(side / spacing * PIXELS_PER_SPACING)))
    pixel = side / size
    picked = [min(grid - 1, int((i + 0.5) * grid / size)) for i in range(size)]
    free = bytearray(size * size)
    steps: list = [[] for _ in range(TONE_STEPS + 1)]
    for row in range(size):
        line = dark[picked[row] * grid : (picked[row] + 1) * grid]
        for column in range(size):
            darkness = line[picked[column]]
            if darkness >= MIN_DARK:
                cell = row * size + column
                free[cell] = 1
                steps[int(darkness * TONE_STEPS)].append(cell)
    points = []
    for step in reversed(steps):
        stop()
        rng.shuffle(step)
        for cell in step:
            if not free[cell]:
                continue
            row, column = divmod(cell, size)
            darkness = dark[picked[row] * grid + picked[column]]
            points.append(((column + rng.random()) * pixel, (row + rng.random()) * pixel))
            radius = _wanted_spacing(darkness, spacing) * DISC_SHARE / pixel
            limit = radius * radius
            for y in range(max(0, row - int(radius)), min(size, row + int(radius) + 1)):
                half = int(math.sqrt(limit - (y - row) ** 2))
                start, end = y * size + max(0, column - half), y * size + min(size, column + half + 1)
                free[start:end] = bytes(end - start)
    return points


def _spread(points: list, dark: list, grid: int, side: float, spacing: float, stop: Stop) -> list:
    """Neighbors push each other to an even distance; a push into a white or outside place is refused."""
    scale, last = grid / side, grid - 1

    def darkness(x: float, y: float) -> float:
        return dark[min(last, int(y * scale)) * grid + min(last, int(x * scale))]

    began = [darkness(x, y) for x, y in points]
    wanted = [_wanted_spacing(max(MIN_DARK, value), spacing) * SPREAD_TARGET / 2 for value in began]
    lightest = [max(MIN_DARK, value * STAYS_DARK) for value in began]
    for turn in range(SPREAD_ROUNDS):
        stop()
        if turn % 3 == 0:
            nearby = nearest(points, side, SPREAD_NEIGHBORS)
        moved = []
        for index, (x, y) in enumerate(points):
            push_x = push_y = 0.0
            own = wanted[index]
            for other in nearby[index]:
                ox, oy = points[other]
                dx, dy = x - ox, y - oy
                gap = math.sqrt(dx * dx + dy * dy)
                missing = own + wanted[other] - gap
                if missing > 0.0 and gap > 0.0:
                    share = SPREAD_PUSH * missing / gap
                    push_x += dx * share
                    push_y += dy * share
            longest = max(abs(push_x), abs(push_y))
            if longest > own:  # never past a neighbor
                push_x, push_y = push_x * own / longest, push_y * own / longest
            new_x, new_y = x + push_x, y + push_y
            inside = 0.0 <= new_x < side and 0.0 <= new_y < side
            moved.append((new_x, new_y) if inside and darkness(new_x, new_y) >= lightest[index] else (x, y))
        points = moved
    return points


def nearest(points: list, side: float, wanted: int) -> list:
    """For each point, the indices of its `wanted` closest points, closest first."""
    count = len(points)
    wanted = min(wanted, count - 1)
    cell = side / max(1, int(math.sqrt(count / 3)))
    cells: dict = {}
    for index, (x, y) in enumerate(points):
        cells.setdefault((int(x / cell), int(y / cell)), []).append(index)
    result = []
    for index, (x, y) in enumerate(points):
        cx, cy = int(x / cell), int(y / cell)
        ring = 1
        while True:
            found = sorted(
                ((points[j][0] - x) ** 2 + (points[j][1] - y) ** 2, j)
                for a in range(cx - ring, cx + ring + 1)
                for b in range(cy - ring, cy + ring + 1)
                for j in cells.get((a, b), ())
                if j != index
            )
            if ring * cell > side * 1.5 or (len(found) >= wanted and found[wanted - 1][0] <= (ring * cell) ** 2):
                result.append([j for _, j in found[:wanted]])
                break
            ring += 1
    return result


def _thin(points: list, distance: float) -> list:
    """Drops points closer than `distance` to one already kept."""
    limit = distance * distance
    cells: dict = {}
    kept = []
    for x, y in points:
        cx, cy = int(x / distance), int(y / distance)
        close = any(
            (qx - x) ** 2 + (qy - y) ** 2 < limit
            for i in range(cx - 1, cx + 2)
            for j in range(cy - 1, cy + 2)
            for qx, qy in cells.get((i, j), ())
        )
        if not close:
            cells.setdefault((cx, cy), []).append((x, y))
            kept.append((x, y))
    return kept


def place(dark: list, grid: int, side: float, spacing: float, stop: Stop = never) -> list:
    """Points in 0..side on both axes; `dark` holds grid x grid values 0..1, top row first."""
    points = _scatter(dark, grid, side, spacing, stop)
    if len(points) < 2:
        return points
    return _thin(_spread(points, dark, grid, side, spacing, stop), spacing * KEEP_FRACTION)
