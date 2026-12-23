"""Should this reading be believed? And: is the camera still looking at the gauge it was mounted for?

A camera in a plant is mounted once. After that, only the needle moves, so the place of the scale is marked at the
installation and kept. This makes the reading better, because the scale no longer has to be found again every second.
It also shows when somebody turns the camera away or shows it another gauge: the marks are then in the wrong place.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import median

from gaugewitness.domain.geometry import DialPoints, Point, UnreadableDialError, from_rows, read_dial, reading_spread

Rows = Sequence[Sequence[float]]

# Shares of the scale. Above MOST_DOUBT the reader does not trust itself, and the second counts as not readable.
MOST_DOUBT = 0.06
GUESS_ROOM = 0.10
MOST_SHIFT = 0.05  # of the picture's width; more than this and the camera has been moved


@dataclass(frozen=True, slots=True)
class Face:
    """The parts of a gauge that never move: the needle's centre and the five places on the scale."""

    points: tuple[Point, Point, Point, Point, Point, Point]

    @classmethod
    def of(cls, rows: Rows) -> "Face":
        a, b, c, d, e, f = ((float(x), float(y)) for x, y in rows)
        return cls((a, b, c, d, e, f))

    @classmethod
    def learn(cls, pictures: Sequence[Rows]) -> "Face":
        """The middle of what the reader marked in several pictures of the same gauge."""
        if not pictures:
            raise ValueError("at least one picture is needed")
        places = [[rows[i] for rows in pictures] for i in (0, 2, 3, 4, 5, 6)]
        face = cls.of([(median(p[0] for p in place), median(p[1] for p in place)) for place in places])
        read_dial(face.with_needle(face.points[1]))  # raises an error if this is not a dial
        return face

    def with_needle(self, tip: Point) -> DialPoints:
        pivot, a, b, c, d, e = self.points
        return DialPoints(pivot, tip, (a, b, c, d, e))

    def shift(self, seen: DialPoints) -> float:
        """How far the marks of this picture are from where they belong. One bad mark alone does not matter."""
        return median(math.dist(a, b) for a, b in zip(self.points, (seen.pivot, *seen.scale), strict=True))


def settle(rows: Rows, spread: Sequence[float], guess: float, face: Face | None = None) -> tuple[float, float] | None:
    """The reading and its spread as shares of the scale, or None if the picture should not be believed."""
    try:
        dial = from_rows(rows)
        if face:
            if face.shift(dial) > MOST_SHIFT:
                return None
            # What stays wrong about the marks is the same every second, and the installation measures it as an offset
            dial, spread = face.with_needle(dial.tip), [0.0, spread[1], *([0.0] * 5)]
        fraction, sigma = read_dial(dial), reading_spread(dial, spread)
    except UnreadableDialError:
        return None
    # The second opinion is rough, so only a clear disagreement counts
    doubt = math.hypot(sigma, max(0.0, abs(fraction - guess) - GUESS_ROOM))
    return (fraction, sigma) if doubt < MOST_DOUBT else None
