"""Finds the top layer of a sliced base and replaces its object extrusions."""
from __future__ import annotations

import math
import re
from collections.abc import Iterator
from dataclasses import dataclass

from . import shapes
from .art import Machine
from .gcode import BAMBU_TAGS, COMMON_TAGS, START_MARK, Z_FEED

_LAYER_MARKS = ("; CHANGE_LAYER", ";LAYER_CHANGE")
_FEATURE_RE = re.compile(r"^(?:; FEATURE: |;TYPE:)(.+?)\s*$")
_NOT_OBJECT = {"custom", "prime tower", "wipe tower"}
_REGION_STOPS = ("; stop printing object", "EXCLUDE_OBJECT_END", "; filament end gcode", "; MACHINE_END_GCODE_START", "; EXECUTABLE_BLOCK_END")
_WORD_RE = re.compile(r"([A-Z])([-+]?[0-9]*\.?[0-9]+)")
_SIZE_TOLERANCE = 1.5
_OBJECT_MARKS = ("; printing object", "EXCLUDE_OBJECT_START")
_DIAGONAL_TOLERANCE = 2.5  # mm: wall centerlines round the corners off a little
# Bambu G-code wraps each object's moves on a layer in a numbered block, and names the object inside it:
# "; start printing object, unique label id: N", then the moves, "; stop printing object <name> id:K copy C",
# the slicer's own retraction and wipe, and "; stop printing object, unique label id: N".
_LABEL_START_RE = re.compile(r"^; start printing object, unique label id: (\d+)")
_LABEL_STOP = "; stop printing object, unique label id:"
_NAMED_RE = re.compile(r"^; (?:stop )?printing object (.+) id:\d+ copy \d+\s*$")
_NAMED_STOP = "; stop printing object "
_SKIP_GUARD = "M624"  # the printer's skip-object guard opens the block; it stays, so skipping an object still works
_COMMENT_START_RE = re.compile(r"^; printing object (?P<name>.+) (?P<copy>id:\d+ copy \d+)\s*$")
_EXCLUDE_START_RE = re.compile(r"^EXCLUDE_OBJECT_START NAME=(\S+)")
_EXCLUDE_STOP = "EXCLUDE_OBJECT_END"
_SKIP_START_RE = re.compile(r"^(?:EXCLUDE_OBJECT_START|M486 S\d)")


class NotPlaceholder(Exception):
    """This G-code is not the placeholder base of the saved job."""


@dataclass(frozen=True)
class _Span:
    """The lines of one named object on one layer: `first` is replaced, `end` is kept."""

    name: str
    label: str  # the slicer's own number for this copy of the object
    layer: int  # where the layer's announcement stands
    first: int
    end: int


@dataclass(frozen=True)
class ObjectBlock:
    """One named object's moves on one layer; `top` describes them as the single-base splice does."""

    name: str
    top: "TopLayer"
    debt_end: float  # how far the slicer has the filament retracted where the block ends


@dataclass(frozen=True)
class TopLayer:
    z: float
    height: float
    region_start: int
    region_end: int
    center: tuple
    size: tuple
    diagonal: float
    upper: tuple
    relative_e: bool
    tool: int
    debt_start: float
    e_end: float


def _words(line: str) -> dict:
    code = line.split(";", 1)[0]
    return {letter: float(value) for letter, value in _WORD_RE.findall(code)}


def _layer_values(lines: list, start: int) -> tuple:
    z = height = None
    for line in lines[start + 1 : start + 6]:
        if line.startswith(("; Z_HEIGHT:", ";Z:")):
            z = float(line.split(":", 1)[1])
        elif line.startswith(("; LAYER_HEIGHT:", ";HEIGHT:")):
            height = float(line.split(":", 1)[1])
    if z is None or height is None:
        raise NotPlaceholder("the top layer has no height information")
    return z, height


def _arc_points(x0: float, y0: float, words: dict, clockwise: bool) -> list:
    cx, cy = x0 + words.get("I", 0.0), y0 + words.get("J", 0.0)
    x1, y1 = words.get("X", x0), words.get("Y", y0)
    start = math.atan2(y0 - cy, x0 - cx)
    end = math.atan2(y1 - cy, x1 - cx)
    sweep = end - start
    if clockwise and sweep >= 0:
        sweep -= 2 * math.pi
    if not clockwise and sweep <= 0:
        sweep += 2 * math.pi
    radius = math.hypot(x0 - cx, y0 - cy)
    count = max(4, int(abs(sweep) / (math.pi / 32)))
    return [(cx + radius * math.cos(start + sweep * i / count), cy + radius * math.sin(start + sweep * i / count)) for i in range(1, count + 1)]


