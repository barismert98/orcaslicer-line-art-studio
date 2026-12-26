"""Small drawings of the user's own photo in every style, so a style is chosen by eye."""
from __future__ import annotations

from dataclasses import replace

from . import modes
from .art import MIN_SIZE, Art, Machine, Params, build
from .image import GrayImage
from .shapes import resolved_height
from .stipple import Stop

MODES = tuple(modes.GENERATORS)
SHORTER_SIDE = 70.0  # a face still reads at this size, and the three drawings take a few seconds together
SPACING = 1.3
LINE_WIDTH_PER_NOZZLE = 1.05


def _size(params: Params) -> tuple:
    """The frame's own proportions, with its shorter side at the size of a tile."""
    height = resolved_height(params.shape, params.width, params.height)
    scale = max(SHORTER_SIDE, MIN_SIZE) / min(params.width, height)
    return params.width * scale, height * scale


def tile_params(params: Params, mode: str, machine: Machine) -> Params:
    """The tab's settings, changed only as far as a small drawing in another style needs."""
    width, height = _size(params)
    return replace(
        params, mode=mode, width=width, height=height, art_layers=1, spacing=SPACING,
        line_width=round(machine.nozzle * LINE_WIDTH_PER_NOZZLE, 2),
    )


def draw(params: Params, mode: str, image: GrayImage, machine: Machine, layer_height: float, stop: Stop) -> Art:
    """`stop` raises `stipple.Canceled` once the drawing is no longer wanted."""
    stop()
    tile = tile_params(params, mode, machine)
    return build(tile, modes.generate(tile, image, machine, stop), machine, layer_height)
