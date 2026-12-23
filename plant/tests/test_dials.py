import numpy as np

from gaugewitness.domain.geometry import from_rows, read_dial
from gaugewitness_plant.dials import OUT, FixedCamera, draw_dial


def test_the_marked_points_give_the_drawn_reading_back() -> None:
    off = []
    for i in range(80):
        s = draw_dial(np.random.default_rng((77, i)))
        off.append(abs(read_dial(from_rows(s.points.tolist())) - s.fraction))
    assert np.median(off) < 0.002
    assert max(off) < 0.03


def test_the_same_seed_draws_the_same_picture() -> None:
    a, b = (draw_dial(np.random.default_rng(5)) for _ in range(2))
    assert a.picture.shape == (OUT, OUT, 3)
    assert np.array_equal(a.picture, b.picture)
    assert a.fraction == b.fraction


def test_the_wanted_reading_is_drawn() -> None:
    assert draw_dial(np.random.default_rng(1), fraction=0.37).fraction == 0.37


def test_a_live_camera_never_sends_the_same_picture_twice() -> None:
    camera = FixedCamera(104, top=2.5, unit="bar")
    assert not np.array_equal(camera.frame(0.4, 1), camera.frame(0.4, 2))


def test_only_the_needle_moves_in_front_of_a_fixed_camera() -> None:
    camera = FixedCamera(104, top=2.5, unit="bar", tilt=0.05)
    change = np.abs(camera.frame(0.2, 1).astype(int) - camera.frame(0.7, 1).astype(int)).max(-1)
    assert 0.005 < (change > 60).mean() < 0.12
