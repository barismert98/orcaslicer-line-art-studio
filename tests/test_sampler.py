"""The sampler: many drafts in one project, each object's own top-layer block replaced by its own line."""
import io
import itertools
import json
import math
import re
import zipfile
from dataclasses import replace
from functools import lru_cache
from xml.sax.saxutils import unescape

import pytest

from core import art as A, gcode, pipeline, placeholder, sampler, shapes, splice
from core.gcode import START_MARK
from core.image import GrayImage

TEMPLATE = A.Params(nozzle=0.4, layer_height=0.2, line_width=0.42, base_filament=1, art_filament=2)
TOWER = (15.0, 220.0, 37.7, 242.7)  # where OrcaSlicer put an X1C prime tower in the 2.5.1 slice
WALL = 0.42  # mm, the outer wall's centerline sits this much inside the base edge in total
RETRACT = 0.8
LABEL_BASE = 100


def picture(size=48):
    """A synthetic radial gradient: dark in the middle, so every style has tone to follow."""
    middle = (size - 1) / 2
    return GrayImage(size, size, bytes(min(255, int(255 * math.hypot(x - middle, y - middle) / middle)) for y in range(size) for x in range(size)))


def square_line(half):
    """A small hand-made line, so G-code tests do not wait for the real generators."""
    points = [(-half, -half), (half, -half), (half, half), (-half, half), (-half, -half + 1.0)]
    return A.Line(points, [0.42] * (len(points) - 1))


@lru_cache(maxsize=None)
def drafts():
    return tuple(sampler.standard_drafts(TEMPLATE))


def entries(chosen):
    return [(draft.name, draft.params, square_line(20.0)) for draft in chosen]


def rim_loop(rim, cx, cy):
    """The outer wall of a base: its outline pulled in by half a wall, as the slicer's centerline runs."""
    width, height = shapes.extents(rim)
    scale_x, scale_y = (width - WALL) / width, (height - WALL) / height
    return [(cx + x * scale_x, cy + y * scale_y) for x, y in rim] + [(cx + rim[0][0] * scale_x, cy + rim[0][1] * scale_y)]


def object_layer(name, label, index, rim, center, z):
    """One object's block on one layer, in the order Bambu G-code writes it."""
    loop = rim_loop(rim, *center)
    lines = [
        f"; printing object {name} id:{index} copy 0",
        f"; start printing object, unique label id: {label}",
        "M624 AQAAAAAAAAA=",
        f"G1 X{loop[0][0]:.3f} Y{loop[0][1]:.3f} Z{z + 0.4:.3f} F30000",
        f"G1 Z{z:.3f}",
        f"G1 E{RETRACT} F1800",
        "; FEATURE: Outer wall",
        "G1 F6000",
    ]
    lines += [f"G1 X{x:.3f} Y{y:.3f} E.03" for x, y in loop[1:]]
    lines += [
        f"; stop printing object {name} id:{index} copy 0",
        f"G1 E-{RETRACT} F1800",
        f"; stop printing object, unique label id: {label}",
        "M625",
    ]
    return lines


def plate_gcode(objects, layers=2, tool_on_top=1, short=()):
    """A Bambu-style relative-E print of several bases; objects named in `short` stop one layer early."""
    lines = ["; HEADER_BLOCK_START", "; model label id: " + ",".join(str(LABEL_BASE + i) for i in range(len(objects))), "; HEADER_BLOCK_END", "M83", "G90"]
    for layer in range(layers):
        z = round(0.2 * (layer + 1), 3)
        lines += ["; CHANGE_LAYER", f"; Z_HEIGHT: {z}", "; LAYER_HEIGHT: 0.2", "; layer num/total_layer_count: x"]
        if layer == layers - 1:
            lines += ["; FEATURE: Prime tower", f"T{tool_on_top}", "G1 X20 Y225 E.5", "G1 X30 Y225 E.5", "G1 E-.8 F1800"]
        for index, (name, rim, center) in enumerate(objects):
            if layer == layers - 1 and name in short:
                continue
            lines += object_layer(name, LABEL_BASE + index, index, rim, center, z)
    lines += ["; filament end gcode", "; MACHINE_END_GCODE_START", "M400", "; EXECUTABLE_BLOCK_END", ""]
    return "\n".join(lines)


