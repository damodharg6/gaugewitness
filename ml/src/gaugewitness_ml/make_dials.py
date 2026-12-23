"""Draws the training gauges once and keeps them, so every model learns from exactly the same pictures."""

import argparse
import multiprocessing as mp
import time

import cv2
import numpy as np
from gaugewitness_plant.dials import OUT, draw_dial

from gaugewitness_ml import paths

PART = 2000
FOLDER = paths.DATA / "gauges" / "drawn"
SETS = {"train": (56_000, 1), "check": (2_000, 2), "test": (4_000, 3)}


def _part(job: tuple[str, int, int]) -> str:
    name, number, seed = job
    target = FOLDER / f"{name}-{number:03d}.npz"
    if target.exists():
        return f"{target.name} was there"
    pictures = np.empty((PART, OUT, OUT, 3), np.uint8)
    points, fraction, hidden = (
        np.empty((PART, 7, 2), np.float32),
        np.empty(PART, np.float32),
        np.empty((PART, 7), bool),
    )
    for i in range(PART):
        # One generator per picture: the result does not depend on how the work was divided
        s = draw_dial(np.random.default_rng((seed, number * PART + i)))
        pictures[i], points[i], fraction[i], hidden[i] = s.picture, s.points, s.fraction, s.hidden
    np.save(target.with_suffix(".npy"), pictures)
    np.savez(target.with_suffix(".part.npz"), points=points, fraction=fraction, hidden=hidden)
    target.with_suffix(".part.npz").rename(target)
    return target.name


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--sets", nargs="+", default=list(SETS))
    args = parser.parse_args()
    FOLDER.mkdir(parents=True, exist_ok=True)
    jobs = [(n, i, SETS[n][1]) for n in args.sets for i in range(SETS[n][0] // PART)]
    started = time.time()
    # Each worker uses one core. Without this, OpenCV starts eight threads in each of them.
    with mp.Pool(args.workers, initializer=cv2.setNumThreads, initargs=(1,)) as pool:
        for i, done in enumerate(pool.imap(_part, jobs), 1):
            print(f"{i}/{len(jobs)} {done} {time.time() - started:.0f} s", flush=True)


if __name__ == "__main__":
    main()
