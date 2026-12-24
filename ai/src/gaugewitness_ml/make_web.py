"""Writes the files of the website's control room: camera views, the plant recording and shared test values.

The website repeats the geometry, the judge, the attacks and the plain report in TypeScript. `vectors.json`
holds inputs and results of the Python code, and a test checks that TypeScript gives the same.
"""

import json
from pathlib import Path
from typing import Any

import numpy as np
from gaugewitness.adapters.advice import load_passages
from gaugewitness.domain.geometry import from_rows, read_dial, reading_spread
from gaugewitness.domain.judge import Judge, Look, Settings, Verdict
from gaugewitness.domain.report import HEADLINES, Facts, what_happened
from gaugewitness.domain.trust import Face, settle
from gaugewitness.domain.words import WordSearch, words
from gaugewitness_plant.dials import FixedCamera, draw_dial
from gaugewitness_plant.story import Story
from gaugewitness_plant.tamper import Lie, ScreenAttack
from PIL import Image

from gaugewitness_ml import paths, plant_data
from gaugewitness_ml.make_story import TARGET as STORY

LIVE = paths.CODE / "frontend" / "public" / "live"
VECTORS = paths.CODE / "frontend" / "src" / "core" / "vectors.json"
SIZE = 560
WALL = (126, 158, 138)
VIEWS: tuple[dict[str, Any], ...] = (
    {"id": "clean", "name": "Clean glass, from the front", "seed": 386, "tilt": 0.12, "hard": 0.0, "noise": 3},
    {"id": "side", "name": "Seen from the side", "seed": 357, "tilt": 0.75, "hard": 0.1, "noise": 5},
    {"id": "dirty", "name": "Dirty glass", "seed": 386, "tilt": 0.3, "hard": 0.75, "noise": 9},
)


def cameras() -> None:
    for view in VIEWS:
        tilt, hard = float(view["tilt"]), float(view["hard"])
        camera = FixedCamera(int(view["seed"]), top=2.5, unit="bar", tilt=tilt, hard=hard, wall=WALL)
        layers = camera.layers(SIZE, washed=hard == 0)
        Image.fromarray(layers.dial).save(LIVE / f"{view['id']}.webp", quality=88, method=6)
        Image.fromarray(layers.glass, "RGBA").save(LIVE / f"{view['id']}-glass.webp", quality=80, method=6)
        facts = {"id": view["id"], "name": view["name"], "noise": view["noise"], **layers.recipe()}
        (LIVE / f"{view['id']}.json").write_text(json.dumps(facts))


def recording() -> None:
    """The story as 16-bit numbers: small to download and exact enough (one part in 60,000 of each range)."""
    story = Story.load(STORY)
    low, high = story.values.min(0), story.values.max(0)
    step = np.where(high > low, (high - low) / 60_000, 1.0)
    (LIVE / "story.bin").write_bytes(np.round((story.values - low) / step).astype("<u2").tobytes())
    facts = {
        "sensors": story.sensors,
        "seconds": len(story.values),
        "low": low.tolist(),
        "step": step.tolist(),
        "calmEnd": story.calm_end,
        "pushStart": story.push_start,
        "pushEnd": story.push_end,
        "note": story.note,
    }
    (LIVE / "story.json").write_text(json.dumps(facts))


def hidden() -> None:
    """Attack AP02 of the test recording: the number that the screen showed while the real pressure was hidden."""
    recording = plant_data.load("test1")
    start = recording.times.index("2022-08-12 17:35:01")
    low, step = -60, 3
    values = recording.column(plant_data.PRESSURE)[start + low : start + 330 : step].astype(float)
    jump = int(np.argmax(np.diff(values)))
    facts = {"from": low, "step": step, "shown": low + jump * step, "values": values.round(3).tolist()}
    (paths.CODE / "frontend" / "src" / "landing" / "hidden.json").write_text(json.dumps(facts) + "\n")
    print("hidden for", facts["shown"], "s, then", facts["values"][jump : jump + 3])


def _dials(dice: np.random.Generator) -> list[dict[str, Any]]:
    out = []
    for i in range(24):
        points = draw_dial(np.random.default_rng((5, i))).points.astype(float).round(6).tolist()
        spread = dice.uniform(0.001, 0.02, 7).round(6).tolist()
        dial = from_rows(points)
        out.append(
            {"points": points, "spread": spread, "value": read_dial(dial), "sigma": reading_spread(dial, spread)}
        )
    return out


