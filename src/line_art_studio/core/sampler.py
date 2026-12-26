"""The standard sampler: every style, shape and tone setting as a small draft, made from one picture.

Each draft is its own object in one project of two X1C plates. The slicing step finds each object's
top-layer block by name and replaces it with that draft's line.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import job_marks, modes, shapes, stipple
from .art import Line, Machine, Params
from .image import GrayImage

SIDE = 60.0  # mm, the smallest art side the tab allows, so a plate holds many drafts
BED_SIDE = 256.0  # mm, an X1C plate
PLATE_COUNT = 2
BASE_SLOT, LINE_SLOT = 1, 2  # used when the tab's settings print in one filament
# Every draft starts from the tab's defaults for these, so the drafts differ from the reference
# draft (D03 hilbert) in one setting each, whatever the tab was showing.
STYLE_DEFAULTS = {
    "mode": "hilbert", "shape": "square", "width": SIDE, "height": SIDE, "spacing": Params.spacing,
    "contrast": Params.contrast, "gamma": Params.gamma, "auto_tone": Params.auto_tone, "invert": Params.invert,
    "art_layers": 1, "color_change": "none",
}
# OrcaSlicer 2.5.1 placed every object 2 mm lower in Y than its 3MF position (measured on the sliced top
# layer), so the positions below are written 2 mm higher than the bases' planned centers.
PLACEMENT_Y_SHIFT = 2.0
# Plate 1: eight squares on a 3 x 3 grid; the top left cell is left to the prime tower.
_COLUMNS = (54.0, 134.0, 214.0)
_ROWS = (48.0, 128.0, 208.0)


@dataclass(frozen=True)
class Draft:
    number: int
    label: str
    plate: int  # 1-based
    position: tuple  # mm on its own plate, as written into the project
    params: Params
    mark: str = job_marks.UNMARKED

    @property
    def name(self) -> str:
        """The object's name in the project, which the slicer writes into the G-code."""
        return job_marks.marked(f"D{self.number:02d} {self.label}", self.mark)


# number, label, plate, position, the settings that differ from STYLE_DEFAULTS
_STANDARD = (
    (1, "tsp", 1, (_COLUMNS[1], _ROWS[2]), {"mode": "tsp"}),
    (2, "waves", 1, (_COLUMNS[2], _ROWS[2]), {"mode": "waves"}),
    (3, "hilbert", 1, (_COLUMNS[0], _ROWS[1]), {}),
    (4, "circle", 2, (125.0, 185.0), {"shape": "circle"}),
    (5, "rectangle 60x80", 2, (50.0, 60.0), {"shape": "rectangle", "height": 80.0}),
    (6, "oval 60x80", 2, (125.0, 60.0), {"shape": "oval", "height": 80.0}),
    (7, "rounded rectangle 80x60", 2, (210.0, 60.0), {"shape": "rounded_rectangle", "width": 80.0, "height": 60.0}),
    (8, "hexagon 70", 2, (210.0, 185.0), {"shape": "hexagon", "width": 70.0}),
    (9, "spacing 2.0", 1, (_COLUMNS[1], _ROWS[1]), {"spacing": 2.0}),
    (10, "contrast 1.8", 1, (_COLUMNS[2], _ROWS[1]), {"contrast": 1.8}),
    (11, "gamma 0.6", 1, (_COLUMNS[0], _ROWS[0]), {"gamma": 0.6}),
    (12, "auto tone off", 1, (_COLUMNS[1], _ROWS[0]), {"auto_tone": False}),
    (13, "invert", 1, (_COLUMNS[2], _ROWS[0]), {"invert": True}),
)


def slots(template: Params) -> tuple:
    """(base slot, line slot): the tab's when it prints in two filaments, else the first two."""
    return (template.base_filament, template.art_filament) if template.two_filaments else (BASE_SLOT, LINE_SLOT)


def _draft_params(template: Params, settings: dict) -> Params:
    """The tab's printer values (nozzle, layer height, line width, speed, base layers) with the draft's style."""
    values = {**template.to_dict(), **STYLE_DEFAULTS, **settings}
    base, line = slots(template)
    # An inverted draft prints a light line on a dark base, so its base takes the line's filament.
    values["base_filament"], values["art_filament"] = (line, base) if values["invert"] else (base, line)
    values["height"] = shapes.resolved_height(values["shape"], values["width"], values["height"])
    return Params(**values)


def standard_drafts(template: Params, mark: str = job_marks.UNMARKED) -> list:
    return [
        Draft(number, label, plate, position, _draft_params(template, settings), mark)
        for number, label, plate, position, settings in _STANDARD
    ]


def lines(drafts: list, picture: GrayImage, machine: Machine, stop: stipple.Stop = stipple.never) -> list:
    """One Line per draft, each from the largest centered part of the picture at the draft's aspect."""
    made = []
    for draft in drafts:
        width, height = shapes.extents(draft.params.outline)
        made.append(modes.generate(draft.params, picture.center_crop(width / height), machine, stop))
    return made


def job_entries(drafts: list, made: list) -> list:
    """What pipeline.sampler_job_to_dict takes."""
    return [(draft.name, draft.params, line) for draft, line in zip(drafts, made)]


def objects(drafts: list) -> list:
    """What placeholder.sampler_3mf takes."""
    return [
        {
            "name": draft.name,
            "rim": draft.params.outline,
            "base_filament": draft.params.base_filament,
            "art_filament": draft.params.art_filament,
            "plate": draft.plate,
            "position": draft.position,
        }
        for draft in drafts
    ]
