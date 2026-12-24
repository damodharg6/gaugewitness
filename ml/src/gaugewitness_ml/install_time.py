"""How long must a new camera be compared with the screen? Tried on the demo plant with the trained reader.

    python -m gaugewitness_ml.install_time

The calm minutes of the demo run in a loop. For each length, the installation starts at ten places of the loop.
Then the plant runs calmly for two loops, and every alarm in them is false. Writes ml/results/install.json.
"""

import json

import numpy as np
from gaugewitness.adapters.models import OnnxGaugeReader, OnnxPlantModel, open_picture
from gaugewitness.domain.judge import ALARMS, Judge, Look
from gaugewitness.domain.trust import settle
from gaugewitness.ports import Expected
from gaugewitness.services.config import Site
from gaugewitness.services.install import Pair, measure
from gaugewitness_plant.dials import FixedCamera
from gaugewitness_plant.plant import TOP, WATCHED, Plant
from gaugewitness_plant.simulator import Config
from gaugewitness_plant.story import Story

from gaugewitness_ml import paths

LENGTHS = (60, 120, 300)
STARTS = 10
LATE = 1  # seconds between the needle and its reading
NEW = Site(name="Demo", tag=WATCHED, unit="bar", high=TOP, gauge_error=1)


def quiet(site: Site, loop: list[Pair], expected: list[Expected]) -> bool:
    """Two calm loops with this installation: did nobody get blamed?"""
    face, judge, count = site.marked(), Judge(site.judge()), len(loop)
    read = [settle(p.seen.points, p.seen.spread, p.seen.guess, face) for p in loop]
    for i in range(2 * count):
        at, seen = i % count, read[(i - LATE) % count]
        camera, sigma = (None, 0.0) if seen is None else (seen[0] * TOP, seen[1] * TOP)
        look = Look(loop[at].screen, camera, sigma, expected[at].value, expected[at].sigma)
        if judge.look(look).verdict in ALARMS:
            return False
    return True


def main() -> None:
    demo = Config()
    camera = FixedCamera(demo.camera_seed, top=TOP, unit="bar", tilt=demo.camera_tilt, hard=demo.camera_dirt)
    story = Story.load(demo.story)
    reader = OnnxGaugeReader(paths.CODE / "models" / "reader.onnx")
    model = OnnxPlantModel(paths.CODE / "models" / "plant.onnx", paths.CODE / "models" / "plant.json")
    plant, loop, rows = Plant(story, camera), [], []
    for _ in range(story.calm_end):
        loop.append(Pair(reader.see(open_picture(plant.picture())), plant.now.screen[WATCHED]))
        rows.append([plant.now.screen[name] for name in model.sensors])
        plant.tick()
    past = np.array(rows[-59:] + rows, np.float32)
    expected = [model.expect(past[i : i + 60]) for i in range(len(rows))]
    out = {}
    for seconds in LENGTHS:
        starts = range(0, len(loop), len(loop) // STARTS)
        sites = [measure(NEW, [loop[(a + i) % len(loop)] for i in range(seconds)]) for a in starts]
        offsets = [s.offset for s in sites]
        out[str(seconds)] = {
            "installations": len(sites),
            "with_false_alarm": sum(not quiet(s, loop, expected) for s in sites),
            "offset_from": min(offsets),
            "offset_to": max(offsets),
        }
        print(seconds, "seconds:", out[str(seconds)], flush=True)
    (paths.CODE / "ml" / "results" / "install.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
