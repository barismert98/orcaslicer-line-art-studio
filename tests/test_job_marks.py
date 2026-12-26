"""A project file does not hold the drawing, so its base has to find its own one among the saved jobs."""
import re
import base64
import json
import os
from pathlib import Path

import orca
import pytest
from orca import harness

from test_plugin import (  # noqa: F401  (clean and loaded are fixtures)
    BAMBU, SLICING, base_of, clean, config_for, gradient, job_file_of, loaded, model_object, page_call, params, plate_holds,
    save_sampler, two_filament_config, use_config,
)

UNMARKED_BASE = "line_art_studio_base.stl"
STRANGER = "line_art_studio_base_0123abcd.stl"  # a base whose drawing was never saved here
MANY_DRAWINGS = 60


def flat_picture(gray=90, size=32):
    return {"width": size, "height": size, "data": base64.b64encode(bytes([gray] * size * size)).decode()}


def add_base(loaded, picture):  # noqa: F811
    """What Add to plate answers after it put a new base on an empty plate."""
    use_config(config_for(BAMBU))
    plate_holds()
    loaded.module.plate.add_to_plate = lambda path: True
    page_call(loaded, {"cmd": "save", "params": params(), "image": picture})
    return last_saved()


def last_saved():
    return next(m for m in reversed(harness.posted) if m["type"] == "saved")


def update_base(loaded, picture, name):  # noqa: F811
    use_config(config_for(BAMBU))
    plate_holds(model_object(name))
    page_call(loaded, {"cmd": "save", "params": params(), "image": picture})
    return last_saved()["plate"]


def slice_bases(loaded, tmp_path, *names):  # noqa: F811
    """The step's result and the printed text for a plate that holds these bases, the first one in the fixture's place."""
    text = BAMBU.read_text(encoding="utf-8").replace(UNMARKED_BASE, names[0])
    text += "".join(f"; printing object {name} id:9 copy 0\n; stop printing object {name} id:9 copy 0\n" for name in names[1:])
    target = tmp_path / "plate.gcode"
    target.write_text(text, encoding="utf-8", newline="")
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=config_for(BAMBU).get)
    return result, target.read_text(encoding="utf-8")


def drawing(text):
    return re.sub(r"line_art_studio_base\w*", "", text[text.index("; LINE_ART_STUDIO_START"):text.index("; EXECUTABLE_BLOCK_END")])


def test_a_reopened_project_prints_its_own_drawing_after_a_newer_job_of_the_same_size(loaded, tmp_path):  # noqa: F811
    first = base_of(add_base(loaded, gradient()))
    own = drawing(slice_bases(loaded, tmp_path, first)[1])
    second = base_of(add_base(loaded, flat_picture()))
    assert drawing(slice_bases(loaded, tmp_path, second)[1]) != own
    assert drawing(slice_bases(loaded, tmp_path, first)[1]) == own


@pytest.mark.parametrize("stranger", ["line_art_studio_base_0123abcd.stl", UNMARKED_BASE])
def test_a_base_whose_drawing_is_not_saved_here_stops_the_slice(loaded, tmp_path, stranger):  # noqa: F811
    add_base(loaded, gradient())
    result, text = slice_bases(loaded, tmp_path, stranger)
    assert result.status == orca.PluginResult.FatalError and "LINE_ART_STUDIO_START" not in text
    assert loaded.module.DRAWING_GONE in result.message


def test_the_slice_also_stops_where_the_slicer_names_objects_by_exclude_object_alone(loaded, tmp_path):  # noqa: F811
    """Klipper prints can carry no "printing object" comment."""
    lines = BAMBU.read_text(encoding="utf-8").splitlines()
    unnamed = [line for line in lines if "printing object" not in line]
    named = f"EXCLUDE_OBJECT_START NAME={STRANGER}_id_0_copy_0\n" + "\n".join(unnamed) + "\n"
    target = tmp_path / "plate.gcode"
    target.write_text(named, encoding="utf-8", newline="")
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=config_for(BAMBU).get)
    assert result.status == orca.PluginResult.FatalError and loaded.module.DRAWING_GONE in result.message


def test_a_base_whose_drawing_is_not_saved_here_cannot_be_updated(loaded):  # noqa: F811
    add_base(loaded, gradient())
    assert update_base(loaded, gradient(), "line_art_studio_base_0123abcd.stl") == "stale"


def test_a_base_without_a_mark_still_prints_the_one_job_saved_for_it(loaded, tmp_path):  # noqa: F811
    saved = add_base(loaded, gradient())
    own = drawing(slice_bases(loaded, tmp_path, base_of(saved))[1])
    job_file_of(saved).rename(Path(saved["stl"]).with_name("job.json"))
    assert drawing(slice_bases(loaded, tmp_path, UNMARKED_BASE)[1]) == own


def test_two_drawings_on_one_plate_stop_the_slice(loaded, tmp_path):  # noqa: F811
    first, second = (base_of(add_base(loaded, gradient())) for _base in range(2))
    result, _text = slice_bases(loaded, tmp_path, first, second)
    assert result.status == orca.PluginResult.FatalError and loaded.module.TWO_DRAWINGS in result.message


def test_the_sampler_keeps_its_drawings_apart_from_the_next_sampler(loaded):  # noqa: F811
    jobs = []
    for _press in range(2):
        harness.posted.clear()
        saved = job_file_of(save_sampler(loaded, two_filament_config(), layer_height=0.2))
        jobs.append({draft["name"] for draft in json.loads(saved.read_text(encoding="utf-8"))["drafts"]})
    assert not jobs[0] & jobs[1]


def test_a_project_keeps_its_drawing_however_many_follow(loaded):  # noqa: F811
    saved = add_base(loaded, gradient())
    os.utime(job_file_of(saved), (1, 1))
    for number in range(MANY_DRAWINGS):
        (job_file_of(saved).parent / f"job_{number:08x}.json").write_text("{}", encoding="utf-8")
    add_base(loaded, gradient())
    assert job_file_of(saved).exists() and Path(saved["stl"]).exists()


@pytest.mark.parametrize("line, marks", [
    ("; printing object line_art_studio_base_0123abcd.stl id:0 copy 0", {"0123abcd"}),
    ("EXCLUDE_OBJECT_START NAME=line_art_studio_base_0123abcd.stl_id_0_copy_0", {"0123abcd"}),
    ("; printing object line_art_studio_base.stl id:0 copy 0", {""}),
    ("; printing object line_art_studio_base_2.stl id:0 copy 0", {""}),
    ("; printing object somebody_elses_part_0123abcd.stl id:0 copy 0", set()),
])
def test_the_mark_is_read_from_every_way_the_slicer_names_an_object(loaded, line, marks):  # noqa: F811
    assert loaded.module.job_marks.marks_in([line], loaded.module.PLATE_NAMES) == marks