def debt_at(lines):
    """How far the filament is retracted on entry to each line."""
    state, position, high = [], 0.0, 0.0
    for line in lines:
        state.append(high - position)
        code = line.split(";", 1)[0].strip()
        if code.startswith(("G0", "G1", "G2", "G3")):
            match = re.search(r"E([-+]?[0-9]*\.?[0-9]+)", code)
            if match:
                position += float(match.group(1))
                high = max(high, position)
    return state


def art_blocks(lines):
    starts = [i for i, line in enumerate(lines) if line == START_MARK]
    ends = [i for i, line in enumerate(lines) if line == gcode.END_MARK]
    return list(zip(starts, ends))


def extruded_points(block):
    x = y = None
    points = []
    for line in block:
        words = dict(re.findall(r"([XYE])([-+]?[0-9]*\.?[0-9]+)", line.split(";", 1)[0]))
        x, y = float(words.get("X", x or 0)), float(words.get("Y", y or 0))
        if float(words.get("E", 0)) > 0 and ("X" in words or "Y" in words):
            points.append((x, y))
    return points


# The standard draft set


def test_the_standard_set_is_the_map_s_thirteen_drafts():
    names = [draft.name for draft in drafts()]
    assert names == [
        "D01 tsp", "D02 waves", "D03 hilbert", "D04 circle", "D05 rectangle 60x80", "D06 oval 60x80",
        "D07 rounded rectangle 80x60", "D08 hexagon 70", "D09 spacing 2.0", "D10 contrast 1.8", "D11 gamma 0.6",
        "D12 auto tone off", "D13 invert",
    ]


def test_each_draft_has_its_style_shape_and_setting():
    by_number = {draft.number: draft.params for draft in drafts()}
    assert [by_number[n].mode for n in (1, 2, 3)] == ["tsp", "waves", "hilbert"]
    assert all(by_number[n].mode == "hilbert" for n in range(3, 14))
    assert shapes.extents(by_number[3].outline) == pytest.approx((60.0, 60.0))
    assert (by_number[4].shape, by_number[5].shape, by_number[6].shape) == ("circle", "rectangle", "oval")
    assert shapes.extents(by_number[5].outline) == pytest.approx((60.0, 80.0))
    assert shapes.extents(by_number[6].outline) == pytest.approx((60.0, 80.0), abs=0.01)
    assert by_number[7].shape == "rounded_rectangle" and shapes.extents(by_number[7].outline) == pytest.approx((80.0, 60.0), abs=0.01)
    assert by_number[8].shape == "hexagon" and shapes.extents(by_number[8].outline)[0] == pytest.approx(70.0)
    assert by_number[9].spacing == 2.0 and by_number[10].contrast == 1.8 and by_number[11].gamma == 0.6
    assert not by_number[12].auto_tone and by_number[3].auto_tone
    assert by_number[13].invert and not by_number[3].invert


def test_invert_swaps_the_base_and_line_slots():
    by_number = {draft.number: draft.params for draft in drafts()}
    assert (by_number[3].base_filament, by_number[3].art_filament) == (1, 2)
    assert (by_number[13].base_filament, by_number[13].art_filament) == (2, 1)


def test_drafts_keep_the_printer_values_and_drop_the_tab_s_style_settings():
    template = replace(TEMPLATE, speed=30.0, spacing=3.0, contrast=0.5, art_layers=3, color_change="pause", base_layers=5)
    reference = next(draft.params for draft in sampler.standard_drafts(template) if draft.number == 3)
    assert reference.speed == 30.0 and reference.base_layers == 5 and reference.line_width == 0.42
    assert (reference.spacing, reference.contrast) == (A.Params.spacing, A.Params.contrast)
    assert reference.art_layers == 1 and reference.color_change == "none"


def test_one_filament_tab_settings_still_give_a_two_filament_sampler():
    one = replace(TEMPLATE, base_filament=1, art_filament=1)
    assert all(draft.params.two_filaments for draft in sampler.standard_drafts(one))


def test_the_layout_fits_two_x1c_plates_and_keeps_the_prime_tower_clear():
    for plate in (1, 2):
        boxes = []
        for draft in drafts():
            if draft.plate != plate:
                continue
            width, height = shapes.extents(draft.params.outline)
            x, y = draft.position[0], draft.position[1] - sampler.PLACEMENT_Y_SHIFT
            boxes.append((x - width / 2, y - height / 2, x + width / 2, y + height / 2))
        for low_x, low_y, high_x, high_y in boxes:
            assert low_x > 0 and low_y > 0 and high_x < sampler.BED_SIDE and high_y < sampler.BED_SIDE
            assert high_x < TOWER[0] or low_x > TOWER[2] or high_y < TOWER[1] or low_y > TOWER[3]
        for first, second in itertools.combinations(boxes, 2):
            apart = first[2] < second[0] or second[2] < first[0] or first[3] < second[1] or second[3] < first[1]
            assert apart
    assert {draft.plate for draft in drafts()} == {1, 2}


