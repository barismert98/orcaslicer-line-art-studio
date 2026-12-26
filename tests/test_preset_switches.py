"""The tab changes the open process preset so that nobody has to find a setting; these follow every such write."""
import types
from pathlib import Path

import pytest
from orca import harness
import orca

from test_plugin import SLICING, base_of, clean, gradient, loaded, model_object, page_call, plate_holds, save_job, two_filament_config, use_config  # noqa: F401

STEP = "slicing_pipeline_plugin"
TOWER = "enable_prime_tower"
BASE = "line_art_studio_base.3mf"
TWO_FILAMENTS = {"color_change": "none", "base_filament": 1, "art_filament": 2}


@pytest.fixture
def preset(loaded, monkeypatch):
    """A process preset that takes writes, with the step off and the tower off."""
    config = {**two_filament_config(), STEP: "", TOWER: "0"}
    editor = types.SimpleNamespace(update=config.__setitem__)
    monkeypatch.setattr(orca.host, "preset", types.SimpleNamespace(process=editor), raising=False)
    harness.set_host(app_info=lambda: {"version": "2.5.3"})
    return config


def base_arrives():
    """The base sent last is on the plate; one of an earlier project when none was sent."""
    sent = [base_of(message) for message in harness.posted if message["type"] == "saved"]
    name = sent[-1] if sent else BASE
    plate_holds(model_object(name))


def test_the_step_and_the_tower_go_on_once_the_base_is_there(loaded, preset):
    save_job(loaded, preset, **TWO_FILAMENTS)
    assert preset[STEP] == "" and preset[TOWER] == "0"  # earlier, OrcaSlicer would ask about unsaved changes
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert SLICING in preset[STEP] and preset[TOWER] == "1"


def test_a_pause_print_leaves_the_tower_as_it_is(loaded, preset):
    save_job(loaded, preset)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert SLICING in preset[STEP] and preset[TOWER] == "0"


def test_the_next_base_meets_the_preset_as_the_user_had_it(loaded, preset):
    preset[STEP] = '"Another step"'
    save_job(loaded, preset, **TWO_FILAMENTS)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    seen = []
    plate_holds()
    loaded.module.plate.add_to_plate = lambda path: seen.append((preset[STEP], preset[TOWER])) or True
    page_call(loaded, {"cmd": "save", "params": {"size": 60.0, "line_width": 0.42, **TWO_FILAMENTS}, "image": gradient()})
    assert seen == [('"Another step"', "0")]
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert SLICING in preset[STEP] and preset[TOWER] == "1"


def test_a_step_another_plugin_switched_on_after_ours_survives_the_next_base(loaded, preset):
    save_job(loaded, preset, **TWO_FILAMENTS)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    preset[STEP] += ';"Flow Line Art G-code"'
    loaded.module.plate.add_to_plate = lambda path: True
    plate_holds()
    page_call(loaded, {"cmd": "save", "params": {"size": 60.0, "line_width": 0.42, **TWO_FILAMENTS}, "image": gradient()})
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert "Flow Line Art G-code" in preset[STEP] and SLICING in preset[STEP]


def test_the_tower_can_be_switched_back_on_from_the_warning(loaded, preset):
    preset[STEP] = f'"{SLICING}"'
    use_config(preset)
    page_call(loaded, {"cmd": "state"})
    page_call(loaded, {"cmd": "tower_on"})
    assert preset[TOWER] == "1" and preset[STEP] == f'"{SLICING}"'


def add_a_base_beside_flow_line_art(loaded, preset, delivered=True):
    """Flow Line Art switched its step on after ours; now our next base is sent and has not arrived."""
    save_job(loaded, preset, **TWO_FILAMENTS)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    preset[STEP] += ';"Flow Line Art G-code"'
    loaded.module.plate.add_to_plate = lambda path: delivered
    plate_holds()
    page_call(loaded, {"cmd": "save", "params": {"size": 60.0, "line_width": 0.42, **TWO_FILAMENTS}, "image": gradient()})
    page_call(loaded, {"cmd": "state"})


