"""Scores a gauge reader on drawn gauges and on real photos it has never seen."""

import argparse
import json
from dataclasses import dataclass
from typing import Any

import numpy as np
import torch
from gaugewitness.domain.geometry import UnreadableDialError, from_rows, read_dial, reading_spread
from numpy.typing import NDArray

from gaugewitness_ml import make_dials, paths, photos
from gaugewitness_ml.reader import BACKBONES, GaugeReader

Values = NDArray[np.float64]
NOT_READ = np.nan


@dataclass(frozen=True, slots=True)
class Results:
    value: Values  # the reading as a share of the scale; NaN if the points made no sense
    spread: Values  # how far off the model thinks it may be
    guess: Values  # the second opinion
    points: NDArray[np.float32]


Marks = tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.float32]]


def marks(model: torch.nn.Module, pictures: NDArray[np.uint8], device: torch.device, batch: int = 100) -> Marks:
    """What the network says about each picture: seven points, how sure it is of each, and its second opinion."""
    points, spreads, guesses = [], [], []
    with torch.no_grad():
        for i in range(0, len(pictures), batch):
            seen = torch.from_numpy(np.asarray(pictures[i : i + batch])).to(device).permute(0, 3, 1, 2).float() / 255
            out = model(seen)
            points.append(out.points.cpu().numpy())
            spreads.append(out.spread.cpu().numpy())
            guesses.append(out.guess.cpu().numpy())
    return np.concatenate(points), np.concatenate(spreads), np.concatenate(guesses)


def run(model: torch.nn.Module, pictures: NDArray[np.uint8], device: torch.device, batch: int = 100) -> Results:
    marked, doubt, guesses = marks(model, pictures, device, batch)
    value, spread = np.full(len(marked), NOT_READ), np.full(len(marked), NOT_READ)
    for i, (rows, sigma) in enumerate(zip(marked.tolist(), doubt.tolist(), strict=True)):
        try:
            dial = from_rows(rows)
            value[i], spread[i] = read_dial(dial), reading_spread(dial, sigma)
        except UnreadableDialError:
            continue
    return Results(value, spread, guesses.astype(np.float64), marked)


def drawn(name: str, limit: int | None = None) -> tuple[NDArray[np.uint8], Values]:
    from gaugewitness_ml.train_reader import Drawn  # here, because training also uses this file

    data = Drawn(name)
    rows = np.arange(min(limit or len(data), len(data)))
    pictures, _, fraction = data.take(rows)
    return pictures, fraction.astype(np.float64)


def real(split: photos.Split) -> tuple[NDArray[np.uint8], Values, list[photos.Photo]]:
    chosen = [p for p in photos.load() if p.split == split and np.isfinite(p.fraction)]
    cut = [photos.crop(p, p.picture(), photos.straight_view(p))[0] for p in chosen]
    return np.stack(cut), np.array([p.fraction for p in chosen]), chosen


def on_marked_scale(chosen: list[photos.Photo], tips: NDArray[np.float32] | None) -> Values:
    """The reading if a person has marked the needle's centre and both ends of the scale, as for a mounted camera.

    `tips` are the needle tips that the network found. Without them the person's own tip is used: that shows how
    good a reading from these marks can be at all.
    """
    out = np.full(len(chosen), NOT_READ)
    for i, p in enumerate(chosen):
        placed = photos.crop(p, np.zeros((4, 4, 3), np.uint8), photos.straight_view(p))[1]
        pivot, first, last = placed[0], placed[2], placed[6]
        tip = placed[1] if tips is None else tips[i]

        def turn(point: NDArray[np.float32], pivot: NDArray[np.float32] = pivot) -> float:
            return float(np.arctan2(point[1] - pivot[1], point[0] - pivot[0]))

        full = 2 * np.pi
        length = (turn(last) - turn(first)) % full
        if length < 0.35:
            length = full  # kitchen scales: the end of the scale is its beginning
        needle = (turn(tip) - turn(first)) % full
        if needle > length + (full - length) / 2 or (length == full and needle > 0.98 * full):
            needle -= full
        out[i] = needle / length
    return out


