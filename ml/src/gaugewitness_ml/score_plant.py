"""Tests the plant transformer on the 52 real attacks of HAI 23.05 and compares it with simpler methods.

Every method gets the same rule for its alarm, set on normal days only: the limit is the highest score of
`train4`, a recording that taught nothing. The test recordings never influence a limit.
"""

import argparse
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray
from sklearn.decomposition import PCA

from gaugewitness_ml import paths, plant_data
from gaugewitness_ml.plant_model import WINDOW, PlantModel, families
from gaugewitness_ml.train_plant import CALIBRATE, FOLDER, LEARN, standard, windows

EVERY = 5  # seconds between two scores
SMOOTH = 6  # scores; half a minute
AFTER = 120  # an alarm may come this many seconds after the attack ended
REST = 900  # the plant needs this long to calm down; alarms in this time are neither right nor false
Floats = NDArray[np.float32]


@dataclass(frozen=True, slots=True)
class Plant:
    model: PlantModel
    sensors: tuple[str, ...]
    mean: Floats
    std: Floats
    groups: list[list[int]]
    device: torch.device

    @property
    def pressure(self) -> int:
        return self.sensors.index(plant_data.PRESSURE)

    def standard(self, recording: plant_data.Recording) -> Floats:
        return standard(recording, self.sensors, self.mean, self.std)


def load(device: torch.device | None = None) -> Plant:
    device = device or torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    saved = torch.load(FOLDER / "model.ckpt", map_location="cpu", weights_only=True)
    model = PlantModel(len(saved["sensors"]))
    model.load_state_dict(saved["model"])
    sensors = tuple(saved["sensors"])
    mean, std = (np.array(saved[k], np.float32) for k in ("mean", "std"))
    return Plant(model.to(device).eval(), sensors, mean, std, families(sensors), device)


def guess(plant: Plant, values: Floats, ends: NDArray[np.int64], group: int) -> tuple[Floats, Floats]:
    """What the sensors of one family should show at each `end`, judged only from the other families."""
    data = torch.from_numpy(values).to(plant.device)
    hidden = torch.zeros(len(plant.sensors), dtype=torch.bool, device=plant.device)
    hidden[plant.groups[group]] = True
    means, spreads = [], []
    with torch.no_grad():
        for i in range(0, len(ends), 2048):
            past, _ = windows(data, torch.from_numpy(ends[i : i + 2048]).to(plant.device))
            mean, spread = plant.model(past, hidden.expand(len(past), -1))
            means.append(mean[:, plant.groups[group]].cpu().numpy())
            spreads.append(spread[:, plant.groups[group]].exp().cpu().numpy())
    return np.concatenate(means), np.concatenate(spreads)


def pressure_guess(plant: Plant, values: Floats, ends: NDArray[np.int64]) -> tuple[Floats, Floats]:
    """The expected pressure in bar and its spread in bar."""
    group = next(g for g, rows in enumerate(plant.groups) if plant.pressure in rows)
    column = plant.groups[group].index(plant.pressure)
    mean, spread = guess(plant, values, ends, group)
    scale, zero = plant.std[plant.pressure], plant.mean[plant.pressure]
    return mean[:, column] * scale + zero, spread[:, column] * scale


Scorer = Callable[[Floats], Floats]  # standard values -> one row per score time, one column per sensor


def ends_of(values: Floats) -> NDArray[np.int64]:
    return np.arange(WINDOW, len(values), EVERY)


def transformer(plant: Plant) -> Scorer:
    def score(values: Floats) -> Floats:
        ends = ends_of(values)
        out = np.zeros((len(ends), len(plant.sensors)), np.float32)
        for g, rows in enumerate(plant.groups):
            mean, spread = guess(plant, values, ends, g)
            out[:, rows] = np.abs(values[ends][:, rows] - mean) / spread
        return out

    return score


def linear(plant: Plant, learn: list[Floats]) -> Scorer:
    """The same idea without a neural network: each family from a weighted sum of all the others."""
    both = np.concatenate(learn)[::10].astype(np.float64)
    weights = {}
    for g, rows in enumerate(plant.groups):
        others = [i for i in range(len(plant.sensors)) if i not in rows]
        x, y = both[:, others], both[:, rows]
        weights[g] = others, np.linalg.solve(x.T @ x + 1e-2 * len(x) * np.eye(len(others)), x.T @ y)

    def score(values: Floats) -> Floats:
        now = values[ends_of(values)]
        out = np.zeros_like(now)
        for g, rows in enumerate(plant.groups):
            others, w = weights[g]
            out[:, rows] = np.abs(now[:, rows] - now[:, others] @ w)
        return out

    return score