def _marked(dice: np.random.Generator) -> dict[str, Any]:
    """One mounted camera: the marks of the installation, then readings, also from a camera that was moved."""
    clean = draw_dial(np.random.default_rng((5, 3))).points.astype(float)
    installs = [(clean + dice.normal(0, 0.004, clean.shape)).round(6).tolist() for _ in range(9)]
    face = Face.learn(installs)
    looks: list[dict[str, Any]] = []
    for i in range(24):
        rows = clean + dice.normal(0, 0.006, clean.shape)
        turn = dice.uniform(0, 2 * np.pi)
        rows[1] = clean[0] + 0.3 * np.array([np.cos(turn), np.sin(turn)])
        rows += (i % 6 == 5) * 0.09  # moved
        points, spread = rows.round(6).tolist(), dice.uniform(0.001, 0.02, 7).round(6).tolist()
        guess = round(float(dice.uniform(0, 1)), 6)
        for second in (guess, (settle(points, spread, 0.5, face) or (0.5,))[0]):
            looks.append(
                {"points": points, "spread": spread, "guess": second, "read": settle(points, spread, second, face)}
            )
    if not any(k["read"] for k in looks) or all(k["read"] for k in looks):
        raise ValueError("the readings must hold good and refused ones")
    return {"installs": installs, "face": face.points, "looks": looks}


def _judged(dice: np.random.Generator) -> list[dict[str, Any]]:
    """Runs that reach every verdict: a lie, a wrong camera, no plant model, a blind and a standing camera."""

    def noisy(values: np.ndarray[Any, np.dtype[np.float64]], by: float) -> list[float]:
        return [round(float(v), 5) for v in values + dice.normal(0, by, len(values))]

    flat, rise = np.full(160, 1.14), 1.14 + np.concatenate((np.zeros(40), np.linspace(0, 0.4, 60), np.full(60, 0.4)))
    back = np.concatenate((rise[:100], np.full(60, 1.14)))
    none: list[float | None] = [None] * 160
    runs: list[tuple[list[float], list[float | None], list[float | None], bool]] = [
        (noisy(flat, 0.004), [*noisy(back, 0.01)], [*noisy(back, 0.05)], False),
        (noisy(rise, 0.004), [*noisy(flat, 0.01)], [*noisy(rise, 0.05)], False),
        (noisy(flat, 0.004), [*noisy(rise, 0.01)], none, False),
        (noisy(flat, 0.004), [*noisy(flat[:60], 0.01), *([None] * 60), *noisy(flat[:40], 0.01)], none, False),
        (noisy(flat, 0.004), [*noisy(flat, 0.0)], none, True),
    ]
    out: list[dict[str, Any]] = []
    for screen, camera, plant, same in runs:
        settings = Settings(gauge_error=0.02, offset=0.01)
        judge, rows = Judge(settings), []
        for i in range(160):
            seen = camera[i]
            look = Look(
                screen[i], seen, 0.01 if seen is not None else 0.0, plant[i], 0.06, same_picture=same and i > 50
            )
            o = judge.look(look)
            rows.append(
                [
                    screen[i],
                    seen,
                    plant[i],
                    int(look.same_picture),
                    o.verdict.value,
                    o.difference,
                    o.pressure,
                    o.belief,
                ]
            )
        out.append({"gaugeError": 0.02, "offset": 0.01, "sigma": 0.01, "plantSigma": 0.06, "rows": rows})
    if {r[4] for run in out for r in run["rows"]} != {v.value for v in Verdict}:
        raise ValueError("the runs do not reach every verdict")
    return out


def _lies(dice: np.random.Generator) -> list[dict[str, Any]]:
    past = (1.1 + dice.normal(0, 0.01, 200)).round(5).tolist()
    out = []
    for kind, amount in ((Lie.FREEZE, 0.0), (Lie.REPLAY, 0.0), (Lie.SHIFT, -0.3), (Lie.DRIFT, 0.1), (Lie.SCALE, 0.8)):
        lie = ScreenAttack.begin(kind, past, amount)
        shown = [lie.show(1.1 + 0.002 * i, i) for i in range(0, 400, 7)]
        out.append({"kind": kind.value, "amount": amount, "past": past, "shown": shown})
    return out


def vectors() -> None:
    dice = np.random.default_rng(2)
    passages = load_passages(paths.CODE / "ai" / "advice" / "passages.json")
    search = WordSearch([f"{p.title}. {p.text}" for p in passages])
    asked = [
        "Which position should the mode switch be in?",
        "T0832 manipulation of view",
        "backups of PLCs",
        "banana",
    ]
    texts = []
    for verdict in HEADLINES:
        facts = Facts("Boiler", "P1_PIT01", "bar", verdict, 1.137, 1.552, 1.5, 0.06, "10:04:31")
        texts.append({"verdict": verdict.value, "what": what_happened(facts)})
    out = {
        "dials": _dials(dice),
        "marked": _marked(dice),
        "judged": _judged(dice),
        "lies": _lies(dice),
        "reports": texts,
        "words": [{"text": q, "words": words(q), "best": [passages[i].id for i in search.best(q, 5)]} for q in asked],
    }
    VECTORS.parent.mkdir(parents=True, exist_ok=True)
    VECTORS.write_text(json.dumps(out) + "\n")


def main() -> None:
    LIVE.mkdir(parents=True, exist_ok=True)
    cameras()
    vectors()
    if Path(STORY).exists():
        recording()
    for file in sorted(LIVE.iterdir()):
        print(file.name, file.stat().st_size // 1000, "kB")


if __name__ == "__main__":
    main()
