"""Packs the real toolpath for the tab, which draws it in the filaments' colors at any size."""
from __future__ import annotations

import base64
import sys
from array import array

from . import shapes
from .art import Art

POINT_UNITS_PER_MM = 100  # a 16-bit number then reaches 327 mm from the center
WIDTH_UNITS_PER_MM = 1000


def _encoded(kind: str, values) -> str:
    packed = array(kind, values)
    if sys.byteorder == "big":  # the page reads little-endian numbers
        packed.byteswap()
    return base64.b64encode(packed.tobytes()).decode("ascii")


def pack(art: Art) -> dict:
    """x, y pairs from the center in 1/100 mm and one width per segment in 1/1000 mm."""
    width, height = shapes.extents(art.params.outline)
    return {
        "shape": art.params.shape,
        "width": width,
        "height": height,
        "points": _encoded("h", (round(value * POINT_UNITS_PER_MM) for point in art.points for value in point)),
        "widths": _encoded("H", (round(width * WIDTH_UNITS_PER_MM) for width in art.widths)),
    }
