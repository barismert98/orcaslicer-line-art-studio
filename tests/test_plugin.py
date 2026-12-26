"""Runs against tools/orca_mock: a strict stand-in, not OrcaSlicer itself."""
import base64
import json
import re
import threading
import time
import zipfile
from pathlib import Path

import pytest
from orca import harness
import orca

ROOT = Path(__file__).resolve().parent.parent
ENTRY = ROOT / "src" / "line_art_studio"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
BAMBU = FIXTURES / "bambu_x1c_relative.gcode"
PAGE = "Line Art Studio"
SLICING = "Line Art Studio G-code"


@pytest.fixture(autouse=True)
def clean():
    harness.reset()
    yield


@pytest.fixture
def loaded():
    return harness.load(ENTRY)


def config_for(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^; ([a-z_0-9]+) = (.*)$", line)
        if match:
            values.setdefault(match.group(1), match.group(2))
    return values


def gradient(size=32):
    data = bytes(int(255 * x / (size - 1)) for _ in range(size) for x in range(size))
    return {"width": size, "height": size, "data": base64.b64encode(data).decode()}


def params(**extra):
    return {"size": 60.0, "line_width": 0.42, **extra}


MIDDLE_OF_THE_FIRST_PLATE = (128.0, 128.0)


def model_object(name, input_file=None, at=MIDDLE_OF_THE_FIRST_PLATE):
    """A model in the open project; `at` is where it stands in the space all plates share."""
    place = harness.fake("orca.host.ModelInstance", offset=lambda: (*at, 0.0))
    return harness.fake("orca.host.ModelObject", name=name, input_file=name if input_file is None else input_file,
                        instances=lambda: [place])


def plate_holds(*objects, selected=0):
    """The models of the open project, and which of its plates is selected."""
    harness.set_host(model=lambda: harness.fake("orca.host.Model", objects=lambda: list(objects),
                                                current_plate_index=lambda: selected))


def use_config(config):
    harness.set_host(preset_bundle=lambda: harness.fake("orca.host.PresetBundle", full_config_value=config.get))


def page_call(loaded, data):
    page = loaded.capability(PAGE)
    with harness._callback():
        page.on_message(data)
    while page._worker is not None and page._worker.is_alive():  # a worker may start the next one
        page._worker.join(60)
    return harness.posted[-1]


def preview_job(loaded, config, **extra):
    use_config(config)
    return page_call(loaded, {"cmd": "preview", "params": params(**extra), "image": gradient()})


def save_job(loaded, config, on_plate=None, added=True, **extra):
    """Presses Add to plate; `on_plate` is the reply that put the base there which is on the plate already."""
    preview_job(loaded, config, **extra)
    objects = []
    if on_plate:
        objects.append(model_object(base_of(on_plate), "C:\\x\\" + base_of(on_plate)))
    plate_holds(*objects)
    sent = []

    def fake_add(path):
        sent.append(path)
        return added

    loaded.module.plate.add_to_plate = fake_add
    reply = page_call(loaded, {"cmd": "save", "params": params(**extra), "image": gradient()})
    reply["sent"] = sent
    return reply


def two_filament_config():
    return {**config_for(BAMBU), "filament_colour": "#FFFFFF;#101010"}


def test_registers_capabilities_and_asks_for_threads(loaded):
    assert sorted(c.get_name() for c in loaded.capabilities) == [PAGE, SLICING]
    assert any(p["threading"] for p in loaded.permissions)


def test_tab_icon_points_at_a_packaged_svg(loaded):
    icon = loaded.capability(PAGE).get_icon()
    assert icon.endswith("/icon.svg") and "\\" not in icon
    assert Path(icon).is_file() and Path(icon).read_text(encoding="utf-8").startswith("<svg")


def test_page_has_bridge_and_no_flow_controls(loaded):
    page = loaded.capability(PAGE).get_ui()
    assert "orca.postMessage" in page
    for gone in ("width_min", "width_max", "Flow multiplier"):
        assert gone not in page


def test_page_is_the_workbench_with_the_family_style(loaded):
    page = loaded.capability(PAGE).get_ui()
    assert "/*ONELINE_CSS*/" not in page and "--ol-surface" in page
    for part in ('id="checks"', 'id="lastSlice"', 'id="modes"', 'id="save"', "<details"):
        assert part in page
    fields = re.search(r"var fields = (\[.*?\]);", page, re.S).group(1)
    for name in json.loads(fields):
        assert f'id="{name}"' in page


def test_the_style_block_is_the_package_s_own_copy():
    assert (ENTRY / "oneline_ui.py").is_file()
    assert "from .oneline_ui import CSS" in (ENTRY / "ui.py").read_text(encoding="utf-8")


def test_init_lists_the_real_styles(loaded):
    use_config(config_for(BAMBU))
    plate_holds()
    with harness._callback():
        loaded.capability(PAGE).on_message({"cmd": "init"})
    init = next(m for m in harness.posted if m["type"] == "init")
    assert init["styles"] == list(loaded.module.modes.GENERATORS)
    assert init["params"]["mode"] == "tsp" and init["selected"] is False and init["on_plate"] is False


def test_init_sends_the_validated_limits_and_auto_tone_on(loaded):
    use_config(config_for(BAMBU))
    plate_holds()
    with harness._callback():
        loaded.capability(PAGE).on_message({"cmd": "init"})
    init = next(m for m in harness.posted if m["type"] == "init")
    core = loaded.module.art_module
    assert init["limits"] == {**{name: list(limits) for name, limits in core.SLIDER_LIMITS.items()}, "min_side": core.MIN_SIZE}
    assert [shape["id"] for shape in init["shapes"]] == list(loaded.module.shapes.SHAPES)
    assert init["params"]["auto_tone"] is True


def test_the_shape_choices_carry_their_real_outline(loaded):
    use_config(config_for(BAMBU))
    plate_holds()
    with harness._callback():
        loaded.capability(PAGE).on_message({"cmd": "init"})
    init = next(m for m in harness.posted if m["type"] == "init")
    circle = next(shape for shape in init["shapes"] if shape["id"] == "circle")
    assert len(circle["outline"]) == loaded.module.shapes.CURVE_SEGMENTS


def test_saving_an_oval_writes_a_matching_base_and_job(loaded):
    plate_holds()
    extra = {"shape": "oval", "width": 90.0, "height": 70.0}
    reply = save_job(loaded, config_for(BAMBU), **extra)
    saved = json.loads(job_file_of(reply).read_text(encoding="utf-8"))
    assert saved["params"]["shape"] == "oval" and saved["base"]["extents"] == [90.0, 70.0]
    assert Path(reply["stl"]).is_file()


def test_state_reads_the_presets_and_the_plate_each_time(loaded):
    config = {**config_for(BAMBU), "layer_height": "0.16", "slicing_pipeline_plugin": SLICING}
    use_config(config)
    plate_holds()
    state = page_call(loaded, {"cmd": "state"})
    assert state["type"] == "state" and state["selected"] is True and state["on_plate"] is False
    assert state["printer"]["layer_height"] == pytest.approx(0.16) and state["status"] is None
    config["layer_height"] = "0.2"
    config["slicing_pipeline_plugin"] = ""
    plate_holds(model_object("line_art_studio_base.stl"))
    state = page_call(loaded, {"cmd": "state"})
    assert state["selected"] is False and state["on_plate"] is True
    assert state["printer"]["layer_height"] == pytest.approx(0.2)


def test_preview_carries_the_checklist_state(loaded):
    plate_holds()
    reply = preview_job(loaded, config_for(BAMBU))
    assert reply["selected"] is False and reply["on_plate"] is False


def test_init_offers_printer_values(loaded):
    use_config(config_for(BAMBU))
    plate_holds()
    with harness._callback():
        loaded.capability(PAGE).on_message({"cmd": "init"})
    init = next(m for m in harness.posted if m["type"] == "init")
    assert init["machine"]["nozzle"] == pytest.approx(0.4) and init["machine"]["layer_height"] == pytest.approx(0.2)
    sent = init["params"]
    assert sent["line_width"] == pytest.approx(0.42) and sent["width"] == 150.0 and sent["shape"] == "square"


def test_a_smaller_bed_gets_a_picture_that_fits(loaded):
    use_config({**config_for(BAMBU), "printable_area": "0x0,120x0,120x120,0x120"})
    plate_holds()
    with harness._callback():
        loaded.capability(PAGE).on_message({"cmd": "init"})
    init = next(m for m in harness.posted if m["type"] == "init")
    assert init["params"]["width"] == init["params"]["height"] == 120.0


def test_the_lighter_filament_starts_as_the_base(loaded):
    use_config({**config_for(BAMBU), "filament_colour": "#101010;#FFFFFF"})
    plate_holds()
    with harness._callback():
        loaded.capability(PAGE).on_message({"cmd": "init"})
    sent = next(m for m in harness.posted if m["type"] == "init")["params"]
    assert (sent["base_filament"], sent["art_filament"]) == (2, 1)


def test_preview_runs_on_a_worker_and_returns_the_line(loaded):
    plate_holds()
    reply = preview_job(loaded, config_for(BAMBU))
    assert reply["type"] == "preview" and reply["stats"]["points"] > 100
    assert len(base64.b64decode(reply["line"]["points"])) > 400 and reply["line"]["shape"] == "square"
    assert reply["reading"]["verdict"] in ("good", "too_fine", "too_flat")
    assert loaded.capability(PAGE)._worker is not None


def test_preview_reuses_the_line_when_only_printer_values_change(loaded):
    config = config_for(BAMBU)
    preview_job(loaded, config)
    page = loaded.capability(PAGE)
    first = page._line
    preview_job(loaded, config, speed=20.0)
    assert page._line is first


def test_a_newer_preview_replaces_the_older_one(loaded):
    use_config(config_for(BAMBU))
    page = loaded.capability(PAGE)
    message = {"cmd": "preview", "params": params(), "image": gradient()}
    with harness._callback():
        page.on_message(message)
        old = page._worker
        page.on_message({**message, "params": params(size=70.0)})
    old.join(60)
    page._worker.join(60)
    previews = [m for m in harness.posted if m["type"] == "preview"]
    assert len(previews) == 1 and page._line_key is not None


def test_refused_threads_still_compute(loaded, monkeypatch):
    def refuse(self):
        raise PermissionError("no threads")

    monkeypatch.setattr(loaded.module.threading.Thread, "start", refuse)
    reply = preview_job(loaded, config_for(BAMBU))
    assert reply["type"] == "preview"


def test_page_reports_bad_settings(loaded):
    reply = preview_job(loaded, config_for(BAMBU), line_width=2.0)
    assert reply["type"] == "error"


def test_preview_without_image_asks_for_one(loaded):
    use_config(config_for(BAMBU))
    assert page_call(loaded, {"cmd": "preview", "params": params(), "image": None})["type"] == "error"


def test_save_without_a_preview_finds_the_line_itself(loaded):
    use_config(config_for(BAMBU))
    plate_holds()
    loaded.module.plate.add_to_plate = lambda path: True
    page_call(loaded, {"cmd": "save", "params": params(), "image": gradient()})
    reply = next(m for m in harness.posted if m["type"] == "saved")
    assert reply["plate"] == "added" and Path(reply["stl"]).is_file()


def test_saving_while_the_preview_is_still_drawn_waits_for_its_line(loaded, monkeypatch):
    """Finding the same line twice at once kept the button at "Adding to the plate" for half a minute."""
    use_config(config_for(BAMBU))
    plate_holds()
    loaded.module.plate.add_to_plate = lambda path: True
    generate, calls, may_finish = loaded.module.modes.generate, [], threading.Event()

    def slow_generate(*args):
        calls.append(args)
        may_finish.wait(10)
        return generate(*args)

    monkeypatch.setattr(loaded.module.modes, "generate", slow_generate)
    page = loaded.capability(PAGE)
    message = {"params": params(), "image": gradient()}
    with harness._callback():
        page.on_message({**message, "cmd": "preview"})
        preview = page._worker
        page.on_message({**message, "cmd": "save"})
    time.sleep(0.2)
    may_finish.set()
    preview.join(60)
    page._worker.join(60)
    assert len(calls) == 1
    assert {"preview", "saved"} <= {m["type"] for m in harness.posted}


def test_save_adds_base_to_plate(loaded):
    reply = save_job(loaded, config_for(BAMBU))
    assert reply["plate"] == "added" and reply["sent"] == [reply["stl"]]
    assert reply["height"] == pytest.approx(1.0)
    assert Path(reply["stl"]).stat().st_size == 84 + 16 * 50


def test_save_does_not_duplicate_base(loaded):
    config = config_for(BAMBU)
    reply = save_job(loaded, config, on_plate=save_job(loaded, config))
    assert reply["type"] == "error" and "kept" in reply["message"]  # no preset editor here: see test_saved_projects
    assert reply["sent"] == []


def test_save_reports_stale_base(loaded):
    config = config_for(BAMBU)
    reply = save_job(loaded, config, on_plate=save_job(loaded, config), size=70.0)
    assert reply["plate"] == "stale" and reply["sent"] == []


def test_save_falls_back_to_manual(loaded):
    assert save_job(loaded, config_for(BAMBU), added=False)["plate"] == "manual"


def test_two_filaments_write_a_two_part_3mf(loaded):
    harness.set_host(app_info=lambda: {"version": "2.5.0"})
    reply = save_job(loaded, two_filament_config(), base_filament=1, art_filament=2, art_layers=2, layer_height=0.2)
    assert reply["plate"] == "added" and reply["stl"].endswith(".3mf") and reply["height"] == pytest.approx(1.2)
    with zipfile.ZipFile(reply["stl"]) as archive:
        settings = archive.read("Metadata/model_settings.config").decode()
        meshes = archive.read("3D/Objects/line_art_studio_base.model").decode()
        assert "Metadata/project_settings.config" not in archive.namelist()
    assert re.findall(r'<part id="(\d)".*?key="extruder" value="(\d)"', settings) == [("1", "1"), ("2", "2")]
    assert '<object id="2"' in meshes


def test_unknown_filament_slot_is_refused(loaded):
    config = config_for(BAMBU) | {"filament_colour": "#FFFFFF"}
    assert preview_job(loaded, config, art_filament=3)["type"] == "error"


def test_slicing_replaces_the_top_layer_from_the_saved_line(loaded, tmp_path):
    config = config_for(BAMBU)
    reply = save_job(loaded, config)
    target = tmp_path / "plate.gcode"
    target.write_bytes(plate_printing(reply))
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=config.get)
    assert result.status == orca.PluginResult.Success
    text = target.read_text(encoding="utf-8")
    assert "; LINE_ART_STUDIO_START" in text and "; EXECUTABLE_BLOCK_END" in text
    reply = page_call(loaded, {"cmd": "status"})
    assert reply["status"]["ok"] and reply["status"]["changed"]
    first = target.read_bytes()
    loaded.run_slicing(SLICING, gcode_path=str(target), config_value=config.get)
    assert target.read_bytes() == first


