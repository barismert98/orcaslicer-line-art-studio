"""From a saved job and a sliced file to the edited file."""
from __future__ import annotations

from dataclasses import dataclass, replace as dc_replace

from . import art as art_module
from . import gcode, placeholder, shapes, splice


@dataclass(frozen=True)
class Outcome:
    text: str
    changed: bool
    message: str


JOB_VERSION = 1
SAMPLER_KIND = "sampler"  # a sampler job holds many drafts; a single job keeps its version 1 format
SAMPLER_ART_LAYERS = 1  # a draft's line is its object's top layer alone


def job_to_dict(params: art_module.Params, line: art_module.Line) -> dict:
    return {
        "version": JOB_VERSION,
        "mode": params.mode,
        "params": params.to_dict(),
        "points": [round(value, 3) for point in line.points for value in point],
        "widths": [round(width, 3) for width in line.widths],
    }


def job_from_dict(data: dict) -> tuple:
    if "points" not in data:
        raise art_module.ArtError("The saved job is from an older version. Press the save button again, then slice.")
    flat = data["points"]
    return art_module.Params.from_dict(data["params"]), art_module.Line(list(zip(flat[::2], flat[1::2])), data["widths"])


def sampler_job_to_dict(entries: list) -> dict:
    """`entries` holds (object name, Params, Line) per draft."""
    return {
        "version": JOB_VERSION,
        "kind": SAMPLER_KIND,
        "drafts": [{"name": name, **job_to_dict(params, line)} for name, params, line in entries],
    }


def is_sampler(job: dict) -> bool:
    return job.get("kind") == SAMPLER_KIND


def drafts_from_job(job: dict) -> list:
    """(object name, Params, Line) per draft."""
    drafts = []
    for entry in job["drafts"]:
        params, line = job_from_dict(entry)
        if params.art_layers != SAMPLER_ART_LAYERS:
            raise art_module.ArtError(f"{entry['name']}: a sampler draft prints one line layer. Save the sampler again.")
        drafts.append((entry["name"], params, line))
    return drafts


def _machine_for(top: splice.TopLayer, get_config) -> art_module.Machine:
    return dc_replace(art_module.machine_from_config(get_config, top.tool), relative_e=top.relative_e)


def _check_slice(params: art_module.Params, top: splice.TopLayer, machine: art_module.Machine) -> None:
    """What the slice must agree on with the job beyond the base itself."""
    if params.layer_height and abs(params.layer_height - top.height) > 0.005:
        raise art_module.ArtError(
            f"The job uses a {params.layer_height:g} mm layer height but this slice uses {top.height:g} mm. "
            "Change the process preset's layer height, or the job's, and slice again."
        )
    if params.two_filaments and top.tool + 1 != params.art_filament:
        raise art_module.ArtError(
            f"The art layers use filament {top.tool + 1}, but the job asks for filament {params.art_filament}. "
            "Delete the base from the plate, press the save button again, and slice."
        )
    if params.nozzle and abs(params.nozzle - machine.nozzle) > 0.001:
        raise art_module.ArtError(
            f"The job is for a {params.nozzle:g} mm nozzle but the printer preset uses {machine.nozzle:g} mm."
        )
    splice.check_bed(top, shapes.extents(params.outline), machine)


def _sampler_block(name: str, params: art_module.Params, line: art_module.Line, block: splice.ObjectBlock, tags: gcode.PreviewTags, get_config) -> tuple:
    """The checked art for one draft and the G-code that replaces its object's top-layer block."""
    top = block.top
    try:
        splice.check_base(top, params.outline)
    except splice.NotPlaceholder as reason:
        raise art_module.ArtError(
            f"{name} is on the plate but does not match its draft: {reason}. "
            "Open the sampler project saved with this job again, or save the sampler again."
        ) from None
    machine = _machine_for(top, get_config)
    try:
        _check_slice(params, top, machine)
    except ValueError as error:
        raise art_module.ArtError(f"{name}: {error}") from None
    art = art_module.build(params, line, machine, top.height)
    emitted = gcode.emit(
        art, top.center[0], top.center[1], top.z, top.relative_e,
        debt_before=top.debt_start, e_after=top.e_end, debt_after=block.debt_end, tags=tags,
    )
    return art, emitted


