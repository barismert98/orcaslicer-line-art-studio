"""A project may hold several plates. Saving works on the one the user has open; the others keep their drawings."""
import types

import orca
import pytest
from orca import harness

from test_job_marks import drawing, flat_picture, last_saved
from test_plugin import (  # noqa: F401  (fixtures)
    BAMBU, SLICING, base_of, clean, config_for, gradient, job_file_of, loaded, model_object, page_call, params,
    plate_holds, use_config,
)

STEP = "slicing_pipeline_plugin"
FIRST, SECOND, THIRD, FOURTH = range(4)
BED = (0, 0, 256, 256)
STRIDE = 256 * 1.2  # OrcaSlicer leaves a fifth of a plate between two plates


def middle_of_plate(index, columns=2):
    """Plates fill a row from left to right; the next row lies in front of it, toward negative Y."""
    row, column = divmod(index, columns)
    return 128 + column * STRIDE, 128 - row * STRIDE


@pytest.fixture
def project(loaded, monkeypatch):  # noqa: F811
    config = {**config_for(BAMBU), STEP: ""}
    monkeypatch.setattr(orca.host, "preset",
                        types.SimpleNamespace(process=types.SimpleNamespace(update=config.__setitem__)), raising=False)
    harness.set_host(app_info=lambda: {"version": "2.5.3"})
    use_config(config)
    loaded.module.plate.add_to_plate = lambda path: True
    return config


def press_save(loaded, picture):  # noqa: F811
    page_call(loaded, {"cmd": "save", "params": params(), "image": picture})
    return last_saved()


@pytest.mark.parametrize("selected", [FIRST, SECOND])
def test_an_empty_plate_gets_a_base_of_its_own(loaded, project, selected):  # noqa: F811
    """The base on the other plate and its drawing stay as they are."""
    plate_holds()
    first = press_save(loaded, gradient())
    before = job_file_of(first).read_bytes()
    other = SECOND - selected
    plate_holds(model_object(base_of(first), at=middle_of_plate(other)), selected=selected)
    page_call(loaded, {"cmd": "state"})
    second = press_save(loaded, flat_picture())
    assert second["plate"] == "added" and base_of(second) != base_of(first)
    assert job_file_of(first).read_bytes() == before


def test_the_drawing_of_the_selected_plate_is_replaced(loaded, project):  # noqa: F811
    """With a base on each of two plates, the open one is meant. It used to be refused, since two bases were found."""
    plate_holds()
    first = press_save(loaded, gradient())
    plate_holds()
    second = press_save(loaded, gradient())
    plate_holds(model_object(base_of(first), at=middle_of_plate(FIRST)),
                model_object(base_of(second), at=middle_of_plate(SECOND)), selected=SECOND)
    page_call(loaded, {"cmd": "state"})
    assert press_save(loaded, flat_picture())["plate"] == "present"
    mark = base_of(second).rpartition("_")[2][:8]
    assert mark in project["print_plugin_config_overrides"]


def test_the_tab_tells_about_the_selected_plate(loaded, project):  # noqa: F811
    base = model_object("line_art_studio_base_0123abcd.stl", at=middle_of_plate(FIRST))
    cube = model_object("cube.stl", at=middle_of_plate(SECOND))
    plate_holds(base, cube, selected=FIRST)
    state = page_call(loaded, {"cmd": "state"})
    assert state["on_plate"] and not state["with_other_models"]
    plate_holds(base, cube, selected=SECOND)
    assert not page_call(loaded, {"cmd": "state"})["on_plate"]


@pytest.mark.parametrize("plate", [FIRST, SECOND, THIRD, FOURTH])
def test_a_place_belongs_to_one_plate_of_four(loaded, plate):  # noqa: F811
    is_on_plate = loaded.module.plates.is_on_plate
    found = [other for other in range(4) if is_on_plate(middle_of_plate(plate), BED, other, 4)]
    assert found == [plate]


def test_five_plates_fill_rows_of_three(loaded):  # noqa: F811
    is_on_plate = loaded.module.plates.is_on_plate
    assert is_on_plate(middle_of_plate(FOURTH, columns=3), BED, FOURTH, 5)
    assert not is_on_plate(middle_of_plate(FOURTH, columns=2), BED, FOURTH, 5)


OVERRIDES = "print_plugin_config_overrides"


def update_with_copies_at(loaded, project, *places):  # noqa: F811
    """Presses Update drawing on the first plate, with a copy of the base at each place; returns the last answer."""
    plate_holds()
    first = press_save(loaded, gradient())
    plate_holds(*(model_object(base_of(first), at=place) for place in places), selected=FIRST)
    page_call(loaded, {"cmd": "state"})
    before = project.get(OVERRIDES)
    press_save(loaded, flat_picture())
    return harness.posted[-1], project.get(OVERRIDES) != before


def test_a_copy_on_another_plate_does_not_get_the_new_drawing_unasked(loaded, project):  # noqa: F811
    """OrcaSlicer copies a base with its mark, and a project names one drawing for each mark."""
    answer, changed = update_with_copies_at(loaded, project, middle_of_plate(FIRST), middle_of_plate(SECOND))
    assert answer["type"] == "error" and "another plate" in answer["message"]
    assert not changed


def test_copies_on_one_plate_are_updated_together(loaded, project):  # noqa: F811
    x, y = middle_of_plate(FIRST)
    answer, changed = update_with_copies_at(loaded, project, (x - 40, y), (x + 40, y))
    assert answer["type"] == "saved" and answer["plate"] == "present"
    assert changed
