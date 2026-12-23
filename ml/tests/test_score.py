import math

import numpy as np
import pytest
from gaugewitness.domain.judge import Verdict
from gaugewitness_ml import attack_runs, photos, score
from gaugewitness_plant.tamper import Lie


def test_a_picture_that_was_not_read_counts_as_completely_wrong() -> None:
    result = score.summary(np.array([0.5, math.nan]), np.array([0.5, 0.5]))
    assert result["pictures"] == 2
    assert result["within_5"] == 0.5
    assert result["median"] == 0.5


def _photo(reading: float) -> photos.Photo:
    """A gauge around (100, 100) whose scale runs over 270 degrees, from the lower left to the lower right."""

    def at(share: float) -> tuple[float, float]:
        turn = math.radians(135 + 270 * share)
        return 100 + 60 * math.cos(turn), 100 + 60 * math.sin(turn)

    points = np.full((7, 2), np.nan, np.float32)
    points[0], points[1], points[2], points[6] = (100, 100), at(reading), at(0), at(1)
    return photos.Photo("made up", "test", (20, 20, 180, 180), points, reading, 0, 10, "pressure")


@pytest.mark.parametrize("reading", [0, 0.25, 0.5, 0.99])
def test_marks_made_by_a_person_give_the_reading(reading: float) -> None:
    assert score.on_marked_scale([_photo(reading)], None)[0] == pytest.approx(reading, abs=1e-3)


def test_the_photos_of_one_author_stay_together() -> None:
    assert photos._split("  Some Body ", complete=True) == photos._split("some body", complete=True)
    assert photos._split("anybody", complete=False) == "train"


def test_the_lie_is_told_only_during_the_attack() -> None:
    true = np.linspace(1, 2, 300)
    screen = attack_runs.told(Lie.SHIFT, -0.3, true, 200, 260)
    np.testing.assert_array_equal(screen[:200], true[:200])
    np.testing.assert_array_equal(screen[260:], true[260:])
    np.testing.assert_allclose(screen[200:260], true[200:260] - 0.3)


def test_the_installation_measures_the_offset_and_refuses_a_camera_that_sees_nothing() -> None:
    true = np.full(300, 1.0)
    rules = attack_runs.settings(true, true + 0.05)
    assert rules.offset == pytest.approx(0.05)
    assert rules.gauge_error == attack_runs.SMALLEST_ERROR
    with pytest.raises(ValueError, match="cannot read"):
        attack_runs.settings(true, np.full(300, np.nan))


def test_an_honest_screen_stays_quiet_and_a_frozen_one_does_not() -> None:
    true = 1 + 0.2 * np.sin(np.arange(400) / 40)
    rules, exact = attack_runs.settings(true[:300], true[:300]), np.full(400, 0.01)
    quiet = attack_runs.watch(rules, true, true, exact, true, exact)
    assert set(quiet) == {Verdict.AGREE}
    frozen = attack_runs.told(Lie.FREEZE, 0, true, 200, 400)
    verdicts = attack_runs.watch(rules, frozen, true, exact, true, exact)
    assert attack_runs.first(verdicts, 0, 200) is None
    assert Verdict.SCREEN_FALSE in verdicts[200:]