def _process_sampler(text: str, job: dict, get_config) -> Outcome:
    drafts = drafts_from_job(job)
    lines = text.split("\n")
    present = splice.object_names(lines)
    wanted = [draft for draft in drafts if draft[0] in present]
    if not wanted:
        return Outcome(text, False, "None of the sampler's drafts are in this print; G-code left as it is.")
    try:
        blocks = {block.name: block for block in splice.object_blocks(lines)}
    except splice.NotPlaceholder as reason:
        raise art_module.ArtError(f"The sampler plate cannot be read: {reason}.") from None
    tags = gcode.tags_in(lines)
    replacements = []
    for name, params, line in wanted:
        if name not in blocks:
            raise art_module.ArtError(
                f"{name} is on the plate but not on the print's top layer, so its base is not the draft's height. "
                "Open the sampler project saved with this job again, or save the sampler again."
            )
        replacements.append((blocks[name].top, *_sampler_block(name, params, line, blocks[name], tags, get_config)))
    lines = splice.replace_blocks(lines, [(top, emitted) for top, _art, emitted in replacements])
    length = sum(art.stats()["length_mm"] for _top, art, _emitted in replacements)
    seconds = sum(art.stats()["time_s"] for _top, art, _emitted in replacements)
    message = (
        f"Replaced {len(replacements)} of the sampler's {len(drafts)} drafts on this plate with "
        f"{length / 1000:.1f} m of line, {seconds / 60:.0f} min."
    )
    return Outcome("\n".join(lines), True, message)


def _changes_by_pause(params: art_module.Params) -> bool:
    return params.color_change == "pause" and not params.two_filaments


def _replaced(art: art_module.Art, z: float) -> str:
    stats = art.stats()
    return (
        f"Drew a {stats['length_mm'] / 1000:.1f} m line on top of the base, from {z:g} mm up. "
        f"It takes about {max(1, round(stats['time_s'] / 60))} min of the print."
    )


def _process_beside_others(lines: list, params: art_module.Params, line: art_module.Line, get_config) -> Outcome:
    """The base prints with other models, or in several copies: each of its layers is a block of its own there."""
    copies = splice.own_layers(lines, placeholder.BASE_NAME, params.art_layers)
    for blocks in copies:
        for block in blocks:
            splice.check_base(block.top, params.outline)
    if _changes_by_pause(params):
        raise art_module.ArtError(
            "The line changes color by a pause, and other models are on the plate: they would go on in the line's color. "
            "Print the base alone, or give the line its own filament."
        )
    tags = gcode.tags_in(lines)
    replacements = []
    for blocks in copies:
        for index, block in enumerate(blocks):
            top = block.top
            machine = _machine_for(top, get_config)
            _check_slice(params, top, machine)
            art = art_module.build(params, line, machine, top.height)
            if index % 2:  # each layer retraces the one below it, as it does when the base prints alone
                art = dc_replace(art, points=art.points[::-1], widths=art.widths[::-1])
            replacements.append((top, gcode.emit(
                art, top.center[0], top.center[1], top.z, top.relative_e,
                debt_before=top.debt_start, e_after=top.e_end, debt_after=block.debt_end, tags=tags,
            )))
    message = _replaced(art, copies[0][0].top.z)
    if len(copies) > 1:
        message += f" {len(copies)} copies."
    return Outcome("\n".join(splice.replace_blocks(lines, replacements)), True, message)


def process(text: str, job: dict | None, get_config) -> Outcome:
    """Raises ArtError or ValueError when the base matches but the art cannot be built."""
    if job is None:
        return Outcome(text, False, "No Line Art Studio base with a saved drawing in this print; G-code left as it is.")
    if splice.is_done(text):
        return Outcome(text, False, "Already processed.")
    if is_sampler(job):
        return _process_sampler(text, job, get_config)
    params, line = job_from_dict(job)
    lines = text.split("\n")
    try:
        splice.check_own_object(lines, placeholder.BASE_NAME)
        if splice.shares_the_plate(lines, placeholder.BASE_NAME):
            return _process_beside_others(lines, params, line, get_config)
        top = splice.locate(lines, params.art_layers)
        splice.check_base(top, params.outline)
    except splice.NotPlaceholder as reason:
        return Outcome(text, False, f"Not the Line Art Studio base: {reason}. G-code left as it is.")

    machine = _machine_for(top, get_config)
    _check_slice(params, top, machine)
    art = art_module.build(params, line, machine, top.height)
    block = gcode.emit(
        art,
        top.center[0],
        top.center[1],
        top.z,
        top.relative_e,
        debt_before=top.debt_start,
        e_after=top.e_end,
        pause=_changes_by_pause(params),
        upper_layers=top.upper,
        tags=gcode.tags_in(lines),
    )
    return Outcome("\n".join(splice.replace(lines, top, block)), True, _replaced(art, top.z))