def test_slicing_ignores_other_steps(loaded, tmp_path):
    target = tmp_path / "plate.gcode"
    target.write_text("x")
    result = loaded.run_slicing(SLICING, step=orca.slicing.Step.posSlice, gcode_path=str(target))
    assert result.status == orca.PluginResult.Success and target.read_text() == "x"


def test_slicing_leaves_other_prints_alone(loaded, tmp_path):
    config = config_for(BAMBU)
    save_job(loaded, config, size=80.0)
    target = tmp_path / "plate.gcode"
    other_model = BAMBU.read_bytes().replace(loaded.module.BASE_NAME.encode(), b"somebody_elses_part.stl")
    target.write_bytes(other_model)
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=config.get)
    assert result.status == orca.PluginResult.Success and target.read_bytes() == other_model


def test_our_base_without_its_drawing_stops_the_slice(loaded, tmp_path):
    """Going on would print a blank base, which the user would see only on the printer."""
    config = config_for(BAMBU)
    plate = plate_printing(save_job(loaded, config, size=80.0))
    target = tmp_path / "plate.gcode"
    target.write_bytes(plate)
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=config.get)
    assert result.status == orca.PluginResult.FatalError and target.read_bytes() == plate
    assert loaded.module.BLANK_BASE in result.message


def base_of(reply):
    """The object name OrcaSlicer gives the base in the file Add to plate wrote."""
    return Path(reply["stl"]).name


