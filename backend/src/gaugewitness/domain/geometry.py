"""Turns seven points on a dial into a reading.

The reader model marks the pivot, the needle tip and five places on the scale: 0, 1/4, 1/2, 3/4 and the end.
A camera that looks from the side squeezes the dial, so equal steps on the scale are no longer equal angles in
the picture. The five places show how much, all the way round. The reading is found between the two nearest
ones, and the camera does not have to be measured.

There is no NumPy here on purpose. The website runs the same steps in TypeScript, and shared test vectors
check that both give the same numbers.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise

Point = tuple[float, float]

SCALE_STEPS = 4
_TURN = 2 * math.pi


class UnreadableDialError(ValueError):
    """The points do not describe a dial, for example because the scale runs backwards."""


@dataclass(frozen=True, slots=True)
class DialPoints:
    """Points in picture coordinates: x to the right, y down. The unit does not matter."""

    pivot: Point
    tip: Point
    scale: tuple[Point, Point, Point, Point, Point]


def _angle(pivot: Point, point: Point) -> float:
    return math.atan2(point[1] - pivot[1], point[0] - pivot[0])


def read_dial(points: DialPoints) -> float:
    """Where the needle is on the scale: 0 at the start, 1 at the end. A little outside is possible."""
    angles = [_angle(points.pivot, point) for point in points.scale]
    at = [0.0]
    for before, after in pairwise(angles):
        step = (after - before) % _TURN
        if not 0.02 < step < math.pi:
            raise UnreadableDialError("the scale points are not in order around the pivot")
        at.append(at[-1] + step)
    length = at[-1]
    if length > _TURN:
        raise UnreadableDialError("the scale is longer than a full turn")
    needle = (_angle(points.pivot, points.tip) - angles[0]) % _TURN
    # Between the end and the start there is a gap. A needle resting just below zero is in it: without this
    # step it would be read as far above the end.
    if needle > length + (_TURN - length) / 2:
        needle -= _TURN
    piece = 0
    while piece < SCALE_STEPS - 1 and needle > at[piece + 1]:
        piece += 1
    return (piece + (needle - at[piece]) / (at[piece + 1] - at[piece])) / SCALE_STEPS


def reading_spread(points: DialPoints, spread: Sequence[float]) -> float:
    """How far the reading may be off, from how sure the model is of each point.

    `spread` holds one standard deviation for the pivot, the tip and each scale point. Every point is moved a
    little in x and in y, and the effects on the reading are added up.
    """
    if len(spread) != 2 + len(points.scale):
        raise ValueError("one spread per point is needed")
    base = read_dial(points)
    total = 0.0
    for i, sigma in enumerate(spread):
        step = max(sigma, 1e-6)
        for shift in ((step, 0.0), (0.0, step)):
            try:
                total += (read_dial(_moved(points, i, shift)) - base) ** 2
            except UnreadableDialError:
                total += 1.0
    return math.sqrt(total)


def _moved(points: DialPoints, index: int, shift: Point) -> DialPoints:
    def move(point: Point) -> Point:
        return point[0] + shift[0], point[1] + shift[1]

    if index == 0:
        return replace(points, pivot=move(points.pivot))
    if index == 1:
        return replace(points, tip=move(points.tip))
    a, b, c, d, e = (move(p) if i == index - 2 else p for i, p in enumerate(points.scale))
    return replace(points, scale=(a, b, c, d, e))


def from_rows(rows: Sequence[Sequence[float]]) -> DialPoints:
    """From the model's output: pivot, tip, then the five scale points."""
    pivot, tip, a, b, c, d, e = ((float(x), float(y)) for x, y in rows)
    return DialPoints(pivot, tip, (a, b, c, d, e))