def test_lines_are_made_for_every_draft_from_one_picture():
    chosen = [draft for draft in drafts() if draft.number in (2, 5)]
    lines = sampler.lines(chosen, picture(), A.Machine())
    assert len(lines) == 2
    for draft, line in zip(chosen, lines):
        width, height = shapes.extents(draft.params.outline)
        xs, ys = zip(*line.points)
        assert max(xs) - min(xs) < width and max(ys) - min(ys) < height


# The sampler job


def test_sampler_job_round_trip():
    chosen = list(drafts())[:3]
    job = pipeline.sampler_job_to_dict(entries(chosen))
    assert job["kind"] == "sampler" and job["version"] == pipeline.JOB_VERSION and pipeline.is_sampler(job)
    back = pipeline.drafts_from_job(job)
    assert [name for name, _params, _line in back] == [draft.name for draft in chosen]
    assert back[1][1] == chosen[1].params and back[1][2].points == square_line(20.0).points


def test_a_single_job_is_not_a_sampler_and_keeps_its_format():
    job = pipeline.job_to_dict(TEMPLATE, square_line(20.0))
    assert not pipeline.is_sampler(job) and job["version"] == 1 and "drafts" not in job


# Slicing a sampler plate


def layout(chosen):
    return [(draft.name, draft.params.outline, (draft.position[0], draft.position[1])) for draft in chosen]


def plate_one():
    return [draft for draft in drafts() if draft.plate == 1]


def test_every_draft_on_the_plate_gets_its_own_line_and_nothing_else_changes():
    chosen = plate_one()[:3]
    stranger = ("someone else's cube", shapes.outline("square", 60.0, 60.0), (134.0, 46.0))
    text = plate_gcode(layout(chosen) + [stranger])
    outcome = pipeline.process(text, pipeline.sampler_job_to_dict(entries(drafts())), {}.get)
    assert outcome.changed and "3 of the sampler's 13 drafts" in outcome.message
    before, after = text.split("\n"), outcome.text.split("\n")
    blocks = art_blocks(after)
    assert len(blocks) == 3
    removed = []
    top_layer = max(i for i, line in enumerate(before) if line == "; CHANGE_LAYER")
    for index, (name, _rim, _center) in enumerate(layout(chosen)):
        first = before.index(f"; start printing object, unique label id: {LABEL_BASE + index}", top_layer)
        end = next(k for k in range(first, len(before)) if before[k].startswith(f"; stop printing object {name} "))
        removed.append((first + 2, end))
    kept_after = [line for k, line in enumerate(after) if not any(a <= k <= b for a, b in blocks)]
    kept_before = [line for k, line in enumerate(before) if not any(a <= k < b for a, b in removed)]
    # Comments may repeat the slicer's own feature after a drawing, for its preview; no move changes.
    assert [line for line in kept_after if not line.startswith(";")] == [line for line in kept_before if not line.startswith(";")]
    debt_before, debt_after = debt_at(before), debt_at(after)
    for (a, b), (first, end), draft in zip(blocks, removed, chosen):
        assert debt_after[b + 1] == pytest.approx(debt_before[end], abs=1e-6)
        points = extruded_points(after[a:b])
        cx, cy = draft.position
        assert all(abs(x - cx) <= 20.01 and abs(y - cy) <= 20.01 for x, y in points)


def test_a_sampler_plate_is_processed_once():
    text = plate_gcode(layout(plate_one()[:2]))
    job = pipeline.sampler_job_to_dict(entries(drafts()))
    once = pipeline.process(text, job, {}.get)
    assert pipeline.process(once.text, job, {}.get).text == once.text


def test_a_print_without_any_draft_is_left_alone():
    text = plate_gcode([("cube", shapes.outline("square", 60.0, 60.0), (128.0, 128.0))])
    outcome = pipeline.process(text, pipeline.sampler_job_to_dict(entries(drafts())), {}.get)
    assert not outcome.changed and outcome.text == text and "None of the sampler's drafts" in outcome.message


