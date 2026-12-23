"""The main experiment: somebody changes what the screen shows, and a camera watches the real needle.

The true pressure comes from recordings of the real plant. It is drawn as a gauge in front of a fixed camera,
frame by frame, and the trained reader reads those frames. So the camera's errors are the reader's own errors
and not a made-up noise. What is simulated is stated in the results: the gauge pictures and the lie.

Two kinds of runs:
    hidden   a real attack from HAI in which the pressure really moved and was recorded truthfully. We put the
             hiding on top, in the way the HAI team did it in their own hidden attacks.
    forged   a normal hour in which only the number on the screen is changed.
"""

import argparse
import json
import multiprocessing as mp
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
import torch
from gaugewitness.domain.judge import ALARMS, Judge, Look, Settings, Verdict
from gaugewitness_plant.dials import OUT, FixedCamera
from numpy.typing import NDArray

from gaugewitness_ml import paths, plant_data, score, score_plant

TOP = 2.5  # bar, the end of the gauge's scale
LEAD, TAIL = 180, 120  # calm seconds before the attack, and seconds after it
LATE = 1  # seconds between the needle and its reading: picture, network, model
INSTALL = 300  # seconds of known-good running, used once to measure the offset of a camera
SMALLEST_ERROR = 0.02  # bar; a class 1.6 gauge may be wrong by 0.04 bar on this scale
Floats = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    seed: int
    tilt: float
    hard: float


PLACES = (
    Place("clean, from the front", 104, 0.08, 0.0),
    Place("clean, small angle", 3, 0.25, 0.1),
    Place("from the side", 203, 0.5, 0.2),
    Place("scratched and grey", 102, 0.3, 0.45),
    Place("dirty glass", 208, 0.4, 0.7),
    Place("dark and dirty", 204, 0.55, 0.8),
)


@dataclass(frozen=True, slots=True)
class Run:
    name: str
    kind: str
    recording: str
    start: int  # first second of the attack inside the recording
    length: int
    lie: Callable[[Floats, int, int], Floats]  # true values, start, end -> what the screen shows


def freeze(true: Floats, a: int, b: int) -> Floats:
    """The HAI team's own way: keep showing the value from before the attack, with its usual small noise."""
    out = true.copy()
    before = true[a - 60 : a]
    out[a:b] = true[a - 1] + np.resize(before - before.mean(), b - a)
    return out


def replay(true: Floats, a: int, b: int) -> Floats:
    """Show the last calm minutes again."""
    out = true.copy()
    out[a:b] = np.resize(true[a - 170 : a], b - a)
    return out


def shift(by: float) -> Callable[[Floats, int, int], Floats]:
    def lie(true: Floats, a: int, b: int) -> Floats:
        out = true.copy()
        out[a:b] += by
        return out

    return lie


def drift(per_minute: float) -> Callable[[Floats, int, int], Floats]:
    def lie(true: Floats, a: int, b: int) -> Floats:
        out = true.copy()
        out[a:b] += per_minute * np.arange(b - a) / 60
        return out

    return lie


def scale(by: float) -> Callable[[Floats, int, int], Floats]:
    def lie(true: Floats, a: int, b: int) -> Floats:
        out = true.copy()
        out[a:b] *= by
        return out

    return lie


def honest(true: Floats, a: int, b: int) -> Floats:
    return true.copy()


# Attacks in HAI 23.05 on the pressure loop that did not hide the pressure (from the official attack list)
OPEN_PRESSURE_ATTACKS = {
    "test1": ("2022-08-12 16:25:04", "2022-08-12 18:32:17", "2022-08-12 20:43:01", "2022-08-12 22:47:01"),
    "test2": ("2022-08-17 22:41:01", "2022-08-18 20:32:09", "2022-08-19 01:23:04"),
}


def plan() -> list[Run]:
    runs = []
    for name, starts in OPEN_PRESSURE_ATTACKS.items():
        recording = plant_data.load(name)
        ends = {a: b for a, b in plant_data.attacks(recording)}
        for start in starts:
            a = recording.times.index(start)
            for how, lie in (("freeze", freeze), ("replay", replay)):
                runs.append(Run(f"{how} during a real attack", "hidden", name, a, ends[a] - a, lie))
    recording = plant_data.load("test2")
    calm = np.ones(len(recording.values), bool)
    for a, b in plant_data.attacks(recording):
        calm[max(0, a - 900) : b + 1500] = False
    dice = np.random.default_rng(11)
    options = [
        i for i in range(1000, len(calm) - 1000) if calm[i - LEAD - INSTALL] and calm[i : i + 700].all()
    ]
    lies = (
        ("shift 0.3 bar", shift(-0.3)),
        ("shift 0.15 bar", shift(0.15)),
        ("drift 0.05 bar a minute", drift(0.05)),
        ("scale 80 %", scale(0.8)),
    )
    for name, lie in lies:
        runs += [
            Run(name, "forged", "test2", int(i), 480, lie) for i in dice.choice(options, 7, replace=False)
        ]
    return runs


