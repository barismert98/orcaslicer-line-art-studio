"""The two patterns beside TSP: frequency waves and the adaptive Hilbert curve."""
import math
from dataclasses import replace
from functools import lru_cache

import pytest

from core import art as A, canvas, hilbert, modes, pipeline, shapes, tour, waves
from core.image import GrayImage

MACHINE = A.Machine(max_volumetric=15.0, relative_e=True)
PATTERNS = ["waves", "hilbert"]
SIZE = 64


def gradient():
    """Dark on the left, light on the right."""
    return GrayImage(SIZE, SIZE, bytes(int(230 * x / (SIZE - 1)) for _ in range(SIZE) for x in range(SIZE)))


def two_tone():
    """Black on the left, white on the right."""
    return GrayImage(SIZE, SIZE, bytes(0 if x < SIZE // 2 else 255 for _ in range(SIZE) for x in range(SIZE)))


def params_for(mode, shape="square", width=70.0, height=70.0):
    return replace(A.Params(), mode=mode, shape=shape, width=width, height=height, auto_tone=False)


@lru_cache(maxsize=None)
def drawn(mode, shape="square"):
    return modes.generate(params_for(mode, shape), gradient(), MACHINE)


def ink(points, keep):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]) if keep((a[0] + b[0]) / 2))


def test_the_page_offers_three_styles():
    assert list(modes.GENERATORS) == ["tsp", "waves", "hilbert"]
    assert [choice["id"] for choice in modes.CHOICES] == list(modes.GENERATORS)
    assert set(A.MODES) == set(modes.GENERATORS)


@pytest.mark.parametrize("mode", PATTERNS)
def test_a_pattern_is_one_line_of_one_width(mode):
    line = drawn(mode)
    assert len(line.points) > 200 and len(line.widths) == len(line.points) - 1
    assert set(line.widths) == {params_for(mode).line_width}


@pytest.mark.parametrize("mode", PATTERNS)
def test_a_pattern_never_crosses_or_touches_itself(mode):
    points = drawn(mode).points
    assert not tour.crossings(points)
    assert not tour.crowded(points, params_for(mode).line_width)


@pytest.mark.parametrize("mode", PATTERNS)
@pytest.mark.parametrize("shape", ["square", "circle", "hexagon"])
def test_a_pattern_stays_inside_its_shape(mode, shape):
    params = params_for(mode, shape)
    planes = shapes.half_planes(params.outline)
    points = drawn(mode, shape).points
    assert not tour.crossings(points)
    for x, y in points:
        room = shapes.span(planes, y, params.inset - 1e-3)
        assert room is not None and room[0] <= x <= room[1]


@pytest.mark.parametrize("mode", PATTERNS)
def test_dark_parts_get_more_line(mode):
    points = modes.generate(params_for(mode), two_tone(), MACHINE).points
    assert ink(points, lambda x: x < 0) > 1.3 * ink(points, lambda x: x > 0)


def test_waves_quicken_where_the_picture_is_dark():
    points = drawn("waves").points
    turns = lambda keep: sum(1 for a, b, c in zip(points, points[1:], points[2:]) if keep(b[0]) and (b[1] - a[1]) * (c[1] - b[1]) < 0)
    assert turns(lambda x: x < -10) > 3 * turns(lambda x: x > 10)


def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def test_waves_on_a_white_picture_are_straight_rows():
    params = params_for("waves")
    white = GrayImage(SIZE, SIZE, bytes([255]) * SIZE * SIZE)
    rows = params.height / (waves.ROW_PITCH * canvas.closest(params))
    # the rows themselves, and one step up between each two of them
    assert length(modes.generate(params, white, MACHINE).points) <= (rows + 1) * params.width + params.height


def test_hilbert_cells_are_smaller_where_the_picture_is_dark():
    points = modes.generate(params_for("hilbert"), two_tone(), MACHINE).points
    assert sum(1 for x, _ in points if x < 0) > 4 * sum(1 for x, _ in points if x > 0)


def test_hilbert_never_goes_finer_than_the_detail_spacing():
    params = params_for("hilbert")
    black = GrayImage(SIZE, SIZE, bytes(SIZE * SIZE))
    # cells no smaller than the closest spacing leave at most this much line on the area
    assert length(modes.generate(params, black, MACHINE).points) <= params.width * params.height / canvas.closest(params)


@pytest.mark.parametrize("width, height", [(60, 60), (80, 80), (100, 100), (150, 100), (60, 140)])
def test_hilbert_goes_from_neighbor_to_neighbor_at_every_size(width, height):
    params = params_for("hilbert", width=float(width), height=float(height))
    points = modes.generate(params, two_tone(), MACHINE).points
    reach = 2 * hilbert.LARGEST_CELL * canvas.closest(params)
    assert max(math.dist(a, b) for a, b in zip(points, points[1:])) <= reach


@pytest.mark.parametrize("width, height", [(60, 60), (77, 77), (100, 100), (150, 90), (61, 200)])
def test_the_smallest_hilbert_cells_end_near_the_closest_spacing(width, height):
    across, up = hilbert._tiling(width, height, 0.55)
    for side, count in ((width, across), (height, up)):
        cell = side / count
        while cell / 2 >= 0.55 * (1 - 1e-6):
            cell /= 2
        assert cell <= 0.55 * 1.15


@pytest.mark.parametrize("mode", PATTERNS)
def test_a_pattern_is_the_same_each_time(mode):
    assert modes.generate(params_for(mode), gradient(), MACHINE).points == drawn(mode).points


@pytest.mark.parametrize("mode", PATTERNS)
def test_a_saved_pattern_job_slices(mode):
    from pathlib import Path

    text = (Path(__file__).resolve().parent / "fixtures" / "bambu_x1c_relative.gcode").read_text(encoding="utf-8")
    params = params_for(mode, width=60.0, height=60.0)  # the size of the sliced fixture
    job = pipeline.job_to_dict(params, modes.generate(params, gradient(), MACHINE))
    assert job["mode"] == mode and pipeline.process(text, job, {}.get).changed


def test_the_style_is_part_of_the_route_key():
    image = gradient()
    assert len({A.route_key(params_for(mode), image) for mode in ["tsp", *PATTERNS]}) == 3
