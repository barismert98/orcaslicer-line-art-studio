"""Joins points into one line that never crosses itself and never runs into its own width."""
from __future__ import annotations

import math

from .stipple import Stop, nearest, never

NEIGHBORS = 8
LONGEST_MOVE = 3  # cities moved together to another place in the tour
SMALLEST_GAIN = 1e-9  # mm
CLEAN_ROUNDS = 40
STEP_SAMPLES = 2000  # segments read to learn how long a typical one is
SMALLEST_CELL = 0.1  # mm
OWN_STRETCH = 2.0  # line widths along the line within which it may touch itself: a tight turn, not a second strand
CURVE_ERROR = 0.04  # mm between a rounded corner and the short segments that draw it
MOST_CURVE_STEPS = 12
SOFTEN_ROUNDS = 8
_HILBERT_CELLS = 65536


class TourError(ValueError):
    """The line could not be made clean."""


def _hilbert_index(x: int, y: int) -> int:
    index = 0
    step = _HILBERT_CELLS // 2
    while step > 0:
        rx = 1 if x & step else 0
        ry = 1 if y & step else 0
        index += step * step * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x, y = _HILBERT_CELLS - 1 - x, _HILBERT_CELLS - 1 - y
            x, y = y, x
        step //= 2
    return index


def _short_tour(points: list, side: float, stop: Stop) -> list:
    """A closed tour from a Hilbert ordering, improved until no swap of two edges and no move of a few cities helps."""
    count = len(points)
    top = _HILBERT_CELLS - 1
    tour = sorted(range(count), key=lambda i: _hilbert_index(int(points[i][0] / side * top), int(points[i][1] / side * top)))
    place = [0] * count
    for position, city in enumerate(tour):
        place[city] = position
    nearby = nearest(points, side, NEIGHBORS)
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]

    def dist(a: int, b: int) -> float:
        return math.hypot(xs[a] - xs[b], ys[a] - ys[b])

    def reverse(i: int, j: int) -> None:
        inner = (j - i + 1) % count
        if inner * 2 > count:
            i, j = (j + 1) % count, (i - 1) % count
            inner = count - inner
        for _ in range(inner // 2):
            a, b = tour[i], tour[j]
            tour[i], tour[j] = b, a
            place[b], place[a] = i, j
            i = (i + 1) % count
            j = (j - 1) % count

    def swap(a: int, b: int, c: int, d: int) -> None:
        """Replaces the edges a-b and c-d with a-c and b-d; b follows a the way d follows c."""
        if tour[(place[a] + 1) % count] == b:
            reverse(place[b], place[c])
        else:
            reverse(place[c], place[b])

    queue = list(tour)
    queued = [True] * count

    def wake(cities: tuple) -> None:
        for city in cities:
            if not queued[city]:
                queued[city] = True
                queue.append(city)

    def swap_edges(a: int) -> bool:
        for step in (1, -1):
            b = tour[(place[a] + step) % count]
            ab = dist(a, b)
            for c in nearby[a]:
                ac = dist(a, c)
                if ac >= ab:
                    break
                d = tour[(place[c] + step) % count]
                if c != b and d != a and ab + dist(c, d) - ac - dist(b, d) > SMALLEST_GAIN:
                    swap(a, b, c, d)
                    wake((b, c, d))
                    return True
        return False

    def move_stretch(first: int) -> bool:
        """Takes `first` and up to two cities after it, in either direction, to a better place in the tour."""
        for step in (1, -1):
            before = tour[(place[first] - step) % count]
            stretch = [first]
            for length in range(LONGEST_MOVE):
                if length:
                    stretch.append(tour[(place[first] + length * step) % count])
                last = stretch[-1]
                after = tour[(place[last] + step) % count]
                saved = dist(before, first) + dist(last, after) - dist(before, after)
                for c in nearby[first]:
                    joined = dist(first, c)
                    if joined >= saved:
                        break
                    if c in stretch:
                        continue
                    for side_step in (step, -step):
                        d = tour[(place[c] + side_step) % count]
                        if d in stretch or saved - joined + dist(c, d) - dist(last, d) <= SMALLEST_GAIN:
                            continue
                        start, end = (c, d) if side_step == step else (d, c)
                        swap(before, first, start, end)
                        if start != after:
                            swap(before, start, after, last)
                        if side_step == step:  # `first` has to meet `start`, so the stretch turns around
                            swap(start, last, first, end)
                        wake((before, after, last, c, d))
                        return True
        return False

    done = 0
    while queue:
        done += 1
        if done % 2048 == 0:
            stop()
        a = queue.pop()
        queued[a] = False
        while swap_edges(a) or move_stretch(a):
            pass
    return tour


def _open_at_longest_edge(points: list, tour: list) -> list:
    count = len(tour)
    longest = max(range(count), key=lambda i: math.dist(points[tour[i]], points[tour[(i + 1) % count]]))
    return [points[i] for i in tour[longest + 1 :] + tour[: longest + 1]]


def _cells_of_segments(path: list, cell: float, reach: float) -> dict:
    """For each square cell, the segments that may pass within `reach` of a place in it."""
    cells: dict = {}
    ax, ay = path[0]
    for index in range(len(path) - 1):
        bx, by = path[index + 1]
        low_x, high_x = (ax, bx) if ax < bx else (bx, ax)
        low_y, high_y = (ay, by) if ay < by else (by, ay)
        rows = range(int((low_y - reach) // cell), int((high_y + reach) // cell) + 1)
        for i in range(int((low_x - reach) // cell), int((high_x + reach) // cell) + 1):
            for j in rows:
                members = cells.get((i, j))
                if members is None:
                    cells[i, j] = [index]
                else:
                    members.append(index)
        ax, ay = bx, by
    return cells


def _typical_step(path: list) -> float:
    steps = sorted(math.dist(path[i], path[i + 1]) for i in range(0, len(path) - 1, max(1, len(path) // STEP_SAMPLES)))
    return steps[len(steps) // 2]


def _orient(p, q, r) -> float:
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def _crosses(a, b, c, d) -> bool:
    return _orient(a, b, c) * _orient(a, b, d) < 0 and _orient(c, d, a) * _orient(c, d, b) < 0


def crossings(path: list) -> list:
    """Every (s, t) where segment s crosses segment t, s < t, sorted."""
    if len(path) < 4:
        return []
    boxes = [
        (ax, bx, ay, by) if ax < bx and ay < by else (min(ax, bx), max(ax, bx), min(ay, by), max(ay, by))
        for (ax, ay), (bx, by) in zip(path, path[1:])
    ]
    found = set()
    for members in _cells_of_segments(path, max(_typical_step(path), SMALLEST_CELL), 0.0).values():
        for order, s in enumerate(members):
            left, right, top, bottom = boxes[s]
            for t in members[order + 1 :]:
                other = boxes[t]
                if t - s < 2 or other[0] > right or other[1] < left or other[2] > bottom or other[3] < top:
                    continue
                if _crosses(path[s], path[s + 1], path[t], path[t + 1]):
                    found.add((s, t))
    return sorted(found)


def _near_strands(path: list, width: float) -> list:
    """(point, segment) pairs where a point sits closer than a line width to another strand; one pair a point."""
    if len(path) < 4:
        return []
    cell = max(_typical_step(path), width)
    cells = _cells_of_segments(path, cell, width)
    limit = width * width
    own = OWN_STRETCH * width
    travelled = [0.0]
    for a, b in zip(path, path[1:]):
        travelled.append(travelled[-1] + math.dist(a, b))
    found = []
    for index, (x, y) in enumerate(path):
        for s in cells.get((int(x // cell), int(y // cell)), ()):
            if -3 < s - index < 2:  # the point's own segments and the ones next to them
                continue
            ax, ay = path[s]
            bx, by = path[s + 1]
            dx, dy = bx - ax, by - ay
            px, py = x - ax, y - ay
            length = dx * dx + dy * dy
            along = px * dx + py * dy
            if along >= length:
                px, py = x - bx, y - by
            elif along > 0.0:
                along /= length
                px -= along * dx
                py -= along * dy
            if px * px + py * py < limit:
                between = travelled[s] - travelled[index] if s > index else travelled[index] - travelled[s + 1]
                if between > own:
                    found.append((index, s))
                    break
    return found


def crowded(path: list, width: float) -> set:
    """Indices of points that sit closer than a line width to a strand they do not belong to."""
    return {index for index, _ in _near_strands(path, width)}


def clean(path: list, width: float, stop: Stop = never) -> list:
    """Uncrosses the line, then removes points that would put two strands on top of each other."""
    path = list(path)
    for _ in range(CLEAN_ROUNDS):
        stop()
        crossed = crossings(path)
        if crossed:
            end = -1
            for s, t in crossed:
                if s > end:  # reversals over separate stretches do not disturb each other
                    path[s + 1 : t + 1] = path[s + 1 : t + 1][::-1]
                    end = t
            continue
        close = crowded(path, width)
        if not close:
            return path
        path = [p for i, p in enumerate(path) if i not in close]
        if len(path) < 2:
            break
    raise TourError("The line could not be cleaned up. Change the size or the detail spacing slightly.")


def _rounded(path: list, corner: int, share: float) -> list:
    """The corner as a curve that takes up `share` of both its sides; at one half the next curve follows on."""
    (ax, ay), (px, py), (bx, by) = path[corner - 1 : corner + 2]
    sx, sy = px + (ax - px) * share, py + (ay - py) * share
    ex, ey = px + (bx - px) * share, py + (by - py) * share
    bend = math.hypot(sx - 2 * px + ex, sy - 2 * py + ey)
    steps = min(MOST_CURVE_STEPS, math.ceil(math.sqrt(bend / (4 * CURVE_ERROR))))
    points = [(sx, sy)]
    for step in range(1, steps):
        t = step / steps
        u = 1 - t
        points.append((u * u * sx + 2 * u * t * px + t * t * ex, u * u * sy + 2 * u * t * py + t * t * ey))
    if share < 0.5:
        points.append((ex, ey))
    return points


def soften(path: list, width: float, stop: Stop = never, share: float = 0.5) -> list:
    """Turns corners into curves over `share` of their sides, and keeps the sharp corner wherever a curve would meet another strand."""
    if len(path) < 3:
        return path
    corners = range(1, len(path) - 1)
    pieces = [path[:1], *(_rounded(path, corner, share) for corner in corners), path[-1:]]
    curved = [False, *(True for _ in corners), False]
    for _ in range(SOFTEN_ROUNDS):
        stop()
        smooth = [point for piece in pieces for point in piece]
        met = _near_strands(smooth, width) or crossings(smooth)
        if not met:
            return smooth
        owner = [index for index, piece in enumerate(pieces) for _ in piece]
        for pair in met:
            for place in pair:
                for corner in (owner[place], owner[min(place + 1, len(owner) - 1)]):
                    if curved[corner]:
                        curved[corner] = False
                        pieces[corner] = [path[corner]]
    return path


def route(points: list, side: float, width: float, stop: Stop = never) -> list:
    """One open line through the points; they are in 0..side on both axes."""
    if len(points) < 4:
        return list(points)
    path = _open_at_longest_edge(points, _short_tour(points, side, stop))
    return soften(clean(path, width, stop), width, stop)