def job_file_of(reply):
    """The file that holds the drawing of the base, or of the sampler, that was just saved."""
    return Path(reply["stl"]).with_name(f"job_{Path(reply['stl']).stem.rpartition('_')[2]}.json")


def plate_printing(reply):
    """The fixture's G-code as it comes out when it holds the base that was just saved."""
    return BAMBU.read_bytes().replace(b"line_art_studio_base.stl", base_of(reply).encode())


def slice_plate_holding(loaded, tmp_path, object_name, config=None):
    """The step's result for a plate that prints `object_name`; the G-code must come out unchanged."""
    target = tmp_path / "plate.gcode"
    plate = BAMBU.read_bytes().replace(loaded.module.BASE_NAME.encode(), object_name.encode())
    target.write_bytes(plate)
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=(config or {}).get)
    assert target.read_bytes() == plate
    return result


def test_another_print_slices_without_a_saved_job(loaded, tmp_path):
    result = slice_plate_holding(loaded, tmp_path, "somebody_elses_part.stl")
    assert result.status == orca.PluginResult.Success


@pytest.mark.parametrize("ours", ["line_art_studio_base", "D01 tsp"])
def test_a_reopened_project_without_its_saved_job_stops_the_slice(loaded, tmp_path, ours):
    """The project file does not hold the drawing, so on another computer the base would print blank."""
    result = slice_plate_holding(loaded, tmp_path, ours)
    assert result.status == orca.PluginResult.FatalError
    assert loaded.module.BLANK_BASE in result.message and "Add to plate" in result.message


