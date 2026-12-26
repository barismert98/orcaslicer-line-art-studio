"""What the tab knows before a press adds anything to the plate, and what a press never overwrites."""
from pathlib import Path

import pytest
from orca import harness

from test_plugin import BAMBU, PAGE, clean, config_for, job_file_of, loaded, model_object, page_call, plate_holds, save_job, use_config  # noqa: F401  (fixtures)

BASE = "line_art_studio_base"
OTHER_SIZE = 80.0


def model(name):
    return model_object(name, "")


@pytest.mark.parametrize("value, expected", [("1", True), ("0", False)])
def test_state_reports_the_prime_tower(loaded, value, expected):  # noqa: F811
    use_config(dict(config_for(BAMBU), enable_prime_tower=value))
    assert page_call(loaded, {"cmd": "state"})["printer"]["tower"] is expected


@pytest.mark.parametrize("dirty", [True, False])
def test_state_says_when_presets_have_unsaved_changes(loaded, dirty):  # noqa: F811
    use_config(config_for(BAMBU))
    harness.set_host(plater=lambda: harness.fake("orca.host.Plater", is_presets_dirty=lambda: dirty))
    assert page_call(loaded, {"cmd": "state"})["before_save"]["unsaved"] is dirty


def test_permission_note_lasts_until_the_first_save(loaded):  # noqa: F811
    config = config_for(BAMBU)
    use_config(config)
    assert page_call(loaded, {"cmd": "state"})["before_save"]["first_save"] is True
    save_job(loaded, config)
    assert page_call(loaded, {"cmd": "state"})["before_save"]["first_save"] is False


@pytest.mark.parametrize("models, others", [
    ([BASE], False),
    (["Cube", BASE], True),
    (["Cube"], False),
])
def test_state_tells_when_the_base_has_company(loaded, models, others):  # noqa: F811
    use_config(config_for(BAMBU))
    plate_holds(*(model(name) for name in models))
    assert page_call(loaded, {"cmd": "state"})["with_other_models"] is others


def test_a_drawing_for_another_base_leaves_the_one_on_the_plate_alone(loaded):  # noqa: F811
    config = config_for(BAMBU)
    saved = save_job(loaded, config)
    job = job_file_of(saved)
    before = job.read_text(encoding="utf-8")
    for _press in range(2):
        assert save_job(loaded, config, on_plate=saved, size=OTHER_SIZE)["plate"] == "stale"
        assert job.read_text(encoding="utf-8") == before


def test_a_fault_nobody_planned_for_still_reaches_the_page(loaded, monkeypatch):  # noqa: F811
    use_config(config_for(BAMBU))
    page = loaded.capability(PAGE)
    monkeypatch.setattr(page, "_state", lambda _data: 1 / 0)
    with harness._callback(), pytest.raises(ZeroDivisionError):
        page.on_message({"cmd": "state"})
    assert "ZeroDivisionError" in str(harness.posted[-1])