class _Extruder:
    """The extruder as the file drives it, one line at a time."""

    def __init__(self) -> None:
        self.relative = True
        self.tool = 0
        self.e_abs = 0.0  # the value the file's own counter holds
        self.position = self.high = 0.0  # filament position independent of G92
        self.x = self.y = 0.0

    @property
    def debt(self) -> float:
        """How far the filament is retracted now."""
        return self.high - self.position

    def step(self, line: str) -> list:
        """Follows one line; returns the points an extruding XY move passes through."""
        code = line.split(";", 1)[0].strip()
        if not code:
            return []
        head = code.split(None, 1)[0]
        points = []
        if head == "M82":
            self.relative = False
        elif head == "M83":
            self.relative = True
        elif head[0] == "T" and head[1:].isdigit() and int(head[1:]) < 64:  # T255, T1000 are not tools
            self.tool = int(head[1:])
        elif head == "G92":
            words = _words(code)
            if "E" in words:
                self.e_abs = words["E"]
        elif head in ("G0", "G1", "G2", "G3"):
            words = _words(code)
            nx, ny = words.get("X", self.x), words.get("Y", self.y)
            delta = 0.0
            if "E" in words:
                delta = words["E"] if self.relative else words["E"] - self.e_abs
                self.e_abs = self.e_abs + delta if self.relative else words["E"]
                self.position += delta
                self.high = max(self.high, self.position)
            if delta > 0 and ("X" in words or "Y" in words):
                points = _arc_points(self.x, self.y, words, head == "G2") if head in ("G2", "G3") else [(nx, ny)]
                if head == "G1":
                    points.append((self.x, self.y))
            self.x, self.y = nx, ny
        return points


class _Bounds:
    """Extents of extruded points, along both axes and both diagonals, for the base check."""

    def __init__(self) -> None:
        self.minx = self.miny = self.min_sum = self.min_diff = math.inf
        self.maxx = self.maxy = self.max_sum = self.max_diff = -math.inf

    @property
    def empty(self) -> bool:
        return self.minx is math.inf

    def add(self, points: list) -> None:
        for px, py in points:
            self.minx, self.maxx = min(self.minx, px), max(self.maxx, px)
            self.miny, self.maxy = min(self.miny, py), max(self.maxy, py)
            self.min_sum, self.max_sum = min(self.min_sum, px + py), max(self.max_sum, px + py)
            self.min_diff, self.max_diff = min(self.min_diff, px - py), max(self.max_diff, px - py)

    def top_layer(self, **values) -> "TopLayer":
        return TopLayer(
            center=((self.minx + self.maxx) / 2, (self.miny + self.maxy) / 2),
            size=(self.maxx - self.minx, self.maxy - self.miny),
            diagonal=max(self.max_sum - self.min_sum, self.max_diff - self.min_diff) / math.sqrt(2),
            **values,
        )


def _first_object_feature(lines: list, layer: int) -> int | None:
    for i in range(layer + 1, len(lines)):
        match = _FEATURE_RE.match(lines[i])
        if match and match.group(1).strip().lower() not in _NOT_OBJECT:
            return i
    return None


def _marker_lines(lines: list, mark: int) -> list:
    """The comment lines that announce a layer, kept so an art layer still counts as one."""
    end = mark
    while lines[end].startswith(";"):
        end += 1
    return lines[mark:end]


def locate(lines: list, count: int = 1) -> TopLayer:
    """Walks the file once, tracking E state, and describes the top `count` layers as one region."""
    marks = [i for i, l in enumerate(lines) if l.startswith(_LAYER_MARKS)]
    if not marks:
        raise NotPlaceholder("no layer markers found")
    if len(marks) <= count:
        raise NotPlaceholder(f"the print has too few layers for {count} art layers")
    chosen = marks[-count:]
    z, height = _layer_values(lines, chosen[0])
    upper = []
    for mark in chosen[1:]:
        upper_z, upper_height = _layer_values(lines, mark)
        if abs(upper_height - height) > 0.001:
            raise NotPlaceholder("the art layers do not share one layer height")
        upper.append((upper_z, _marker_lines(lines, mark)))

    region_start = _first_object_feature(lines, chosen[0])
    top_start = _first_object_feature(lines, chosen[-1])
    region_end = None
    if top_start is not None:
        for i in range(top_start + 1, len(lines)):
            match = _FEATURE_RE.match(lines[i])
            if lines[i].startswith(_REGION_STOPS) or (match and match.group(1).strip().lower() in _NOT_OBJECT):
                region_end = i
                break
    if region_start is None or region_end is None:
        raise NotPlaceholder("the top layer has no object extrusions")

    walker = _Extruder()
    bounds = _Bounds()
    debt_start = 0.0
    e_end = 0.0

    for i, line in enumerate(lines):
        if i == region_start:
            debt_start = walker.debt
        if i == region_end:
            e_end = walker.e_abs
            break
        points = walker.step(line)
        if i > top_start:
            bounds.add(points)

    if bounds.empty:
        raise NotPlaceholder("the top layer has no extrusion moves")
    return bounds.top_layer(
        z=z,
        height=height,
        region_start=region_start,
        region_end=region_end,
        upper=tuple(upper),
        relative_e=walker.relative,
        tool=walker.tool,
        debt_start=max(0.0, debt_start),
        e_end=e_end,
    )


