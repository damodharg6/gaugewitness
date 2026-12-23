"""Trains the plant transformer on normal days only. It never sees an attack."""

import argparse
import json
import math
import time

import numpy as np
import torch
from numpy.typing import NDArray

from gaugewitness_ml import paths, plant_data
from gaugewitness_ml.plant_model import STEP, WINDOW, PlantModel, families, loss

LEARN, CALIBRATE = ("train1", "train2", "train3"), "train4"
FOLDER = paths.RUNS / "plant"
Floats = NDArray[np.float32]


def live_sensors(learn: list[plant_data.Recording]) -> tuple[str, ...]:
    """Leaves out switches and values that never change: nothing can be learned from them."""
    both = np.concatenate([r.values[::20] for r in learn])
    return tuple(c for i, c in enumerate(learn[0].columns) if len(np.unique(both[:, i])) >= 6)


def standard(recording: plant_data.Recording, sensors: tuple[str, ...], mean: Floats, std: Floats) -> Floats:
    rows = recording.values[:, [recording.columns.index(s) for s in sensors]]
    return np.clip((rows - mean) / std, -12, 12).astype(np.float32)


def windows(values: torch.Tensor, ends: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
    """The last minute before each `end`, and the value at `end`. The present value is part of the window."""
    back = torch.arange(WINDOW - STEP, -1, -STEP, device=values.device)
    past = values[ends[:, None] - back[None]]  # B x 30 x sensors
    return past.transpose(1, 2), values[ends]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=6000)
    parser.add_argument("--batch", type=int, default=512)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    torch.manual_seed(args.seed)
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    learn = [plant_data.load(n) for n in LEARN]
    sensors = live_sensors(learn)
    columns = [learn[0].columns.index(s) for s in sensors]
    every = np.concatenate([r.values[:, columns] for r in learn]).astype(np.float64)
    mean, std = every.mean(0).astype(np.float32), np.maximum(every.std(0), 1e-3).astype(np.float32)
    days = [torch.from_numpy(standard(r, sensors, mean, std)).to(device) for r in learn]
    check = torch.from_numpy(standard(plant_data.load(CALIBRATE), sensors, mean, std)).to(device)
    groups = families(sensors)
    member = torch.zeros(len(groups), len(sensors), device=device)
    for g, rows in enumerate(groups):
        member[g, rows] = 1
    model = PlantModel(len(sensors)).to(device)
    adam = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=0.01)
    plan = torch.optim.lr_scheduler.LambdaLR(
        adam, lambda s: min(1.0, (s + 1) / 300) * 0.5 * (1 + math.cos(math.pi * s / args.steps))
    )
    lengths = np.array([len(d) for d in days], float)
    pick = np.random.default_rng(args.seed)
    pressure = sensors.index(plant_data.PRESSURE)
    family = next(g for g, rows in enumerate(groups) if pressure in rows)
    started, log, total = time.time(), [], 0.0
    FOLDER.mkdir(parents=True, exist_ok=True)
    for step in range(args.steps):
        day = days[int(pick.choice(len(days), p=lengths / lengths.sum()))]
        ends = torch.randint(WINDOW, len(day), (args.batch,), device=device)
        past, now = windows(day, ends)
        share = (
            torch.rand(args.batch, 1, device=device) * 0.35 + 0.02
        )  # sometimes one family, sometimes a third
        chosen = (torch.rand(args.batch, len(groups), device=device) < share).float()
        chosen[torch.arange(args.batch), torch.randint(len(groups), (args.batch,), device=device)] = 1
        chosen[: args.batch // 6, family] = 1  # the pressure matters most, so practise it more often
        hidden = chosen @ member > 0
        expected, spread = model(past, hidden)
        fit = loss(expected, spread, now, hidden)
        adam.zero_grad(set_to_none=True)
        fit.backward()  # type: ignore[no-untyped-call]
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        adam.step()
        plan.step()
        total += float(fit.detach()) if step % 20 == 0 else 0.0
        if (step + 1) % 500 == 0:
            model.eval()
            with torch.no_grad():
                ends = torch.arange(WINDOW, len(check), 40, device=device)
                past, now = windows(check, ends)
                only = (member[family] > 0).expand(len(ends), -1)
                expected, _ = model(past, only)
                off = (expected[:, pressure] - now[:, pressure]).abs() * float(std[pressure])
            model.train()
            line = {
                "step": step + 1,
                "seconds": round(time.time() - started),
                "loss": round(total / 25, 4),
                "pressure_median_bar": round(float(off.median()), 4),
                "pressure_p95_bar": round(float(off.quantile(0.95)), 4),
            }
            total = 0.0
            log.append(line)
            print(json.dumps(line), flush=True)
    torch.save(
        {"model": model.state_dict(), "sensors": list(sensors), "mean": mean.tolist(), "std": std.tolist()},
        FOLDER / "model.ckpt",
    )
    facts = {
        "parameters": sum(p.numel() for p in model.parameters()),
        "sensors": len(sensors),
        "families": len(groups),
        "learn": list(LEARN),
        "calibrate": CALIBRATE,
        "steps": args.steps,
        "batch": args.batch,
        "seed": args.seed,
        "minutes": round((time.time() - started) / 60, 1),
        "log": log,
    }
    (FOLDER / "training.json").write_text(json.dumps(facts, indent=1))


if __name__ == "__main__":
    main()
