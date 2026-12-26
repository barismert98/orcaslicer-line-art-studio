"""A saved project prints the drawing it was saved with, whatever happens in other projects afterwards."""
import json
import re
import types
import zipfile
from pathlib import Path

import orca
import pytest
from orca import harness

from test_job_marks import drawing, flat_picture, last_saved
from test_plugin import (  # noqa: F401  (fixtures)
    BAMBU, SLICING, base_of, clean, config_for, gradient, job_file_of, loaded, model_object, page_call, params,
    plate_holds, use_config,
)

STEP = "slicing_pipeline_plugin"
OTHER_STEP = "Dot Art G-code"
OVERRIDES = "print_plugin_config_overrides"


def stored(text):
    """A one-text setting the way OrcaSlicer hands it out: with a backslash before each quote and backslash."""
    return re.sub(r'(["\\])', r"\\\1", text)


def plain(text):
    """What OrcaSlicer keeps of a text a plugin writes: each backslash stands for the character after it."""
    return re.sub(r"\\(.)", r"\1", text)


@pytest.fixture
def project(loaded, monkeypatch):  # noqa: F811
    """The open project's process settings; OrcaSlicer saves them in the project file, so a copy is a saved project."""
    config = {**config_for(BAMBU), STEP: ""}

    def update(setting, text):
        config[setting] = stored(plain(text)) if setting == OVERRIDES else text

    editor = types.SimpleNamespace(update=update)
    monkeypatch.setattr(orca.host, "preset", types.SimpleNamespace(process=editor), raising=False)
    harness.set_host(app_info=lambda: {"version": "2.5.3"})
    use_config(config)
    loaded.module.plate.add_to_plate = lambda path: True
    return config


def press_save(loaded, picture):  # noqa: F811
    page_call(loaded, {"cmd": "save", "params": params(), "image": picture})
    return last_saved()


def add_base(loaded, picture):  # noqa: F811
    """Adds a base to an empty plate and lets it arrive, which is when the tab changes the process settings."""
    plate_holds()
    name = base_of(press_save(loaded, picture))
    plate_holds(model_object(name))
    page_call(loaded, {"cmd": "state"})
    return name


def add_a_base_beside(loaded, first):  # noqa: F811
    """A second base in the same project, for example on another plate."""
    plate_holds()
    second = base_of(press_save(loaded, gradient()))
    plate_holds(*(model_object(name) for name in (first, second)))
    page_call(loaded, {"cmd": "state"})
    return second


def refuse(_setting, _text):
    raise RuntimeError("the preset takes no changes now")


def slice_project(loaded, tmp_path, saved_settings, name):  # noqa: F811
    result = slice_result(loaded, tmp_path, saved_settings, name)
    assert result.status == orca.PluginResult.Success, result.message
    return drawing((tmp_path / "plate.gcode").read_text(encoding="utf-8"))


def slice_result(loaded, tmp_path, saved_settings, name):  # noqa: F811
    path = tmp_path / "plate.gcode"
    path.write_text(BAMBU.read_text(encoding="utf-8").replace("line_art_studio_base.stl", name), encoding="utf-8")
    return loaded.run_slicing(SLICING, gcode_path=str(path), config_value=saved_settings.get)


def test_updating_a_copy_leaves_the_first_projects_drawing_alone(loaded, project, tmp_path):  # noqa: F811
    name = add_base(loaded, gradient())
    first_project = dict(project)
    before = slice_project(loaded, tmp_path, first_project, name)
    assert press_save(loaded, flat_picture())["plate"] == "present"  # Save As, then Update drawing in the copy
    assert slice_project(loaded, tmp_path, project, name) != before
    assert slice_project(loaded, tmp_path, first_project, name) == before


def test_updating_one_base_leaves_the_other_ones_drawing_alone(loaded, project, tmp_path):  # noqa: F811
    first, second = add_base(loaded, gradient()), add_base(loaded, gradient(16))
    before = slice_project(loaded, tmp_path, project, second)
    plate_holds(model_object(first))
    assert press_save(loaded, flat_picture())["plate"] == "present"
    assert slice_project(loaded, tmp_path, project, second) == before
    assert slice_project(loaded, tmp_path, project, first) != before


def test_every_update_is_a_drawing_of_its_own(loaded, project, tmp_path):  # noqa: F811
    name = add_base(loaded, gradient())
    copies, printed = [dict(project)], []
    for gray in (90, 40):
        press_save(loaded, flat_picture(gray))
        copies.append(dict(project))
    for copy in copies + copies:
        printed.append(slice_project(loaded, tmp_path, copy, name))
    assert printed[:3] == printed[3:] and len(set(printed)) == 3


def test_a_project_that_names_no_drawing_is_not_guessed_at(loaded, project, tmp_path):  # noqa: F811
    """Saved before its base got a second drawing, by a process preset that has lost our entry."""
    name = add_base(loaded, gradient())
    forgetful = {**project, OVERRIDES: ""}
    only_one = slice_project(loaded, tmp_path, forgetful, name)
    assert only_one == slice_project(loaded, tmp_path, project, name)
    press_save(loaded, flat_picture())
    result = slice_result(loaded, tmp_path, forgetful, name)
    assert result.status == orca.PluginResult.FatalError and "Update drawing" in result.message


