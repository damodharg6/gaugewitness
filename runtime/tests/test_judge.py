import random

import pytest
from gaugewitness.domain.judge import ALARMS, Judge, Look, Opinion, Settings, Verdict

SETTINGS = Settings(gauge_error=0.03)


def watch(judge: Judge, looks: list[Look]) -> list[Opinion]:
    return [judge.look(look) for look in looks]


def calm(seconds: int, value: float = 1.1, seed: int = 1) -> list[Look]:
    dice = random.Random(seed)
    return [
        Look(value, value + dice.gauss(0, 0.015), 0.01, value + dice.gauss(0, 0.05), 0.05) for _ in range(seconds)
    ]


def first_alarm(opinions: list[Opinion]) -> int | None:
    return next((i for i, o in enumerate(opinions) if o.verdict in ALARMS), None)


def test_a_quiet_hour_raises_no_alarm() -> None:
    assert first_alarm(watch(Judge(SETTINGS), calm(3600))) is None


def test_a_frozen_screen_is_found_and_named() -> None:
    judge = Judge(SETTINGS)
    watch(judge, calm(60))
    # The real pressure climbs, the gauge and the plant follow it, the screen stays
    looks = [Look(1.1, 1.1 + 0.005 * s, 0.01, 1.1 + 0.005 * s, 0.05) for s in range(90)]
    opinions = watch(judge, looks)
    alarm = first_alarm(opinions)
    assert alarm is not None
    assert alarm < 45
    assert opinions[-1].verdict is Verdict.SCREEN_FALSE


def test_a_stuck_needle_is_blamed_on_the_camera_side() -> None:
    judge = Judge(SETTINGS)
    watch(judge, calm(60))
    looks = [Look(1.1 + 0.005 * s, 1.1, 0.01, 1.1 + 0.005 * s, 0.05) for s in range(90)]
    assert watch(judge, looks)[-1].verdict is Verdict.CAMERA_WRONG


def test_a_plant_model_that_fits_neither_side_names_nobody() -> None:
    judge = Judge(SETTINGS)
    watch(judge, calm(60))
    # A frozen screen in a fast climb: the model hangs between both, a little nearer to the lie
    opinions = watch(judge, [Look(1.12, 1.32, 0.01, 1.185, 0.015)] * 60)
    assert opinions[-1].verdict is Verdict.UNCLEAR
    # As soon as the model has caught up, the screen is named
    assert watch(judge, [Look(1.12, 1.36, 0.01, 1.35, 0.015)] * 20)[-1].verdict is Verdict.SCREEN_FALSE


def test_without_a_plant_model_there_is_an_alarm_but_no_culprit() -> None:
    judge = Judge(SETTINGS)
    opinions = watch(judge, [Look(1.1, 1.5, 0.01) for _ in range(30)])
    assert opinions[-1].verdict is Verdict.UNCLEAR


def test_a_late_camera_is_not_an_attack() -> None:
    values = [1.0 + 0.02 * s for s in range(40)]
    looks = [Look(v, values[max(0, i - 3)], 0.01, v, 0.05) for i, v in enumerate(values)]
    assert first_alarm(watch(Judge(SETTINGS), looks)) is None


def test_one_bad_picture_is_not_an_attack() -> None:
    judge = Judge(SETTINGS)
    looks = calm(200)
    looks[100] = Look(1.1, 2.4, 0.01, 1.1, 0.05)
    assert first_alarm(watch(judge, looks)) is None


def test_the_gauge_offset_measured_at_installation_is_taken_off() -> None:
    judge = Judge(Settings(gauge_error=0.03, offset=0.2))
    assert first_alarm(watch(judge, [Look(1.1, 1.3, 0.01, 1.1, 0.05) for _ in range(300)])) is None


@pytest.mark.parametrize("look", [Look(1.1), Look(1.1, 1.1, 0.01, same_picture=True), Look(1.1, float("nan"))])
def test_a_blind_camera_is_reported(look: Look) -> None:
    opinions = watch(Judge(SETTINGS), [look] * 40)
    assert opinions[28].verdict is Verdict.AGREE
    assert opinions[29].verdict is Verdict.BLIND
    assert opinions[29].changed


def test_blinding_the_camera_does_not_end_an_alarm() -> None:
    judge = Judge(SETTINGS)
    watch(judge, [Look(1.1, 1.6, 0.01, 1.6, 0.05)] * 30)
    assert watch(judge, [Look(1.1)] * 120)[-1].verdict is Verdict.SCREEN_FALSE


def test_the_alarm_ends_after_enough_agreement() -> None:
    judge = Judge(SETTINGS)
    watch(judge, [Look(1.1, 1.6, 0.01, 1.6, 0.05)] * 60)
    opinions = watch(judge, calm(120))
    assert opinions[5].verdict in ALARMS
    assert opinions[-1].verdict is Verdict.AGREE


def test_each_new_verdict_is_reported_once() -> None:
    judge = Judge(SETTINGS)
    opinions = watch(judge, calm(30) + [Look(1.1, 1.6, 0.01, 1.6, 0.05)] * 60)
    assert [o.verdict for o in opinions if o.changed][-1] is Verdict.SCREEN_FALSE
    assert sum(o.changed for o in opinions) <= 3


def test_a_broken_screen_value_is_refused() -> None:
    with pytest.raises(ValueError, match="not a number"):
        Judge(SETTINGS).look(Look(float("nan"), 1.0))


def test_settings_must_make_sense() -> None:
    with pytest.raises(ValueError, match="above zero"):
        Judge(Settings(gauge_error=0))