def object_names(lines: list) -> set:
    """Every object the print names, on any layer."""
    names = set()
    for line in lines:
        match = _NAMED_RE.match(line)
        if match:
            names.add(match.group(1))
    return names


def _openings(lines: list, start: int, pattern: re.Pattern) -> Iterator[tuple]:
    """(line, its layer's change mark, match) for every line from `start` on that opens an object's block."""
    layer = None
    for i in range(start, len(lines)):
        if lines[i].startswith(_LAYER_MARKS):
            layer = i
        opening = pattern.match(lines[i])
        if opening and layer is not None:
            yield i, layer, opening


def _numbered_spans(lines: list, start: int) -> list:
    """Blocks as a Bambu printer gets them: a numbered label, with the object's name in a comment."""
    spans = []
    for i, layer, label in _openings(lines, start, _LABEL_START_RE):
        first = i + 1
        if first < len(lines) and lines[first].startswith(_SKIP_GUARD):
            first += 1
        for end in range(first, len(lines)):
            if lines[end].startswith(_LABEL_STOP):
                break  # a block without its object's name is not one this step can match
            match = _NAMED_RE.match(lines[end])
            if lines[end].startswith(_NAMED_STOP) and match:
                spans.append(_Span(match.group(1), label.group(1), layer, first, end))
                break
    return spans


def _commented_spans(lines: list, start: int) -> list:
    """Blocks as any other printer gets them with Label objects on: between two comments with the object's name.

    The printer's own skip-object command, where there is one, comes after the first comment and stays."""
    spans = []
    for i, layer, name in _openings(lines, start, _COMMENT_START_RE):
        first = i + 1
        for end in range(first, len(lines)):
            if _SKIP_START_RE.match(lines[end]):
                first = end + 1
            elif lines[end].startswith(_NAMED_STOP):
                spans.append(_Span(name.group("name"), name.group("copy"), layer, first, end))
                break
    return spans


def _excluded_spans(lines: list, start: int) -> list:
    """Blocks as Klipper gets them with Exclude objects on and Label objects off."""
    spans = []
    for i, layer, name in _openings(lines, start, _EXCLUDE_START_RE):
        end = next((end for end in range(i + 1, len(lines)) if lines[end].startswith(_EXCLUDE_STOP)), None)
        if end is not None:
            spans.append(_Span(name.group(1), name.group(1), layer, i + 1, end))
    return spans


def _named_spans(lines: list, start: int = 0) -> list:
    """Every named object block from `start` on, in file order, whichever way this print labels its objects."""
    return _numbered_spans(lines, start) or _commented_spans(lines, start) or _excluded_spans(lines, start)


def _measure(lines: list, spans: list) -> list:
    """Walks the file once and describes the moves of each span, given in file order; None where one extrudes nothing."""
    walker = _Extruder()
    blocks = []
    cursor = 0
    for span in spans:
        name, first, end = span.name, span.first, span.end
        z, height = _layer_values(lines, span.layer)
        for line in lines[cursor:first]:
            walker.step(line)
        debt_start, tool, relative = walker.debt, walker.tool, walker.relative
        bounds = _Bounds()
        for line in lines[first:end]:
            bounds.add(walker.step(line))
        cursor = end
        if bounds.empty:
            blocks.append(None)
            continue
        if walker.tool != tool or walker.relative != relative:
            raise NotPlaceholder(f"{name} changes filament or extrusion mode inside one layer")
        top = bounds.top_layer(
            z=z, height=height, region_start=first, region_end=end, upper=(), relative_e=relative,
            tool=tool, debt_start=max(0.0, debt_start), e_end=walker.e_abs,
        )
        blocks.append(ObjectBlock(name, top, max(0.0, walker.debt)))
    return blocks


def object_blocks(lines: list) -> list:
    """The named object blocks of the print's last layer, each measured on its own, in file order."""
    marks = [i for i, l in enumerate(lines) if l.startswith(_LAYER_MARKS)]
    if not marks:
        return []
    return [block for block in _measure(lines, _named_spans(lines, marks[-1])) if block]