def summary(value: Values, truth: Values) -> dict[str, float]:
    off = np.abs(value - truth)
    off = np.where(np.isfinite(off), off, 1.0)  # not read counts as completely wrong
    return {
        "pictures": len(off),
        "median": round(float(np.median(off)), 4),
        "p90": round(float(np.quantile(off, 0.9)), 4),
        "within_1": round(float((off <= 0.01).mean()), 4),
        "within_2": round(float((off <= 0.02).mean()), 4),
        "within_5": round(float((off <= 0.05).mean()), 4),
    }


def mean_reading_error(model: GaugeReader, device: torch.device) -> dict[str, float]:
    """A quick look during training, only on the check sets."""
    pictures, truth = drawn("check", 400)
    a = summary(run(model, pictures, device).value, truth)
    pictures, truth, _ = real("check")
    b = summary(run(model, pictures, device).value, truth)
    return {
        "drawn_median": a["median"],
        "drawn_within_2": a["within_2"],
        "real_median": b["median"],
        "real_within_5": b["within_5"],
    }


def load(name: str, device: torch.device) -> GaugeReader:
    saved = torch.load(paths.RUNS / "reader" / name / "model.ckpt", map_location="cpu", weights_only=True)
    model = GaugeReader(saved["backbone"], pretrained=False)
    model.load_state_dict(saved["model"])
    return model.to(device).eval()


def trusted_curve(result: Results, truth: Values) -> list[dict[str, float]]:
    """If the model may refuse its most doubtful pictures, how good are the ones it keeps?"""
    doubt = np.where(np.isfinite(result.spread), np.hypot(result.spread, result.value - result.guess), np.inf)
    order = np.argsort(doubt)
    curve = []
    for share in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5):
        kept = order[: round(len(order) * share)]
        curve.append({"kept": share, **summary(result.value[kept], truth[kept])})
    return curve


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    flat, flat_truth = drawn("test")
    seen, truth, chosen = real("test")
    moved = truth > 0.03
    out: dict[str, Any] = {
        "taught_with": {
            "drawn": make_dials.SETS["train"][0],
            "photos": sum(p.split == "train" for p in photos.load()),
        },
        "always_zero": {
            "real": summary(np.zeros_like(truth), truth),
            "real_moved": summary(np.zeros(moved.sum()), truth[moved]),
        },
        "always_middle": {"real": summary(np.full_like(truth, 0.5), truth)},
        # The best that any reader could reach with these photos: a person marked all points
        "marked_by_a_person": {
            "real": summary(on_marked_scale(chosen, None), truth),
            "real_moved": summary(on_marked_scale(chosen, None)[moved], truth[moved]),
        },
        "models": {},
    }
    for name in args.names:
        model = load(name, device)
        a, b = run(model, flat, device), run(model, seen, device)
        facts = json.loads((paths.RUNS / "reader" / name / "training.json").read_text())
        marked = on_marked_scale(chosen, b.points[:, 1])
        out["models"][name] = {
            "backbone": facts["backbone"],
            "parameters": facts["parameters"],
            "minutes": facts["minutes"],
            "transformer": BACKBONES[
                next(k for k, v in BACKBONES.items() if v.name == facts["backbone"])
            ].transformer,
            "drawn": summary(a.value, flat_truth),
            "real": summary(b.value, truth),
            "real_moved": summary(b.value[moved], truth[moved]),
            "real_marked_scale": summary(marked, truth),
            "real_marked_scale_moved": summary(marked[moved], truth[moved]),
            "real_guess": summary(b.guess, truth),
            "real_trusted": trusted_curve(b, truth),
            "drawn_trusted": trusted_curve(a, flat_truth),
        }
        rows = [
            {
                "photo": p.name,
                "truth": round(float(t), 4),
                "value": None if not np.isfinite(v) else round(float(v), 4),
                "spread": None if not np.isfinite(s) else round(float(s), 4),
            }
            for p, t, v, s in zip(chosen, truth, b.value, b.spread, strict=True)
        ]
        (paths.RUNS / "reader" / name / "real-test.json").write_text(json.dumps(rows, indent=0))
        print(name, json.dumps(out["models"][name]["real"]), json.dumps(out["models"][name]["drawn"]))
    paths.RESULTS.mkdir(parents=True, exist_ok=True)
    (paths.RESULTS / "reader.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
