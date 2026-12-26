"""The base prints beside other models, or in copies: only its own layers get the line."""
import re
from dataclasses import replace

import pytest

from core import art as A, pipeline, placeholder, shapes, splice
from test_sampler import LABEL_BASE, RETRACT, art_blocks, debt_at, extruded_points, plate_gcode, square_line

BASE = placeholder.BASE_NAME + ".stl"
PARAMS = A.Params(shape="square", width=80, height=80, base_layers=4, art_layers=1, base_filament=1, art_filament=2)
CENTER = (80.0, 80.0)
FIGURE = ("figure.stl", shapes.outline("square", 30.0, 30.0), (180.0, 180.0))
TOP_LAYER = 5


def base(center=CENTER):
    return (BASE, PARAMS.outline, center)


def job(params=PARAMS):
    return pipeline.job_to_dict(params, square_line(30.0))


def beside_a_taller_figure(extra_layers=6, objects=None, figure=FIGURE):
    """The base ends after layer 5; the figure goes on."""
    text = plate_gcode(objects or [base(), figure], layers=TOP_LAYER)
    taller = plate_gcode([figure], layers=TOP_LAYER + extra_layers).split("; CHANGE_LAYER")[TOP_LAYER + 1 :]
    # The figure keeps its own number when it stands behind the base on the plate.
    taller = [part.replace(f"label id: {LABEL_BASE}", f"label id: {LABEL_BASE + 1}") for part in taller]
    taller = [part.replace("id:0 copy", "id:1 copy") for part in taller]
    body = text.split("; filament end gcode")[0]
    return body + "".join("; CHANGE_LAYER" + part for part in taller)


def layer_of(lines, index):
    return sum(line == "; CHANGE_LAYER" for line in lines[:index])


def moves(lines):
    return [line for line in lines if line and not line.startswith(";")]


def test_the_line_lands_on_the_base_s_own_top_layer_under_a_taller_model():
    text = beside_a_taller_figure()
    outcome = pipeline.process(text, job(), {}.get)
    assert outcome.changed
    after = outcome.text.split("\n")
    ((start, end),) = art_blocks(after)
    assert layer_of(after, start) == TOP_LAYER
    points = extruded_points(after[start:end])
    assert all(abs(x - CENTER[0]) <= 30.01 and abs(y - CENTER[1]) <= 30.01 for x, y in points)


def test_the_other_model_keeps_every_move():
    text = beside_a_taller_figure()
    before, after = text.split("\n"), pipeline.process(text, job(), {}.get).text.split("\n")
    ((start, end),) = art_blocks(after)
    kept = after[:start] + after[end + 1 :]
    label = f"; start printing object, unique label id: {LABEL_BASE}"
    first = [i for i, line in enumerate(before) if line == label][TOP_LAYER - 1] + 2
    last = next(i for i in range(first, len(before)) if before[i].startswith("; stop printing object"))
    assert moves(kept) == moves(before[:first] + before[last:])
    assert debt_at(after)[end + 1] == pytest.approx(debt_at(before)[last], abs=1e-6)


def test_two_art_layers_retrace_each_other():
    layer = "; Z_HEIGHT: 0.8\n; LAYER_HEIGHT: 0.2\n"
    text = beside_a_taller_figure().replace(layer, layer + "T1\n")  # the line's filament starts a layer earlier
    after = pipeline.process(text, job(replace(PARAMS, art_layers=2, base_layers=3)), {}.get).text.split("\n")
    lower, upper = art_blocks(after)
    assert [layer_of(after, lower[0]), layer_of(after, upper[0])] == [TOP_LAYER - 1, TOP_LAYER]
    assert extruded_points(after[upper[0] : upper[1]])[0] != extruded_points(after[lower[0] : lower[1]])[0]


def test_every_copy_of_the_base_gets_the_line():
    text = plate_gcode([base((60.0, 60.0)), base((180.0, 60.0))], layers=TOP_LAYER)
    outcome = pipeline.process(text, job(), {}.get)
    assert len(art_blocks(outcome.text.split("\n"))) == 2 and "2 copies" in outcome.message


def test_a_pause_would_stop_the_other_model_too_so_it_is_refused():
    one_filament = replace(PARAMS, art_filament=1, color_change="pause")
    with pytest.raises(A.ArtError, match="its own filament"):
        pipeline.process(beside_a_taller_figure(), job(one_filament), {}.get)


def test_a_base_of_another_size_is_left_alone():
    outcome = pipeline.process(beside_a_taller_figure(), job(replace(PARAMS, width=100, height=100)), {}.get)
    assert not outcome.changed and "expected 100.0 x 100.0" in outcome.message


def without_lift(text):
    """The same print from a preset without a z-hop: only a new layer sets the nozzle's height."""
    lines = []
    for line in text.split("\n"):
        if re.fullmatch(r"G1 Z[\d.]+", line):
            continue
        line = re.sub(r" Z[\d.]+ F30000", " F30000", line)
        lines.append(line)
        if line.startswith("; Z_HEIGHT: "):
            height = line.split(": ")[1]
        if line.startswith("; layer num"):
            lines.append(f"G1 Z{height} F1200")
    return "\n".join(lines)


def test_the_nozzle_is_lowered_for_the_next_model_when_the_preset_never_lifts():
    after = pipeline.process(without_lift(beside_a_taller_figure()), job(), {}.get).text.split("\n")
    ((_start, end),) = art_blocks(after)
    next_push = next(i for i in range(end, len(after)) if after[i].startswith(f"G1 E{RETRACT}"))
    assert after[next_push - 1] == "G1 Z1 F1200"
    assert after[next_push - 2].startswith("G1 X")  # lowered over the other model, not over the picture


def test_a_preset_with_a_lift_gets_no_extra_height_move():
    after = pipeline.process(beside_a_taller_figure(), job(), {}.get).text.split("\n")
    ((_start, end),) = art_blocks(after)
    next_push = next(i for i in range(end, len(after)) if after[i].startswith(f"G1 E{RETRACT}"))
    assert not after[next_push - 1].endswith("F1200")


def test_the_preview_reads_the_line_s_width_and_then_the_slicer_s_own():
    text = beside_a_taller_figure().replace("; FEATURE: Outer wall", "; FEATURE: Top surface\n; LINE_WIDTH: 0.45")
    after = pipeline.process(text, job(), {}.get).text.split("\n")
    ((start, end),) = art_blocks(after)
    assert "; FEATURE: Outer wall" in after[start:end] and "; LINE_WIDTH: 0.42" in after[start:end]
    assert after[end + 1 : end + 3] == ["; FEATURE: Top surface", "; LINE_WIDTH: 0.45"]


def test_a_base_alone_is_not_called_shared():
    lines = plate_gcode([base()], layers=TOP_LAYER).split("\n")
    assert not splice.shares_the_plate(lines, placeholder.BASE_NAME)