def pca(learn: list[Floats]) -> Scorer:
    model = PCA(0.95).fit(np.concatenate(learn)[::10])

    def score(values: Floats) -> Floats:
        now = values[ends_of(values)]
        off = np.abs(now - model.inverse_transform(model.transform(now)))
        return np.asarray(off, np.float32)

    return score


def smooth(score: Floats) -> Floats:
    total = np.cumsum(np.concatenate((np.zeros((1, score.shape[1])), score)), 0)
    back = np.maximum(np.arange(1, len(score) + 1) - SMOOTH, 0)
    many = (np.arange(1, len(score) + 1) - back)[:, None]
    return np.asarray((total[1:] - total[back]) / many, np.float32)


def judge(alarm: NDArray[np.bool_], recording: plant_data.Recording) -> dict[str, Any]:
    """Which attacks were found, how fast, and how many alarms came for nothing."""
    ends = ends_of(recording.values)
    events, quiet = [], np.ones(len(ends), bool)
    for a, b in plant_data.attacks(recording):
        inside = (ends >= a) & (ends < b + AFTER)
        hits = ends[inside & alarm]
        events.append(int(hits[0] - a) if len(hits) else None)
        quiet[(ends >= a) & (ends < b + REST)] = False
    false = alarm & quiet
    starts = false & ~np.concatenate(([False], false[:-1]))
    # Two false alarms less than ten minutes apart are one visit by the operator
    times = ends[starts]
    visits = int(len(times) and 1 + (np.diff(times) > 600).sum())
    return {
        "after": events,
        "false_alarms": visits,
        "quiet_hours": round(float(quiet.sum() * EVERY / 3600), 1),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    plant = load()
    learn = [plant.standard(plant_data.load(n)) for n in LEARN]
    calm = plant.standard(plant_data.load(CALIBRATE))
    tests = [plant_data.load(n) for n in plant_data.TEST]
    methods: dict[str, Scorer] = {
        "transformer": transformer(plant),
        "linear": linear(plant, learn),
        "pca": pca(learn),
    }
    facts = json.loads((FOLDER / "training.json").read_text())
    out: dict[str, Any] = {
        "network": {k: facts[k] for k in ("parameters", "sensors", "families", "minutes")},
        "attacks": sum(len(plant_data.attacks(t)) for t in tests),
        "score_every_s": EVERY,
        "methods": {},
    }
    for name, score in methods.items():
        normal = smooth(score(calm))
        limit = normal.max(0) * 1.0
        found, after, false, hours = 0, [], 0, 0.0
        each: list[int | None] = []
        for t in tests:
            alarm = (smooth(score(plant.standard(t))) > limit).any(1)
            result = judge(alarm, t)
            each += result["after"]
            false, hours = false + result["false_alarms"], hours + result["quiet_hours"]
        after = [x for x in each if x is not None]
        found = len(after)
        out["methods"][name] = {
            "found": found,
            "share": round(found / len(each), 3),
            "median_seconds": float(np.median(after)) if after else None,
            "false_alarms": false,
            "quiet_hours": round(hours, 1),
            "false_per_day": round(false / hours * 24, 2),
            "each": each,
        }
        print(name, {k: v for k, v in out["methods"][name].items() if k != "each"}, flush=True)
    # The expected pressure, on normal hours of recordings that taught nothing
    ends = np.arange(WINDOW, len(calm), 7)
    truth = plant_data.load(CALIBRATE).column(plant_data.PRESSURE)[ends]
    mean, spread = pressure_guess(plant, calm, ends)
    group = next(rows for rows in plant.groups if plant.pressure in rows)
    others = [i for i in range(len(plant.sensors)) if i not in group]
    x = np.concatenate(learn)[::10].astype(np.float64)
    w = np.linalg.solve(
        x[:, others].T @ x[:, others] + 1e-2 * len(x) * np.eye(len(others)),
        x[:, others].T @ x[:, plant.pressure],
    )
    flat = calm[ends][:, others] @ w * plant.std[plant.pressure] + plant.mean[plant.pressure]
    usual = np.full_like(truth, plant.mean[plant.pressure])
    out["pressure"] = {
        k: {
            "median_bar": round(float(np.median(np.abs(v - truth))), 4),
            "p95_bar": round(float(np.quantile(np.abs(v - truth), 0.95)), 4),
        }
        for k, v in (("transformer", mean), ("linear", flat), ("always_the_mean", usual))
    }
    out["pressure"]["inside_one_spread"] = round(float((np.abs(mean - truth) <= spread).mean()), 3)
    paths.RESULTS.mkdir(parents=True, exist_ok=True)
    (paths.RESULTS / "plant.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["pressure"]))


if __name__ == "__main__":
    main()