def shares_the_plate(lines: list, name: str) -> bool:
    """Whether `name` prints beside other objects, or copies of itself, in named blocks that can be told apart."""
    spans = _named_spans(lines)
    return any(name in span.name for span in spans) and len({span.label for span in spans}) > 1


def own_layers(lines: list, name: str, count: int) -> list:
    """For every copy of the object `name`: its own last `count` layers, lowest first.

    Other objects may be taller, so these need not be the last layers of the print."""
    copies = {}
    for span in _named_spans(lines):
        if name in span.name:
            copies.setdefault(span.label, []).append(span)
    chosen = []
    for spans in copies.values():
        if len(spans) <= count:
            raise NotPlaceholder(f"the base has too few layers for {count} art layers")
        if len({span.layer for span in spans}) < len(spans):
            raise NotPlaceholder("the base is printed in more than one go on a layer")
        chosen += spans[-count:]
    chosen.sort(key=lambda span: span.first)
    layers = {label: [] for label in copies}
    for span, block in zip(chosen, _measure(lines, chosen)):
        if block is None:
            raise NotPlaceholder("the top layer has no extrusion moves")
        layers[span.label].append(block)
    for blocks in layers.values():
        if any(abs(block.top.height - blocks[0].top.height) > 0.001 for block in blocks):
            raise NotPlaceholder("the art layers do not share one layer height")
    return list(layers.values())


def is_done(text: str) -> bool:
    return START_MARK in text


def object_lines(lines: list) -> list:
    """The lines that name the printed objects."""
    return [line for line in lines if line.startswith(_OBJECT_MARKS)]


def check_own_object(lines: list, name: str) -> None:
    """Other plugins of this family can be selected too, and may use a base of the same size."""
    if not any(name in line for line in object_lines(lines)):
        raise NotPlaceholder(f"no object named {name} in this print")


def check_base(top: TopLayer, rim: list) -> None:
    """Confirms the size and the shape of the base, so the line never hangs past its edge."""
    width, height = shapes.extents(rim)
    if abs(top.size[0] - width) > _SIZE_TOLERANCE or abs(top.size[1] - height) > _SIZE_TOLERANCE:
        raise NotPlaceholder(f"top layer is {top.size[0]:.1f} x {top.size[1]:.1f} mm, expected {width:.1f} x {height:.1f} mm")
    if abs(top.diagonal - shapes.width_at_45(rim)) > _DIAGONAL_TOLERANCE:
        raise NotPlaceholder(f"the top layer does not have the shape of the expected {width:.1f} x {height:.1f} mm base")


def check_bed(top: TopLayer, extents: tuple, machine: Machine) -> None:
    half_x, half_y = extents[0] / 2, extents[1] / 2
    cx, cy = top.center
    minx, miny, maxx, maxy = machine.bed
    if cx - half_x < minx or cy - half_y < miny or cx + half_x > maxx or cy + half_y > maxy:
        raise ValueError("The base reaches outside the printable area.")


def standing_tags(lines: list, end: int) -> list:
    """The feature and width the slicer last announced before `end`. It repeats neither until they change,
    so its preview would otherwise show the moves after the art with the art's own."""
    standing = []
    for prefixes in zip((BAMBU_TAGS.feature, BAMBU_TAGS.width), (COMMON_TAGS.feature, COMMON_TAGS.width)):
        last = next((lines[i] for i in range(end - 1, -1, -1) if lines[i].startswith(prefixes)), None)
        if last is not None:
            standing.append(last)
    return standing


def replace(lines: list, top: TopLayer, block: list) -> list:
    return lines[: top.region_start] + block + standing_tags(lines, top.region_end) + lines[top.region_end :]


def _unlowered_extrusion(lines: list, start: int) -> int | None:
    """The first line from `start` that pushes filament before any move sets the nozzle's height."""
    for i in range(start, len(lines)):
        code = lines[i].split(";", 1)[0].strip()
        if not code.startswith(("G0", "G1", "G2", "G3")):
            continue
        words = _words(code)
        if "Z" in words:
            return None
        if words.get("E", 0.0) > 0:
            return i
    return None


def replace_blocks(lines: list, blocks: list) -> list:
    """Puts each art block in place of its object's own, given as (TopLayer, art lines).

    An art block ends with the nozzle raised. A preset without a lift moves on to the next object without setting
    the height, so the nozzle is lowered there: over the next object, where it cannot mark the picture."""
    lines = list(lines)
    for top, block in sorted(blocks, key=lambda item: item[0].region_start, reverse=True):
        after = _unlowered_extrusion(lines, top.region_end)
        if after is not None:
            lines.insert(after, f"G1 Z{top.z:g} F{Z_FEED}")
        # Back to front, so earlier positions stay valid.
        lines[top.region_start : top.region_end] = block + standing_tags(lines, top.region_end)
    return lines