def test_a_base_that_never_comes_does_not_leave_another_plugins_step_off(loaded, preset, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(loaded.module.time, "monotonic", lambda: now[0])
    add_a_base_beside_flow_line_art(loaded, preset)
    assert "Flow Line Art G-code" not in preset[STEP]  # still loading: OrcaSlicer would ask about unsaved changes
    now[0] += loaded.module.BASE_WAIT_S
    page_call(loaded, {"cmd": "state"})
    assert "Flow Line Art G-code" in preset[STEP] and preset[TOWER] == "1"


def test_a_base_that_could_not_be_sent_gives_the_other_step_back_at_once(loaded, preset):
    add_a_base_beside_flow_line_art(loaded, preset, delivered=False)
    assert "Flow Line Art G-code" in preset[STEP]


MANIFEST = "plugins"  # OrcaSlicer's own list of the wheels a preset's steps come from: "wheel;cloud id;step"
OLD_ENTRY = f"Line_Art_Studio-1.2.1-py3-none-any;;{SLICING}"


def writes_to(preset, monkeypatch, loaded):
    """The step's writes in order. As in OrcaSlicer, each one renews the list of wheels."""
    seen = []

    def update(setting, text):
        preset[setting] = text
        seen.append((setting, text))
        preset[MANIFEST] = f'"{this_wheel()};;{SLICING}"' if SLICING in preset[STEP] else ""

    monkeypatch.setattr(orca.host.preset.process, "update", update)
    return seen


def this_wheel():
    """OrcaSlicer names a plugin's storage folder after its wheel."""
    return Path(harness.storage_dir).name


def test_a_project_saved_with_an_earlier_version_gets_the_step_of_this_one(loaded, preset, monkeypatch):
    """OrcaSlicer looks for the wheel named in the project and refuses to slice, although this version is there."""
    preset.update({STEP: f'"Another step";"{SLICING}"', MANIFEST: f'"Another-1.0;;Another step";"{OLD_ENTRY}"'})
    use_config(preset)
    writes = writes_to(preset, monkeypatch, loaded)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert writes == [(STEP, '"Another step"'), (STEP, f'"Another step";"{SLICING}"')]
    page_call(loaded, {"cmd": "state"})
    assert len(writes) == 2


def test_an_entry_that_stays_old_is_renewed_only_once(loaded, preset, monkeypatch):
    preset.update({STEP: f'"{SLICING}"', MANIFEST: f'"{OLD_ENTRY}"'})
    use_config(preset)
    writes = writes_to(preset, monkeypatch, loaded)
    base_arrives()
    for _ in range(3):
        page_call(loaded, {"cmd": "state"})
        preset[MANIFEST] = f'"{OLD_ENTRY}"'
    assert len(writes) == 2


@pytest.mark.parametrize("entry", ["{wheel};;" + SLICING, "Line Art Studio;0b1f-cloud;" + SLICING, "Another-1.0;;Another step", ""])
def test_an_entry_that_is_not_an_earlier_wheel_is_left_alone(loaded, preset, monkeypatch, entry):
    preset.update({STEP: f'"{SLICING}"', MANIFEST: f'"{entry.format(wheel=this_wheel())}"'})
    use_config(preset)
    writes = writes_to(preset, monkeypatch, loaded)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert writes == []


def test_a_project_without_our_base_keeps_its_entry(loaded, preset, monkeypatch):
    preset.update({STEP: f'"{SLICING}"', MANIFEST: f'"{OLD_ENTRY}"'})
    use_config(preset)
    writes = writes_to(preset, monkeypatch, loaded)
    plate_holds()
    page_call(loaded, {"cmd": "state"})
    assert writes == []


FLOW_STEP = "Flow Line Art G-code"


@pytest.fixture
def busy_neighbor(loaded, preset, monkeypatch):
    """Another plugin that switches its step on whenever our worker waits; returns the settings it left behind."""
    switched_on = []

    def neighbor(_seconds):
        preset[STEP] = f'{preset[STEP]};"{FLOW_STEP}"'.lstrip(";")
        switched_on.append(preset[STEP])

    monkeypatch.setattr(loaded.module.time, "sleep", neighbor)
    return switched_on


def test_an_update_does_not_take_a_step_away_that_was_switched_on_meanwhile(loaded, preset, busy_neighbor, monkeypatch):
    saved = save_job(loaded, preset)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    writes = writes_to(preset, monkeypatch, loaded)
    assert save_job(loaded, preset, on_plate=saved, size=60.0)["plate"] == "present"
    assert not busy_neighbor or FLOW_STEP in preset[STEP]
    assert not [write for write in writes if write[0] == STEP]


def test_renewing_the_entry_leaves_no_gap_for_another_plugins_step(loaded, preset, busy_neighbor, monkeypatch):
    preset.update({STEP: f'"{SLICING}"', MANIFEST: f'"{OLD_ENTRY}"'})
    use_config(preset)
    writes = writes_to(preset, monkeypatch, loaded)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert len(writes) == 2 and (not busy_neighbor or FLOW_STEP in preset[STEP])


@pytest.mark.parametrize("writes_that_work", [0, 1])
def test_a_renewal_that_fails_is_reported(loaded, preset, monkeypatch, writes_that_work):
    preset.update({STEP: f'"{SLICING}"', MANIFEST: f'"{OLD_ENTRY}"'})
    use_config(preset)
    done = []

    def update(setting, text):
        if len(done) >= writes_that_work:
            raise RuntimeError("the preset takes no changes now")
        done.append((setting, text))

    monkeypatch.setattr(orca.host.preset.process, "update", update)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert {"type": "switch_failed"} in harness.posted


def test_a_base_switches_the_object_names_on_that_it_is_found_by(loaded, preset):
    preset["gcode_label_objects"] = "0"
    save_job(loaded, preset, **TWO_FILAMENTS)
    base_arrives()
    page_call(loaded, {"cmd": "state"})
    assert preset["gcode_label_objects"] == "1"


def test_object_names_switched_off_later_are_reported_and_switched_back_on(loaded, preset):
    preset.update({STEP: f'"{SLICING}"', "gcode_label_objects": "0"})
    use_config(preset)
    assert page_call(loaded, {"cmd": "state"})["printer"]["labels"] is False
    page_call(loaded, {"cmd": "switch_on"})
    assert page_call(loaded, {"cmd": "state"})["printer"]["labels"] is True