def test_a_missing_drawing_stops_the_slice_instead_of_printing_an_older_one(loaded, project, tmp_path):  # noqa: F811
    name = add_base(loaded, gradient())
    storage = Path(harness.storage_dir)
    first = set(storage.glob("job_*.json"))
    press_save(loaded, flat_picture())
    for path in set(storage.glob("job_*.json")) - first:
        path.unlink()
    assert slice_result(loaded, tmp_path, project, name).status == orca.PluginResult.FatalError


def test_the_settings_of_other_plugins_stay_as_they_are(loaded, project):  # noqa: F811
    other = {"plugin_key": "Dot_Art", "capability": OTHER_STEP, "capability_type": "slicing-pipeline",
             "plugin_version": "2.0.0", "cap_config": {"note": '3" dots \\ ö'}}
    project[OVERRIDES] = stored(json.dumps([other]))
    add_base(loaded, gradient())
    press_save(loaded, flat_picture())
    entries = json.loads(plain(project[OVERRIDES]))
    assert other in entries and len(entries) == 2


@pytest.mark.parametrize("trouble", ["no editor", "write refused", "unreadable settings"])
def test_an_update_that_cannot_be_noted_keeps_the_drawing(loaded, project, monkeypatch, tmp_path, trouble):  # noqa: F811
    name = add_base(loaded, gradient())
    before = slice_project(loaded, tmp_path, project, name)
    files = sorted(Path(harness.storage_dir).iterdir())
    if trouble == "no editor":
        monkeypatch.delattr(orca.host, "preset")
    elif trouble == "write refused":
        monkeypatch.setattr(orca.host.preset.process, "update", refuse)
    else:
        project[OVERRIDES] = "{broken"
    page_call(loaded, {"cmd": "save", "params": params(), "image": flat_picture()})
    assert [m for m in harness.posted if m["type"] == "error" and "kept" in m["message"]]
    assert sorted(Path(harness.storage_dir).glob("job_*")) == [path for path in files if path.name.startswith("job_")]
    assert slice_project(loaded, tmp_path, project, name) == before


def test_a_1x_project_prints_its_drawing_after_an_update_in_a_copy(loaded, project, tmp_path):  # noqa: F811
    name = add_base(loaded, gradient())
    storage, old_name = Path(harness.storage_dir), "line_art_studio_base.stl"
    next(storage.glob("job_*.json")).rename(storage / "job.json")
    first_project = {**project, OVERRIDES: ""}
    project[OVERRIDES] = ""
    before = slice_project(loaded, tmp_path, first_project, old_name)
    plate_holds(model_object(old_name))
    assert name != old_name and press_save(loaded, flat_picture())["plate"] == "present"
    assert slice_project(loaded, tmp_path, project, old_name) != before
    assert slice_project(loaded, tmp_path, first_project, old_name) == before


def test_the_next_base_does_not_make_the_ones_there_forget_their_drawing(loaded, project, tmp_path):  # noqa: F811
    """Our changes to the settings are taken back while a base is added, or OrcaSlicer asks about unsaved changes."""
    first = add_base(loaded, gradient())
    press_save(loaded, flat_picture())
    before = slice_project(loaded, tmp_path, project, first)
    second = add_a_base_beside(loaded, first)
    assert project[OVERRIDES] and slice_project(loaded, tmp_path, project, first) == before
    assert slice_project(loaded, tmp_path, project, second) != before


def test_the_notes_wait_for_the_new_base_not_for_one_already_there(loaded, project):  # noqa: F811
    first = add_base(loaded, gradient())
    press_save(loaded, flat_picture())
    plate_holds()
    second = base_of(press_save(loaded, gradient()))
    plate_holds(model_object(first))
    page_call(loaded, {"cmd": "state"})
    assert SLICING not in project[STEP]
    plate_holds(*(model_object(name) for name in (first, second)))
    page_call(loaded, {"cmd": "state"})
    assert SLICING in project[STEP] and len(json.loads(plain(project[OVERRIDES]))[0]["cap_config"]["drawings"]) == 2


def test_another_project_opened_meanwhile_keeps_the_drawing_it_names(loaded, project):  # noqa: F811
    first = add_base(loaded, gradient())
    copy = project[OVERRIDES]
    press_save(loaded, flat_picture())
    plate_holds()
    second = base_of(press_save(loaded, gradient()))
    project[OVERRIDES] = copy  # the other project names the first drawing
    plate_holds(*(model_object(name) for name in (first, second)))
    page_call(loaded, {"cmd": "state"})
    named = json.loads(plain(project[OVERRIDES]))[0]["cap_config"]["drawings"]
    assert named[loaded.module.job_marks.marks_in([first], ("line_art_studio_base",)).pop()] == ""


def test_an_update_leaves_a_project_saved_over_its_base_file(loaded, project):  # noqa: F811
    """OrcaSlicer's Save writes over the file the open project came from, which is the base file, without asking."""
    plate_holds()
    saved = press_save(loaded, gradient())
    with zipfile.ZipFile(saved["stl"], "w") as archive:
        archive.writestr("3D/3dmodel.model", "the user's work")
    work = Path(saved["stl"]).read_bytes()
    plate_holds(model_object(base_of(saved)))
    assert press_save(loaded, flat_picture())["plate"] == "present"
    assert Path(saved["stl"]).read_bytes() == work and job_file_of(saved).exists()