def test_a_draft_whose_base_does_not_match_is_refused_by_name():
    draft = plate_one()[0]
    text = plate_gcode([(draft.name, shapes.outline("square", 70.0, 70.0), draft.position)])
    with pytest.raises(A.ArtError, match=f"{draft.name}.*does not match"):
        pipeline.process(text, pipeline.sampler_job_to_dict(entries(drafts())), {}.get)


def test_a_draft_missing_from_the_top_layer_is_refused_by_name():
    first, second = plate_one()[:2]
    text = plate_gcode(layout([first, second]), layers=3, short=(second.name,))
    with pytest.raises(A.ArtError, match=f"{second.name}.*top layer"):
        pipeline.process(text, pipeline.sampler_job_to_dict(entries(drafts())), {}.get)


def test_a_draft_printed_in_the_wrong_filament_is_refused_by_name():
    draft = plate_one()[0]
    text = plate_gcode(layout([draft]), tool_on_top=0)
    with pytest.raises(A.ArtError, match=f"{draft.name}.*filament"):
        pipeline.process(text, pipeline.sampler_job_to_dict(entries(drafts())), {}.get)


def test_object_blocks_are_found_by_name_with_their_own_extents_and_state():
    chosen = plate_one()[:2]
    lines = plate_gcode(layout(chosen)).split("\n")
    blocks = {block.name: block for block in splice.object_blocks(lines)}
    assert set(blocks) == {draft.name for draft in chosen}
    for draft in chosen:
        block = blocks[draft.name]
        assert block.top.center == pytest.approx(draft.position, abs=0.01)
        assert block.top.size == pytest.approx((60.0 - WALL, 60.0 - WALL), abs=0.01)
        assert block.top.tool == 1 and block.top.relative_e and block.top.debt_start == pytest.approx(RETRACT)
        assert block.debt_end == pytest.approx(0.0)
        assert lines[block.top.region_start - 1].startswith("M624")
        assert lines[block.top.region_end].startswith(f"; stop printing object {draft.name} ")
    assert splice.object_names(lines) == {draft.name for draft in chosen}


# The emitted block's exit state


def test_emit_can_leave_the_filament_as_the_slicer_expects():
    built = A.build(TEMPLATE, square_line(20.0), A.Machine(), 0.2)
    default = gcode.emit(built, 100, 100, 1.0, True)
    assert default == gcode.emit(built, 100, 100, 1.0, True, debt_after=None)
    level = gcode.emit(built, 100, 100, 1.0, True, debt_after=0.0)
    assert len(level) == len(default) - 1
    debt = gcode.emit(built, 100, 100, 1.0, True, debt_after=0.5)
    assert "G1 E-0.5 F1800" in debt


# The project file


def project(chosen=None):
    return placeholder.sampler_3mf(sampler.objects(list(chosen or drafts())), 0.8, 1.0)


def root_metadata(root):
    return {name: unescape(value) for name, value in re.findall(r'<metadata name="([^"]+)">(.*?)</metadata>', root, re.S)}


def test_the_project_opens_as_a_published_project_that_keeps_the_user_s_presets():
    """OrcaSlicer 2.5.2 keeps a 3MF's plates only when it loads a project config. A published 3MF carries
    that config in its model metadata and leaves the user's presets selected; a tag-less one opens silently."""
    with zipfile.ZipFile(io.BytesIO(project())) as archive:
        names = archive.namelist()
        root = archive.read("3D/3dmodel.model").decode()
        meshes = archive.read("3D/Objects/" + placeholder.SAMPLER_MESHES).decode()
    metadata = root_metadata(root)
    assert metadata["orca_published"] == "1"
    assert json.loads(metadata["orca_published_keys"]) == []  # nothing is laid over the user's presets
    payload = dict(line.split(" = ", 1) for line in metadata["orca_published_config"].splitlines())
    assert payload == {"wipe_tower_x": "15,15", "wipe_tower_y": "220,220"}  # project data: the tower in each plate's free cell
    for tag in ("Application", "OrcaSlicer", "BambuStudio:3mfVersion"):
        assert tag not in metadata and f'name="{tag}"' not in meshes
    assert not any(name.startswith("Metadata/") and name != "Metadata/model_settings.config" for name in names)


