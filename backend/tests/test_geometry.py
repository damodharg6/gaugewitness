import math

import pytest
from gaugewitness.domain.geometry import DialPoints, UnreadableDialError, from_rows, read_dial, reading_spread

LENGTH = math.radians(270)
FIRST = math.radians(135)  # the usual dial: starts bottom left, ends bottom right


def dial(fraction: float, *, squeeze: float = 1.0) -> DialPoints:
    """A dial seen from the side: `squeeze` makes it narrower."""

    def at(share: float, radius: float = 1.0) -> tuple[float, float]:
        angle = FIRST + LENGTH * share
        return 5 + radius * math.cos(angle) * squeeze, 5 + radius * math.sin(angle)

    return DialPoints((5, 5), at(fraction, 0.8), (at(0), at(0.25), at(0.5), at(0.75), at(1)))


@pytest.mark.parametrize("fraction", [0, 0.1, 0.25, 0.4999, 0.5, 0.77, 1])
def test_reads_a_dial_seen_from_the_front(fraction: float) -> None:
    assert read_dial(dial(fraction)) == pytest.approx(fraction, abs=1e-9)


@pytest.mark.parametrize("fraction", [0.05, 0.2, 0.35, 0.6, 0.9])
def test_a_side_view_changes_the_reading_by_less_than_two_percent(fraction: float) -> None:
    assert read_dial(dial(fraction, squeeze=0.75)) == pytest.approx(fraction, abs=0.02)


def test_a_needle_just_below_zero_is_not_read_as_full() -> None:
    assert read_dial(dial(-0.02)) == pytest.approx(-0.02, abs=1e-9)


def test_a_needle_just_above_the_end_stays_above_the_end() -> None:
    assert read_dial(dial(1.03)) == pytest.approx(1.03, abs=1e-9)


def test_the_place_and_size_of_the_dial_do_not_matter() -> None:
    small = dial(0.42)

    def move(p: tuple[float, float]) -> tuple[float, float]:
        return p[0] * 37 - 11, p[1] * 37 + 4

    a, b, c, d, e = (move(p) for p in small.scale)
    moved = DialPoints(move(small.pivot), move(small.tip), (a, b, c, d, e))
    assert read_dial(moved) == pytest.approx(read_dial(small), abs=1e-9)


def test_a_scale_that_runs_backwards_is_refused() -> None:
    good = dial(0.5)
    a, b, c, d, e = good.scale
    with pytest.raises(UnreadableDialError):
        read_dial(DialPoints(good.pivot, good.tip, (e, d, c, b, a)))


def test_points_on_top_of_each_other_are_refused() -> None:
    with pytest.raises(UnreadableDialError):
        read_dial(from_rows([[0.5, 0.5]] * 7))


def test_a_less_certain_needle_gives_a_less_certain_reading() -> None:
    points = dial(0.3)
    sure = reading_spread(points, [0.001] * 7)
    unsure = reading_spread(points, [0.001, 0.05, *[0.001] * 5])
    assert 0 < sure < unsure / 5


def test_every_point_needs_its_own_spread() -> None:
    with pytest.raises(ValueError, match="one spread per point"):
        reading_spread(dial(0.3), [0.01] * 5)