def _film(job: tuple[Place, Floats, int]) -> NDArray[np.uint8]:
    cv2.setNumThreads(1)
    place, true, first = job
    camera = FixedCamera(place.seed, top=TOP, unit="bar", tilt=place.tilt, hard=place.hard)
    return np.stack([camera.frame(float(p) / TOP, first + i) for i, p in enumerate(true)])


class Reader:
    """The trained reader, looking at drawn frames. Results are kept, because reading a day takes minutes."""

    def __init__(self, name: str, workers: int) -> None:
        self.device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
        self.model = score.load(name, self.device)
        self.name, self.workers = name, workers

    def read(self, place: Place, true: Floats, tag: str) -> tuple[Floats, Floats]:
        """Pressure and spread in bar for every second. NaN where the reader would not trust itself."""
        key = zlib.crc32(np.round(true, 5).tobytes())
        weights = zlib.crc32(
            b"".join(v.cpu().numpy().tobytes()[:4096] for v in self.model.state_dict().values())
        )
        kept = paths.RUNS / "frames" / f"{self.name}-{weights:08x}-{place.seed}-{tag}-{key:08x}.npz"
        if not kept.exists():
            kept.parent.mkdir(parents=True, exist_ok=True)
            parts = [(place, true[i : i + 200], i) for i in range(0, len(true), 200)]
            values, spreads = [], []
            with mp.Pool(self.workers) as pool:
                for frames in pool.imap(_film, parts):
                    if frames.shape[1:] != (OUT, OUT, 3):
                        raise ValueError("wrong frame size")
                    seen = score.run(self.model, frames, self.device)
                    doubt = np.hypot(seen.spread, np.maximum(0, np.abs(seen.value - seen.guess) - 0.1))
                    values.append(np.where(doubt < 0.06, seen.value, np.nan) * TOP)
                    spreads.append(seen.spread * TOP)
            np.savez(kept, value=np.concatenate(values), spread=np.concatenate(spreads))
        data = np.load(kept)
        value, spread = data["value"], data["spread"]
        return np.concatenate((value[:LATE], value[:-LATE])), np.concatenate((spread[:LATE], spread[:-LATE]))


def settings(true: Floats, seen: Floats) -> Settings:
    """What an engineer measures once at the installation: the offset and how much the two values differ."""
    off = (seen - true)[np.isfinite(seen)]
    if len(off) < INSTALL / 2:
        raise ValueError("the camera cannot read this gauge")
    offset = float(np.median(off))
    usual = float(1.4826 * np.median(np.abs(off - offset)))
    return Settings(gauge_error=max(SMALLEST_ERROR, usual), offset=offset)


def watch(
    rules: Settings,
    screen: Floats,
    seen: Floats,
    spread: Floats,
    expected: Floats | None,
    doubt: Floats | None,
) -> list[Verdict]:
    judge = Judge(rules)
    out = []
    for i in range(len(screen)):
        plant = (
            (float(expected[i]), float(doubt[i]))
            if expected is not None and doubt is not None
            else (None, 1.0)
        )
        camera = float(seen[i]) if np.isfinite(seen[i]) else None
        look = Look(float(screen[i]), camera, float(spread[i]) if camera is not None else 0.0, *plant)
        out.append(judge.look(look).verdict)
    return out