def test_every_object_is_on_exactly_one_plate_and_inside_its_bed():
    with zipfile.ZipFile(io.BytesIO(project())) as archive:
        settings = archive.read("Metadata/model_settings.config").decode()
        root = archive.read("3D/3dmodel.model").decode()
        meshes = archive.read("3D/Objects/" + placeholder.SAMPLER_MESHES).decode()
    plates = {int(re.search(r'key="plater_id" value="(\d+)"', plate).group(1)): re.findall(r'key="object_id" value="(\d+)"', plate)
              for plate in re.findall(r"<plate>.*?</plate>", settings, re.S)}
    assert sorted(plates) == [1, 2]
    placed = [oid for ids in plates.values() for oid in ids]
    declared = re.findall(r'<object id="(\d+)"><metadata key="name"', settings)
    assert sorted(placed) == sorted(declared) and len(placed) == len(set(placed)) == 13
    assert [len(plates[1]), len(plates[2])] == [8, 5]
    mesh_points = {}
    for mesh_id, body in re.findall(r'<object id="(\d+)"[^>]*><mesh>(.*?)</mesh>', meshes, re.S):
        mesh_points[mesh_id] = [(float(x), float(y)) for x, y in re.findall(r'x="([-\d.]+)" y="([-\d.]+)"', body)]
    parts = {oid: re.findall(r'objectid="(\d+)"', body) for oid, body in re.findall(r'<object id="(\d+)"[^>]*><components>(.*?)</components>', root, re.S)}
    items = {oid: (float(x), float(y)) for oid, x, y in re.findall(r'<item objectid="(\d+)"[^>]* transform="1 0 0 0 1 0 0 0 1 ([-\d.]+) ([-\d.]+) 0"', root)}
    for plate, ids in plates.items():
        offset = (plate - 1) * placeholder.plate_stride(sampler.BED_SIDE)
        for oid in ids:
            x, y = items[oid]
            for part in parts[oid]:
                for vx, vy in mesh_points[part]:
                    assert 0 < vx + x - offset < sampler.BED_SIDE and 0 < vy + y < sampler.BED_SIDE


def test_the_project_holds_every_draft_as_two_parts_on_its_plate():
    with zipfile.ZipFile(io.BytesIO(project())) as archive:
        names = archive.namelist()
        settings = archive.read("Metadata/model_settings.config").decode()
        root = archive.read("3D/3dmodel.model").decode()
    assert "Metadata/project_settings.config" not in names
    objects = re.findall(r'<object id="(\d+)"><metadata key="name" value="([^"]+)"/>', settings)
    assert [name for _id, name in objects] == [draft.name for draft in drafts()]
    parts = re.findall(r'<part id="\d+" subtype="normal_part"><metadata key="name" value="(\w+)"/><metadata key="extruder" value="(\d)"/>', settings)
    assert parts[:2] == [("Base", "1"), ("Art", "2")] and parts[-2:] == [("Base", "2"), ("Art", "1")]
    plates = re.findall(r"<plate>.*?</plate>", settings)
    assert len(plates) == 2
    on_plate = [set(re.findall(r'key="object_id" value="(\d+)"', plate)) for plate in plates]
    ids = dict((name, oid) for oid, name in objects)
    for draft in drafts():
        assert ids[draft.name] in on_plate[draft.plate - 1]
    items = re.findall(r'<item objectid="(\d+)"[^>]* transform="1 0 0 0 1 0 0 0 1 ([-\d.]+) ([-\d.]+) 0"', root)
    assert len(items) == 13
    for draft in drafts():
        x, y = next((float(x), float(y)) for oid, x, y in items if oid == ids[draft.name])
        assert x == pytest.approx(draft.position[0] + (draft.plate - 1) * placeholder.plate_stride(sampler.BED_SIDE))
        assert y == pytest.approx(draft.position[1])


def test_the_project_meshes_stand_on_the_bed_and_stack_at_the_base_height():
    with zipfile.ZipFile(io.BytesIO(project(list(drafts())[:1]))) as archive:
        meshes = archive.read("3D/Objects/" + placeholder.SAMPLER_MESHES).decode()
    heights = sorted({round(float(z), 3) for z in re.findall(r'z="([-\d.]+)"', meshes)})
    assert heights == [0.0, 0.8, 1.0]



def test_a_tiny_picture_in_a_tall_shape_does_not_break_the_hilbert_cells():
    tall = next(draft for draft in drafts() if draft.number == 5)
    tiny = GrayImage(24, 24, bytes(int(255 * x / 23) for _ in range(24) for x in range(24)))
    assert len(sampler.lines([tall], tiny, A.Machine())[0].points) > 2
