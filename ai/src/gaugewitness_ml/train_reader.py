"""Trains one gauge reader. Every model gets the same pictures, the same steps and the same settings.

It saves its complete state now and then. After a stop, the same command continues from there.
"""

import argparse
import copy
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import torch
from numpy.typing import NDArray
from torch import Tensor

from gaugewitness_ml import paths, photos
from gaugewitness_ml.make_dials import FOLDER, PART
from gaugewitness_ml.reader import BACKBONES, GaugeReader, loss
from gaugewitness_ml.score import mean_reading_error

BATCH, REAL = 64, 16
FloatArray = NDArray[np.float32]


class Drawn:
    """The drawn gauges, read from the disk only when needed."""

    def __init__(self, name: str) -> None:
        files = sorted(FOLDER.glob(f"{name}-*.npz"))
        if not files:
            raise FileNotFoundError(f"no drawn gauges for '{name}': run `make dials`")
        self.pictures = [np.load(f.with_suffix(".npy"), mmap_mode="r") for f in files]
        labels = [np.load(f) for f in files]
        self.points = np.concatenate([x["points"] for x in labels])
        self.fraction = np.concatenate([x["fraction"] for x in labels])
        self.hidden = np.concatenate([x["hidden"] for x in labels])

    def __len__(self) -> int:
        return len(self.fraction)

    def take(self, rows: NDArray[np.int64]) -> tuple[NDArray[np.uint8], FloatArray, FloatArray]:
        return (
            np.stack([self.pictures[i // PART][i % PART] for i in rows]),
            self.points[rows],
            self.fraction[rows],
        )


class Batches:
    def __init__(self, seed: int, real: int) -> None:
        self.rng = np.random.default_rng(seed)
        self.drawn, self.real = Drawn("train"), real
        self.photos = [p for p in photos.load() if p.split == "train"]
        self.pictures = [p.picture() for p in self.photos]
        # Photos with a full label are few but teach the most, so they come up more often
        weight = np.array([3.0 if np.isfinite(p.fraction) else 1.0 for p in self.photos])
        self.weight = weight / weight.sum()
        self.before = self.rng.bit_generator.state  # the dice before the last batch, to draw it again after a stop

    def next(self) -> tuple[Tensor, Tensor, Tensor]:
        self.before = self.rng.bit_generator.state
        pictures, points, fraction = self.drawn.take(self.rng.integers(len(self.drawn), size=BATCH - self.real))
        if self.real:
            chosen = self.rng.choice(len(self.photos), self.real, p=self.weight)
            cut = [
                photos.crop(self.photos[i], self.pictures[i], photos.random_view(self.photos[i], self.rng))
                for i in chosen
            ]
            pictures = np.concatenate((pictures, np.stack([c[0] for c in cut])))
            points = np.concatenate((points, np.stack([c[1] for c in cut])))
            fraction = np.concatenate((fraction, np.array([self.photos[i].fraction for i in chosen], np.float32)))
        return (
            torch.from_numpy(pictures),
            torch.from_numpy(points),
            torch.from_numpy(fraction.astype(np.float32)),
        )


def _vary(picture: Tensor) -> Tensor:
    """Other light and colours, made on the graphics chip so that it costs almost nothing."""
    n, device = picture.shape[0], picture.device
    bright = 1 + (torch.rand(n, 1, 1, 1, device=device) - 0.5) * 0.5
    colour = 1 + (torch.rand(n, 3, 1, 1, device=device) - 0.5) * 0.25
    middle = picture.mean((1, 2, 3), keepdim=True)
    contrast = 1 + (torch.rand(n, 1, 1, 1, device=device) - 0.5) * 0.6
    out = ((picture - middle) * contrast + middle) * bright * colour
    grey = (torch.rand(n, 1, 1, 1, device=device) < 0.1).float()
    out = out * (1 - grey) + out.mean(1, keepdim=True) * grey
    return (out + torch.randn_like(out) * 0.02 * torch.rand(n, 1, 1, 1, device=device)).clamp(0, 1)


def _save(state: dict[str, Any], file: Path) -> None:
    """Writes beside the old file first, so that a stop in the middle never leaves half a file."""
    part = file.with_suffix(".part")
    with part.open("wb") as f:
        torch.save(state, f)
        f.flush()
        os.fsync(f.fileno())
    part.replace(file)


def _dice(device: torch.device) -> Tensor:
    return torch.mps.get_rng_state() if device.type == "mps" else torch.get_rng_state()


def _set_dice(device: torch.device, state: Tensor) -> None:
    (torch.mps.set_rng_state if device.type == "mps" else torch.set_rng_state)(state)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backbone", choices=BACKBONES)
    parser.add_argument("--steps", type=int, default=3500)
    parser.add_argument("--real", type=int, default=REAL, help="real photos in each batch of 64; 0 = drawings only")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--name", default="")
    parser.add_argument("--save-every", type=int, default=250, help="steps between two saved states")
    args = parser.parse_args()
    torch.manual_seed(args.seed)
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    model = GaugeReader(args.backbone).to(device)
    old = [p for n, p in model.named_parameters() if n.startswith("backbone.")]
    new = [p for n, p in model.named_parameters() if not n.startswith("backbone.")]
    rate = 5e-5 if "dino" in args.backbone else 2e-4
    adam = torch.optim.AdamW([{"params": old, "lr": rate}, {"params": new, "lr": 1e-3}], weight_decay=0.05)

    def pace(step: int) -> float:
        return min(1.0, (step + 1) / 250) * 0.5 * (1 + math.cos(math.pi * step / args.steps))

    plan = torch.optim.lr_scheduler.LambdaLR(adam, pace)
    smooth = copy.deepcopy(model).eval()  # an average of the last weights is steadier than the last ones
    batches = Batches(args.seed, args.real)
    name = args.name or args.backbone
    folder = paths.RUNS / "reader" / name
    folder.mkdir(parents=True, exist_ok=True)
    log: list[dict[str, Any]] = []
    started = time.time()
    sums: dict[str, float] = {}
    first, saved = 0, folder / "state.ckpt"
    settings = [args.backbone, args.steps, args.real, args.seed]
    if saved.exists():
        state = torch.load(saved, map_location="cpu", weights_only=False)
        if state["settings"] != settings:
            raise SystemExit(f"{saved} belongs to another training: {state['settings']}")
        for part, key in ((model, "model"), (smooth, "smooth"), (adam, "adam"), (plan, "plan")):
            part.load_state_dict(state[key])
        batches.rng.bit_generator.state = state["batches"]
        _set_dice(device, state["dice"])
        first, log, sums = state["step"], state["log"], state["sums"]
        started -= state["seconds"]
        print(json.dumps({"continues_after_step": first}), flush=True)
    with ThreadPoolExecutor(1) as helper:  # makes the next batch while the chip works on this one
        waiting = helper.submit(batches.next)
        for step in range(first, args.steps):
            pictures, points, fraction = waiting.result()
            waiting = helper.submit(batches.next)
            seen = _vary(pictures.to(device).permute(0, 3, 1, 2).float() / 255)
            total, parts = loss(model(seen), points.to(device), fraction.to(device))
            adam.zero_grad(set_to_none=True)
            total.backward()  # type: ignore[no-untyped-call]
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            adam.step()
            plan.step()
            keep = min(0.998, (step + 1) / (step + 20))
            with torch.no_grad():
                for a, b in zip(smooth.parameters(), model.parameters(), strict=True):
                    a.lerp_(b, 1 - keep)
            for k, v in parts.items():
                sums[k] = sums.get(k, 0) + v
            if (step + 1) % 100 == 0:
                line = {
                    "step": step + 1,
                    "seconds": round(time.time() - started),
                    **{k: round(v / 100, 4) for k, v in sums.items()},
                }
                sums = {}
                if (step + 1) % 500 == 0 or step + 1 == args.steps:
                    line.update(mean_reading_error(smooth, device))
                    torch.save({"backbone": args.backbone, "model": smooth.state_dict()}, folder / "model.ckpt")
                log.append(line)
                print(json.dumps(line), flush=True)
            if (step + 1) % args.save_every == 0 and step + 1 < args.steps:
                waiting.result()  # the next batch is drawn, so `before` holds the dice from which to draw it again
                state = {
                    "settings": settings,
                    "step": step + 1,
                    "seconds": time.time() - started,
                    "model": model.state_dict(),
                    "smooth": smooth.state_dict(),
                    "adam": adam.state_dict(),
                    "plan": plan.state_dict(),
                    "batches": batches.before,
                    "dice": _dice(device),
                    "log": log,
                    "sums": sums,
                }
                _save(state, saved)
    facts = {
        "backbone": BACKBONES[args.backbone].name,
        "parameters": sum(p.numel() for p in model.parameters()),
        "steps": args.steps,
        "batch": BATCH,
        "real_in_batch": args.real,
        "seed": args.seed,
        "minutes": round((time.time() - started) / 60, 1),
        "log": log,
    }
    (folder / "training.json").write_text(json.dumps(facts, indent=1))
    saved.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
