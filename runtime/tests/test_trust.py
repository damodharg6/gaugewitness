import math

import pytest
from gaugewitness.domain.geometry import UnreadableDialError
from gaugewitness.domain.trust import Face, settle

SURE = [0.004] * 7


def rows(fraction: float, *, right: float = 0.0, turned: float = 0.0) -> list[list[float]]:
    def at(share: float, far: float = 0.35) -> list[float]:
        angle = math.radians(135 + 270 * share + turned)
        return [0.5 + right + far * math.cos(angle), 0.5 + far * math.sin(angle)]

    return [[0.5 + right, 0.5], at(fraction, 0.3), *(at(s) for s in (0, 0.25, 0.5, 0.75, 1))]


FACE = Face.learn([rows(0.2), rows(0.4), rows(0.5)])


def test_doubtful_pictures_are_refused() -> None:
    assert settle(rows(0.6), SURE, 0.6) is not None
    assert settle(rows(0.6), [0.08] * 7, 0.6) is None  # unsure about the points
    assert settle(rows(0.6), SURE, 0.2) is None  # the second opinion disagrees
    assert settle([[0.5, 0.5]] * 7, SURE, 0.6) is None  # not a gauge


def test_a_marked_scale_makes_wrong_scale_points_harmless() -> None:
    seen = rows(0.6)
    seen[6] = [0.5, 0.9]  # the end of the scale, badly found this time
    alone, marked = settle(seen, SURE, 0.6), settle(seen, SURE, 0.6, FACE)
    assert alone is not None
    assert abs(alone[0] - 0.6) < 0.02
    assert marked is not None
    assert marked[0] == pytest.approx(0.6)
    seen[5] = [0.6, 0.85]
    assert settle(seen, SURE, 0.6, FACE) is not None


def test_a_marked_scale_makes_the_reading_more_certain() -> None:
    alone, marked = settle(rows(0.6), SURE, 0.6), settle(rows(0.6), SURE, 0.6, FACE)
    assert alone
    assert marked
    assert marked[1] < alone[1]


@pytest.mark.parametrize("change", [{"right": 0.08}, {"turned": 15.0}])
def test_a_moved_camera_is_noticed(change: dict[str, float]) -> None:
    moved = rows(0.6, **change)
    assert settle(moved, SURE, 0.6) is not None  # it still looks like a good gauge
    assert settle(moved, SURE, 0.6, FACE) is None


def test_one_bad_picture_does_not_spoil_the_installation() -> None:
    assert Face.learn([rows(0.2), rows(0.2, right=0.3), rows(0.2)]) == Face.learn([rows(0.2)])


def test_marks_that_are_no_dial_are_refused_at_the_installation() -> None:
    with pytest.raises(UnreadableDialError):
        Face.learn([[[0.5, 0.5]] * 7])
    with pytest.raises(ValueError, match="at least one picture"):
        Face.learn([])