def test_a_reopened_sampler_stops_the_slice_when_the_saved_job_is_a_newer_one(loaded, tmp_path):
    config = config_for(BAMBU)
    save_job(loaded, config, size=80.0)
    result = slice_plate_holding(loaded, tmp_path, "D01 tsp", config)
    assert result.status == orca.PluginResult.FatalError and loaded.module.BLANK_BASE in result.message


def save_sampler(loaded, config, **extra):
    harness.set_host(app_info=lambda: {"version": "2.5.1"})
    use_config(config)
    plate_holds()
    loaded.module.plate.add_to_plate = lambda path: True
    page_call(loaded, {"cmd": "sampler", "params": params(**{"base_filament": 1, "art_filament": 2, **extra}), "image": gradient(24)})
    return next(m for m in harness.posted if m["type"] in ("saved", "error"))


def test_the_sampler_button_writes_the_job_and_the_project(loaded):
    reply = save_sampler(loaded, two_filament_config(), layer_height=0.2)
    assert reply["type"] == "saved" and reply["sampler"] and reply["stl"].endswith(".3mf") and reply["drafts"] == 13
    job = json.loads(job_file_of(reply).read_text(encoding="utf-8"))
    assert job["kind"] == "sampler" and len(job["drafts"]) == 13 and re.fullmatch(r"D01 tsp_[0-9a-f]{8}", job["drafts"][0]["name"])
    with zipfile.ZipFile(reply["stl"]) as archive:
        settings = archive.read("Metadata/model_settings.config").decode()
        assert "Metadata/project_settings.config" not in archive.namelist()
    assert settings.count("<plate>") == 2 and re.search(r'value="D13 invert_[0-9a-f]{8}"', settings)


def test_the_sampler_needs_two_filaments(loaded):
    reply = save_sampler(loaded, config_for(BAMBU) | {"filament_colour": "#FFFFFF"}, art_filament=1)
    assert reply["type"] == "error" and "separate base and line filaments" in reply["message"]


def test_the_sampler_needs_a_picture(loaded):
    use_config(two_filament_config())
    reply = page_call(loaded, {"cmd": "sampler", "params": params(), "image": None})
    assert reply["type"] == "error" and reply["message"] == loaded.module.NO_PICTURE


def test_the_page_offers_the_sampler_button(loaded):
    html = loaded.capability(PAGE).get_ui()
    assert "Make the 13 drafts" in html and 'cmd: "sampler"' in html


def test_a_sampler_job_does_not_let_a_single_base_print_blank(loaded, tmp_path):
    config = two_filament_config()
    save_sampler(loaded, config)
    target = tmp_path / "plate.gcode"
    target.write_bytes(BAMBU.read_bytes())
    result = loaded.run_slicing(SLICING, gcode_path=str(target), config_value=config.get)
    assert result.status == orca.PluginResult.FatalError and target.read_bytes() == BAMBU.read_bytes()
    assert loaded.module.DRAWING_GONE in result.message