import pytest
from gaugewitness_plant.tamper import Lie, ScreenAttack

CALM = [1.0, 1.02, 0.98] * 60


def test_a_frozen_screen_stays_near_the_last_value() -> None:
    lie = ScreenAttack.begin(Lie.FREEZE, CALM)
    shown = [lie.show(1.0 + 0.01 * i, i) for i in range(120)]
    assert 0.03 < max(shown) - min(shown) < 0.05
    assert abs(sum(shown) / len(shown) - CALM[-1]) < 0.001


def test_a_frozen_screen_does_not_repeat_the_climb_before_the_attack() -> None:
    climbing = [1.0 + 0.005 * i for i in range(170)]
    lie = ScreenAttack.begin(Lie.FREEZE, climbing)
    assert all(abs(lie.show(9.9, i) - climbing[-1]) < 0.02 for i in range(120))


def test_a_replay_shows_the_calm_minutes_again() -> None:
    lie = ScreenAttack.begin(Lie.REPLAY, CALM)
    assert [lie.show(9.9, i) for i in range(170)] == CALM[-170:]
    assert lie.show(9.9, 170) == CALM[-170]


@pytest.mark.parametrize(
    ("kind", "amount", "since", "shown"),
    [(Lie.SHIFT, -0.3, 5, 1.2), (Lie.DRIFT, 0.1, 120, 1.7), (Lie.SCALE, 0.8, 1, 1.2)],
)
def test_simple_lies(kind: Lie, amount: float, since: int, shown: float) -> None:
    assert ScreenAttack.begin(kind, CALM, amount).show(1.5, since) == pytest.approx(shown)


def test_an_attacker_without_a_past_cannot_begin() -> None:
    with pytest.raises(ValueError, match="see some values"):
        ScreenAttack.begin(Lie.FREEZE, [1.0])
