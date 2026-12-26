"""Labels tell which object a line belongs to, and each kind of printer gets them in its own way."""
import json
import re
from pathlib import Path

import orca
import pytest

from core import pipeline
from test_beside_others import BASE, CENTER, FIGURE, PARAMS, TOP_LAYER, base, beside_a_taller_figure, job, layer_of, moves
from test_plugin import (  # noqa: F401  (clean and loaded are fixtures)
    BAMBU, SLICING, clean, loaded, model_object, plate_holds, save_job,
)
from test_sampler import art_blocks, extruded_points, plate_gcode

SIBLING_BASE = ("dot_art_base_0123abcd.stl", PARAMS.outline, (180.0, 180.0))
LABELS_OFF = {"gcode_label_objects": "0"}
_BAMBU_LABEL = re.compile(r"; (?:start|stop) printing object, unique label id|; model label id|M62[45]")
_NAME_COMMENT = re.compile(r"; (stop )?printing object (\S+) (id):(\d+) (copy) (\d+)")


def bambu(text):
    return text


def comments_only(text):
    """Any other printer, as OrcaSlicer's profiles ship."""
    return "\n".join(line for line in text.split("\n") if not _BAMBU_LABEL.match(line))


def _klipper_line(line):
    name = _NAME_COMMENT.match(line)
    if not name:
        return line
    return f"EXCLUDE_OBJECT_{'END' if name.group(1) else 'START'} NAME={'_'.join(name.groups()[1:])}"


def klipper_only(text):
    """Klipper with Exclude objects on and Label objects off."""
    return "\n".join(map(_klipper_line, comments_only(text).split("\n")))


def klipper_with_comments(text):
    lines = []
    for line in comments_only(text).split("\n"):
        lines += [line] if _klipper_line(line) == line else [line, _klipper_line(line)]
    return "\n".join(lines)


def without_names(text):
    """Label objects off on a Bambu printer: the numbers stay, the names go."""
    return "\n".join(line for line in text.split("\n") if not _NAME_COMMENT.match(line))


STYLES = [bambu, comments_only, klipper_only, klipper_with_comments]


@pytest.mark.parametrize("neighbor", ["figure.stl", SIBLING_BASE[0]])
@pytest.mark.parametrize("style", STYLES)
def test_a_taller_model_of_the_base_s_size_gets_no_line(style, neighbor):
    text = style(beside_a_taller_figure(figure=(neighbor, *SIBLING_BASE[1:])))
    outcome = pipeline.process(text, job(), {}.get)
    after = outcome.text.split("\n")
    ((start, end),) = art_blocks(after)
    assert layer_of(after, start) == TOP_LAYER
    assert all(abs(x - CENTER[0]) <= 30.01 and abs(y - CENTER[1]) <= 30.01 for x, y in extruded_points(after[start:end]))


@pytest.mark.parametrize("style", STYLES)
def test_every_copy_gets_the_line_whatever_the_labels(style):
    text = style(plate_gcode([base((60.0, 60.0)), base((180.0, 60.0))], layers=TOP_LAYER))
    assert len(art_blocks(pipeline.process(text, job(), {}.get).text.split("\n"))) == 2


@pytest.mark.parametrize("style", [klipper_only, klipper_with_comments])
def test_every_klipper_object_that_ends_was_started(style):
    after = pipeline.process(style(beside_a_taller_figure()), job(), {}.get).text.split("\n")
    open_object = None
    for line in after:
        if line.startswith("EXCLUDE_OBJECT_START"):
            assert open_object is None
            open_object = line.split("=")[1]
        elif line.startswith("EXCLUDE_OBJECT_END"):
            assert open_object == line.split("=")[1]
            open_object = None


def slice_nameless(loaded, tmp_path, text):  # noqa: F811
    target = tmp_path / "plate.gcode"
    target.write_bytes(text.encode())
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=LABELS_OFF.get)
    assert target.read_bytes() == text.encode()
    return result


@pytest.mark.parametrize("style", [without_names, lambda text: without_names(comments_only(text))])
def test_our_base_does_not_print_blank_with_the_labels_off(loaded, tmp_path, style):  # noqa: F811
    plate_holds(model_object("line_art_studio_base_0123abcd.stl"))
    result = slice_nameless(loaded, tmp_path, style(BAMBU.read_text(encoding="utf-8")))
    assert result.status == orca.PluginResult.FatalError and "Label objects" in result.message


@pytest.mark.parametrize("others", [["dot_art_base_0123abcd.stl"], ["cube.stl"], []])
def test_with_the_labels_off_no_other_print_gets_an_old_drawing(loaded, tmp_path, others):  # noqa: F811
    """The saved job fits this print's base to the millimeter; its size alone must not make it ours."""
    saved = save_job(loaded, {})
    Path(saved["stl"]).with_name("job.json").write_text(json.dumps(job()), encoding="utf-8")
    plate_holds(*map(model_object, others))
    text = without_names(plate_gcode([SIBLING_BASE], layers=TOP_LAYER))
    assert slice_nameless(loaded, tmp_path, text).status == orca.PluginResult.Success
