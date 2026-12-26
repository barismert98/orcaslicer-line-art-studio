"""Adaptive Hilbert curve: cells split deeper where the picture is dark, and one line visits each cell once."""
from __future__ import annotations

import math

from . import canvas, stipple, tour
from .art import ArtError, Line, Machine, Params
from .image import GrayImage

LARGEST_CELL = 8.0  # in closest spacings, so white parts still carry a sparse line
SPLIT_AT = 1.5  # a cell splits when it wants this many times the line it would get; between one and two
INK_GAIN = 1.4  # rounding the corners and keeping strands apart both cost darkness; this gives it back
CORNER_SHARE = 0.22  # of a cell; a rounder corner would take the darkness out of the smallest cells
CARRY_LIMIT = 0.5  # most line owed to the next cell, in cells' worth, so an edge does not smear
LOOSEST_FIT = 1.08  # how much wider than the closest spacing the smallest cells may end
STOP_EVERY = 4096  # cells between checks for a newer request
MAX_POINTS = 120000  # cells are cheap to visit; this only bounds the G-code and the saved job


def _summed(dark: list, grid: int) -> list:
    """Summed-area table of darkness, outside the shape counting as none."""
    width = grid + 1
    table = [0.0] * (width * width)
    for row in range(grid):
        running = 0.0
        for column in range(grid):
            value = dark[row * grid + column]
            running += 0.0 if value == stipple.OUTSIDE else value
            table[(row + 1) * width + column + 1] = table[row * width + column + 1] + running
    return table


def _mean(table: list, grid: int, side: float, box: tuple) -> float:
    x0, y0, x1, y1 = (min(grid, max(0, round(value / side * grid))) for value in box)
    # A cell thinner than a pixel at the far edge rounds to the edge itself; read the last pixel instead.
    x0, y0 = min(x0, grid - 1), min(y0, grid - 1)
    x1, y1 = max(x1, x0 + 1), max(y1, y0 + 1)
    width = grid + 1
    total = table[y1 * width + x1] - table[y0 * width + x1] - table[y1 * width + x0] + table[y0 * width + x0]
    return total / ((x1 - x0) * (y1 - y0))


def _tiling(width: float, height: float, closest: float) -> tuple:
    """How many square-ish tiles, across and up, so that halving them ends right at the closest spacing.

    One tile halved down can end almost twice as wide as the closest spacing, which costs half the
    darkness. The largest tiles that end close enough are used.
    """
    for halvings in range(int(math.log2(max(1.0, min(width, height) / closest))), 0, -1):
        tile = closest * 2**halvings * (1 - 1e-9)
        across, up = int(width / tile), int(height / tile)
        if across and up and max(width / across, height / up) <= LOOSEST_FIT * tile:
            return across, up
    return max(1, int(width / (2 * closest))), max(1, int(height / (2 * closest)))


def _tiles(left: float, low: float, width: float, height: float, closest: float) -> list:
    """The tiles as a corner and two edge vectors, in rows walked back and forth.

    A Hilbert curve enters at the corner and leaves at the end of its second edge, so each tile is
    turned to leave where the next one starts.
    """
    across, up = _tiling(width, height, closest)
    wide, high = width / across, height / up
    tiles = []
    for row in range(up):
        y = low + row * high
        for step in range(across):
            if row % 2 == 0:
                x = left + step * wide
                turns_up = step == across - 1
                tiles.append((x, y, wide, 0.0, 0.0, high) if turns_up else (x, y, 0.0, high, wide, 0.0))
            else:
                x = left + (across - 1 - step) * wide
                comes_up = step == 0
                tiles.append((x, y, wide, 0.0, 0.0, high) if comes_up
                             else (x + wide, y + high, 0.0, -high, -wide, 0.0))
    return tiles


def _centers(table: list, grid: int, side: float, tiles: list, closest: float, stop: stipple.Stop) -> list:
    """Cell centers in Hilbert order. A cell is a corner and two edge vectors, so each split keeps the order.

    Consecutive cells always share part of an edge, whatever their depths, so the line between their
    centers stays inside the two cells and never meets another part of the curve. A cell can only be
    whole or split, so the line it gets too much or too little of is carried to the next cell.
    """
    centers = []
    carried = 0.0

    def visit(x0, y0, xi, xj, yi, yj):
        nonlocal carried
        x1, y1 = x0 + xi + yi, y0 + xj + yj
        low_x, high_x, low_y, high_y = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        width, height = high_x - low_x, high_y - low_y
        cell = math.sqrt(width * height)
        wanted = _mean(table, grid, side, (low_x, low_y, high_x, high_y)) * INK_GAIN * cell * cell / closest
        can_split = min(width, height) / 2 >= closest * (1 - 1e-6)
        if can_split and (max(width, height) > LARGEST_CELL * closest or wanted + carried > SPLIT_AT * cell):
            visit(x0, y0, yi / 2, yj / 2, xi / 2, xj / 2)
            visit(x0 + xi / 2, y0 + xj / 2, xi / 2, xj / 2, yi / 2, yj / 2)
            visit(x0 + xi / 2 + yi / 2, y0 + xj / 2 + yj / 2, xi / 2, xj / 2, yi / 2, yj / 2)
            visit(x0 + xi / 2 + yi, y0 + xj / 2 + yj, -yi / 2, -yj / 2, -xi / 2, -xj / 2)
            return
        limit = CARRY_LIMIT * cell
        carried = max(-limit, min(limit, carried + wanted - cell))
        centers.append((x0 + (xi + yi) / 2, y0 + (xj + yj) / 2))
        if len(centers) % STOP_EVERY == 0:
            stop()
        if len(centers) > MAX_POINTS:
            raise ArtError(f"This picture needs more than {MAX_POINTS} cells. Use a smaller size or a larger detail spacing.")

    for tile in tiles:
        visit(*tile)
    return centers


def generate(params: Params, image: GrayImage | None, _machine: Machine, stop: stipple.Stop = stipple.never) -> Line:
    if image is None:
        raise ArtError("Pick an image first.")
    dark, grid = canvas.darkness_grid(image, params)
    half = canvas.half_side(params)
    reach_x, reach_y = canvas.reach(params)
    closest = canvas.closest(params)
    tiles = _tiles(half - reach_x, half - reach_y, 2 * reach_x, 2 * reach_y, closest)
    centers = _centers(_summed(dark, grid), grid, 2 * half, tiles, closest, stop)
    points = tour.clean(canvas.keep_inside(centers, half, params), params.line_width, stop)
    points = tour.soften(points, params.line_width, stop, CORNER_SHARE)
    if len(points) < 2:
        raise ArtError("The shape is too small for the curve at this detail spacing.")
    return canvas.to_line(points, half, params)
