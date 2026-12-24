"""How sure must the judge be before it names a liar? Chosen here, on a normal recording that tests nothing else.

When the pressure changes fast, the plant model is further off than it says. In these seconds it can support a frozen
screen, and a hasty judge blames the camera. Two settings can avoid that: the smallest doubt that the judge gives the
plant model, and how clearly the model must favour one side. Too much of either makes everybody wait for the name.

The rule: the fewest wrong names among all settings that name the liar within 15 seconds of the alarm (median, for
every kind of lie). The alarm itself does not wait for the name.

The lies start in the recording `train4`, half of them at random seconds and half where the pressure begins to move
fast, because that is when somebody has a reason to lie. The needle has the noise of a healthy camera.

Two other ideas were tried here and made it worse: to compare the model with everything that a side showed in the last
seconds (143 wrong names in 748 alarms with 10 seconds), and with the average of the last seconds (150 with 10).
"""

import json
import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Any

import numpy as np
from gaugewitness.domain.judge import ALARMS, Judge, Look, Settings, Verdict
from gaugewitness_plant.tamper import Lie, ScreenAttack
from numpy.typing import NDArray

from gaugewitness_ml import paths, plant_data, score_plant

STARTS, LEAD, LONG = 75, 180, 240
FAST = 0.15  # bar within 30 seconds
NOISE = 0.012  # bar, from second to second; what the reader has on a clean view
LIES: tuple[tuple[str, Lie, float, bool], ...] = (  # name, kind, amount, whether it is the camera that is fooled
    ("freeze", Lie.FREEZE, 0.0, False),
    ("replay", Lie.REPLAY, 0.0, False),
    ("shift by -0.3 bar", Lie.SHIFT, -0.3, False),
    ("shift by 0.15 bar", Lie.SHIFT, 0.15, False),
    ("old film for the camera", Lie.REPLAY, 0.0, True),
)
ERRORS = (0.0001, 0.03, 0.06)  # bar; the first one trusts what the model says
LIMITS = (4.0, 8.0, 12.0, 16.0, 20.0)
FITS = (math.inf, 3.0, 2.0, 1.5, 1.0)  # doubts; the first one always lets the plant model vote
Floats = NDArray[np.float64]


def names(rules: Settings, screen: Floats, needle: Floats, expected: Floats, doubt: Floats) -> list[Verdict]:
    judge = Judge(rules)
    return [
        judge.look(Look(float(s), float(n), NOISE, float(e), float(d))).verdict
        for s, n, e, d in zip(screen, needle, expected, doubt, strict=True)
    ]


def cases() -> list[tuple[Floats, Floats, Floats, Floats]]:
    plant, calm = score_plant.load(), plant_data.load("train4")
    values, pressure = plant.standard(calm), calm.column(plant_data.PRESSURE).astype(np.float64)
    dice = np.random.default_rng(3)
    inside = np.arange(1000, len(pressure) - 1000)
    moving = inside[np.abs(pressure[inside + 30] - pressure[inside]) > FAST]
    begins = moving[np.diff(moving, prepend=0) > LONG]
    starts = np.concatenate((dice.choice(inside, STARTS), dice.choice(begins, STARTS, replace=len(begins) < STARTS)))
    out = []
    for start in starts:
        rows = np.arange(start - LEAD, start + LONG)
        expected, doubt = (v.astype(np.float64) for v in score_plant.pressure_guess(plant, values, rows))
        out.append((pressure[rows], dice.normal(0, NOISE, len(rows)), expected, doubt))
    return out


def measure(job: tuple[float, float, float, list[tuple[Floats, Floats, Floats, Floats]]]) -> dict[str, Any]:
    error, limit, fits, runs = job
    rules = replace(Settings(gauge_error=0.02), belief_limit=limit, plant_error=error, fits=fits)
    row: dict[str, Any] = {
        "plant_error": error,
        "belief_limit": limit,
        "fits": fits if math.isfinite(fits) else None,
        "lies": {},
    }
    for name, kind, amount, camera in LIES:
        right = Verdict.CAMERA_WRONG if camera else Verdict.SCREEN_FALSE
        wrong = Verdict.SCREEN_FALSE if camera else Verdict.CAMERA_WRONG
        alarms = ever_wrong = named = 0
        waits = []
        for true, noise, expected, doubt in runs:
            lie = ScreenAttack.begin(kind, true[:LEAD].tolist(), amount)
            told = true.copy()
            told[LEAD:] = [lie.show(float(v), i) for i, v in enumerate(true[LEAD:])]
            screen, needle = (true, told) if camera else (told, true)
            said = names(rules, screen, needle + noise, expected, doubt)[LEAD:]
            first = next((i for i, v in enumerate(said) if v in ALARMS), None)
            if first is None:
                continue
            alarms += 1
            ever_wrong += wrong in said
            if right in said:
                named += 1
                waits.append(said.index(right) - first)
        row["lies"][name] = {
            "alarms": alarms,
            "right_name": named,
            "wrong_name_at_some_time": ever_wrong,
            "seconds_from_alarm_to_name": float(np.median(waits)) if waits else None,
        }
    return row


def main() -> None:
    runs = cases()
    settings = [(error, limit, math.inf) for error in ERRORS for limit in LIMITS]
    settings += [(0.03, limit, fits) for fits in FITS[1:] for limit in LIMITS]
    with ProcessPoolExecutor(4) as workers:
        out = list(workers.map(measure, [(*setting, runs) for setting in settings]))
    for row in out:
        lies = row["lies"].values()
        total = [sum(v[k] for v in lies) for k in ("alarms", "right_name", "wrong_name_at_some_time")]
        waits = [v["seconds_from_alarm_to_name"] for v in lies]
        print(
            row["plant_error"],
            row["belief_limit"],
            row["fits"],
            total,
            waits,
            [v["wrong_name_at_some_time"] for v in lies],
        )
    (paths.RESULTS / "judge.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
