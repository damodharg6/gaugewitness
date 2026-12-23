"""The plant model may only judge a value from the other sensors. If it could see the value itself, it would
repeat the lie, so this is tested directly."""

import numpy as np
import polars as pl
import torch
from gaugewitness_ml import plant_data, score_plant
from gaugewitness_ml.plant_model import STEP, WINDOW, PlantModel, families, loss

SENSORS = ("P1_PIT01", "P1_TIT01", "P4_ST_PT01", "P2_SIT01", "P2_VT01", "P3_LIT01")


def test_copies_of_one_measurement_are_hidden_together() -> None:
    groups = families(SENSORS)
    assert [0, 2] in groups  # the pressure and its copy at the turbine
    assert [3, 4] in groups
    assert sorted(i for g in groups for i in g) == list(range(len(SENSORS)))


def test_a_hidden_sensor_cannot_change_its_own_expected_value() -> None:
    torch.manual_seed(0)
    model = PlantModel(len(SENSORS)).eval()
    past = torch.randn(1, len(SENSORS), WINDOW // STEP)
    hidden = torch.tensor([[True, False, True, False, False, False]])
    lie = past.clone()
    lie[0, [0, 2]] += 5
    other = past.clone()
    other[0, 1] += 5
    with torch.no_grad():
        honest, _ = model(past, hidden)
        assert torch.equal(honest, model(lie, hidden)[0])
        assert not torch.allclose(honest, model(other, hidden)[0])


def test_being_sure_and_wrong_costs_more_than_doubt() -> None:
    hidden = torch.tensor([[True]])
    wrong, now = torch.tensor([[1.0]]), torch.tensor([[0.0]])
    sure, unsure = torch.tensor([[-3.0]]), torch.tensor([[0.0]])
    assert loss(wrong, sure, now, hidden) > loss(wrong, unsure, now, hidden)
    assert loss(now, sure, now, hidden) < loss(now, unsure, now, hidden)


def _recording(attack: list[int]) -> plant_data.Recording:
    marks = np.array(attack, bool)
    return plant_data.Recording("made up", ("a",), np.zeros((len(marks), 1), np.float32), marks, [""] * len(marks))


def test_attacks_are_found_at_both_ends_of_a_recording() -> None:
    assert plant_data.attacks(_recording([1, 1, 0, 0, 1])) == [(0, 2), (4, 5)]
    assert plant_data.attacks(_recording([0, 0])) == []


def test_times_with_and_without_a_leading_zero_are_the_same_minute() -> None:
    a = plant_data._minutes(pl.Series(["2022-08-12 0:05"]))
    assert a == plant_data._minutes(pl.Series(["2022-08-12 00:05:31"]))


def test_smoothing_looks_back_and_never_ahead() -> None:
    score = np.zeros((20, 1), np.float32)
    score[10] = 6
    smooth = score_plant.smooth(score)
    assert not smooth[:10].any()
    np.testing.assert_allclose(smooth[10 : 10 + score_plant.SMOOTH, 0], 6 / score_plant.SMOOTH, rtol=1e-5)
    assert not smooth[10 + score_plant.SMOOTH :].round(5).any()


def test_an_alarm_long_before_the_attack_is_false_and_one_inside_is_right() -> None:
    seconds = 6000
    marks = [int(3000 <= i < 3200) for i in range(seconds)]
    recording = _recording(marks)
    ends = score_plant.ends_of(recording.values)
    alarm = np.zeros(len(ends), bool)
    alarm[ends == 1000] = True
    alarm[ends == 3050] = True
    result = score_plant.judge(alarm, recording)
    assert result["after"] == [50]
    assert result["false_alarms"] == 1