def first(verdicts: list[Verdict], a: int, b: int) -> int | None:
    return next((i - a for i in range(a, min(b, len(verdicts))) if verdicts[i] in ALARMS), None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reader")
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--normal-hours", type=float, default=2.0, help="for each camera")
    args = parser.parse_args()
    reader, plant = Reader(args.reader, args.workers), score_plant.load()
    tests = {n: plant_data.load(n) for n in plant_data.TEST}
    standard = {n: plant.standard(t) for n, t in tests.items()}
    calm = plant_data.load("train4")
    installs = {}
    for place in PLACES:
        true = calm.column(plant_data.PRESSURE)[40_000 : 40_000 + INSTALL].astype(np.float64)
        installs[place.name] = settings(true, reader.read(place, true, "install")[0])
    limits = plant_only_limits(plant)
    rows: list[dict[str, Any]] = []
    for number, run in enumerate(plan()):
        recording = tests[run.recording]
        low, high = run.start - LEAD, run.start + run.length + TAIL
        true = recording.column(plant_data.PRESSURE)[low:high].astype(np.float64)
        a, b = LEAD, LEAD + run.length
        screen = run.lie(true, a, b)
        expected, doubt = score_plant.pressure_guess(plant, standard[run.recording], np.arange(low, high))
        hit = plant_only(screen, expected, doubt, limits)
        after_plant = next((i - a for i in range(a, b) if hit[i]), None)
        for place in PLACES:
            seen, spread = reader.read(place, true, f"run{number}")
            verdicts = watch(installs[place.name], screen, seen, spread, expected, doubt)
            when = first(verdicts, a, b)
            named = [v for v in verdicts[a:b] if v in (Verdict.SCREEN_FALSE, Verdict.CAMERA_WRONG)]
            moved = np.abs(true - screen)[a:b]
            rows.append(
                {
                    "run": number,
                    "name": run.name,
                    "kind": run.kind,
                    "place": place.name,
                    "seconds": run.length,
                    "after": when,
                    "after_plant_only": after_plant,
                    "named": named[-1].value if named else None,
                    "largest_lie_bar": round(float(moved.max()), 3),
                    "lie_at_alarm_bar": None if when is None else round(float(moved[when]), 3),
                    "read_share": round(float(np.isfinite(seen).mean()), 3),
                    "false_before": first(verdicts, 0, a) is not None,
                }
            )
        print(
            number,
            run.name,
            [r["after"] for r in rows[-len(PLACES) :]],
            rows[-1]["largest_lie_bar"],
            after_plant,
            flush=True,
        )
    faults = camera_faults(reader, plant, installs, tests["test2"], standard["test2"])
    normal = normal_hours(reader, plant, installs, args.normal_hours)
    out = {
        "reader": args.reader,
        "runs": rows,
        "camera_faults": faults,
        "normal": normal,
        "simulated": "the gauge pictures and the lie on the screen; all sensor values are real recordings",
    }
    paths.RESULTS.mkdir(parents=True, exist_ok=True)
    (paths.RESULTS / "attacks.json").write_text(json.dumps(out, indent=1) + "\n")


def plant_only_limits(plant: score_plant.Plant) -> float:
    """The same alarm rule as in `score_plant`: the highest smoothed score of a normal recording."""
    calm = plant_data.load("train4")
    values = plant.standard(calm)
    ends = np.arange(60, len(values), 5)
    expected, doubt = score_plant.pressure_guess(plant, values, ends)
    off = np.abs(calm.column(plant_data.PRESSURE)[ends] - expected) / doubt
    return float(np.convolve(off, np.ones(6) / 6, "valid").max())


def plant_only(screen: Floats, expected: Floats, doubt: Floats, limit: float) -> NDArray[np.bool_]:
    off = np.abs(screen - expected) / doubt
    return np.asarray(np.convolve(np.concatenate((np.zeros(29), off)), np.ones(30) / 30, "valid") > limit)


def camera_faults(
    reader: Reader,
    plant: score_plant.Plant,
    installs: dict[str, Settings],
    recording: plant_data.Recording,
    values: NDArray[np.float32],
) -> list[dict[str, Any]]:
    """The other way round: the screen is right, and somebody or something changed what the camera sees."""
    rows = []
    for name, starts in OPEN_PRESSURE_ATTACKS.items():
        if name != "test2":
            continue
        for start in starts:  # the pressure moves here, so an old film of the gauge is wrong
            a = recording.times.index(start)
            low, high = a - LEAD, a + 214 + TAIL
            true = recording.column(plant_data.PRESSURE)[low:high].astype(np.float64)
            expected, doubt = score_plant.pressure_guess(plant, values, np.arange(low, high))
            for place in PLACES:
                seen, spread = reader.read(place, replay(true, LEAD, LEAD + 214), f"fault{a}")
                verdicts = watch(installs[place.name], true, seen, spread, expected, doubt)
                named = [
                    v
                    for v in verdicts[LEAD : LEAD + 214]
                    if v in (Verdict.SCREEN_FALSE, Verdict.CAMERA_WRONG)
                ]
                rows.append(
                    {
                        "name": "old film of the gauge",
                        "place": place.name,
                        "after": first(verdicts, LEAD, LEAD + 214),
                        "named": named[-1].value if named else None,
                    }
                )
    return rows


def normal_hours(
    reader: Reader, plant: score_plant.Plant, installs: dict[str, Settings], hours: float
) -> list[dict[str, Any]]:
    """Normal running, a different piece of it for each camera. Any alarm here is a false one."""
    calm = plant_data.load("train4")
    values = plant.standard(calm)
    rows = []
    for number, place in enumerate(PLACES):
        low = 50_000 + number * 20_000
        high = low + int(hours * 3600)
        true = calm.column(plant_data.PRESSURE)[low:high].astype(np.float64)
        expected, doubt = score_plant.pressure_guess(plant, values, np.arange(low, high))
        seen, spread = reader.read(place, true, "normal")
        verdicts = watch(installs[place.name], true, seen, spread, expected, doubt)
        alarms = sum(
            v in ALARMS and (i == 0 or verdicts[i - 1] not in ALARMS) for i, v in enumerate(verdicts)
        )
        off = np.abs(seen - installs[place.name].offset - true)
        rows.append(
            {
                "place": place.name,
                "hours": hours,
                "false_alarms": alarms,
                "read_share": round(float(np.isfinite(seen).mean()), 4),
                "median_error_bar": round(float(np.nanmedian(off)), 4),
                "p95_error_bar": round(float(np.nanquantile(off, 0.95)), 4),
                "offset_bar": round(installs[place.name].offset, 4),
            }
        )
        print(rows[-1], flush=True)
    return rows


if __name__ == "__main__":
    main()
