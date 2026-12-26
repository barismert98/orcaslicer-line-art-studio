"""Which plate of the project a model stands on.

OrcaSlicer tells which plate is selected and where each model stands, but not which plate that is. All plates share one
space: they fill rows from left to right, every next row lies in front of the one before it, and the rows are as long
as the square root of the number of plates, rounded up (PartPlateList, PartPlate.cpp).
"""
import math

from .placeholder import plate_stride


def plate_cell(position: tuple, bed: tuple) -> tuple:
    """The column and row of the plate under a position in mm; `bed` is (min x, min y, max x, max y)."""
    left, front, right, back = bed
    column = round((position[0] - (left + right) / 2) / plate_stride(right - left))
    row = round(((front + back) / 2 - position[1]) / plate_stride(back - front))
    return column, row


def is_on_plate(position: tuple, bed: tuple, plate: int, plate_count: int) -> bool:
    """Whether a position lies on or around the plate with this index, counted from 0."""
    columns = math.ceil(math.sqrt(max(plate_count, plate + 1)))
    row, column = divmod(plate, columns)
    return plate_cell(position, bed) == (column, row)
