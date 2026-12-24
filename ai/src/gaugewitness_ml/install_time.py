"""Does it matter when and how long a new camera is compared with the screen? Tried on normal running.

    python -m gaugewitness_ml.install_time

Each of the six cameras is installed at twelve different moments of its two calm hours, with the readings that
`attack_runs` has kept. Then it watches the rest of these hours, which its installation has not seen. The screen is
always right here, so every alarm is false. Writes ai/results/install.json.
"""

import json
import multiprocessing as mp
from typing import Any

import numpy as np
from gaugewitness.domain.judge import ALARMS
from gaugewitness.domain.trust import Face

from gaugewitness_ml import paths, plant_data, score_plant
from gaugewitness_ml.attack_runs import PLACES, Film, Floats, Reader, settings, watch
from gaugewitness_ml.filming import Place

LENGTHS = (60, 120, 300, 600)
STARTS = 12
HOURS = 2


def installed(place: Place, film: Film, true: Floats, expected: Floats, doubt: Floats) -> list[dict[str, Any]]:
    """One camera, installed for every length at every start."""
    rows = []
    for seconds in LENGTHS:
        for start in np.linspace(0, len(true) - max(LENGTHS), STARTS).astype(int):
            end = start + seconds
            face = Face.learn(film.points[start:end:10].tolist())
            seen, spread = film.pressure(face)
            rules = settings(true[start:end], seen[start:end], seconds)
            alarm = False
            for a, b in ((0, start), (end, len(true))):  # everything but the installation itself
                verdicts = watch(rules, true[a:b], seen[a:b], spread[a:b], expected[a:b], doubt[a:b])
                alarm = alarm or any(v in ALARMS for v in verdicts)
            rows.append({"place": place.name, "seconds": seconds, "offset": rules.offset, "false_alarm": alarm})
    return rows


def main() -> None:
    reader, plant = Reader("vit-tiny", workers=1), score_plant.load()
    calm = plant_data.load("train4")
    values = plant.standard(calm)
    jobs = []
    for number, place in enumerate(PLACES):
        low = 50_000 + number * 20_000
        high = low + HOURS * 3600
        true = calm.column(plant_data.PRESSURE)[low:high].astype(np.float64)
        expected, doubt = score_plant.pressure_guess(plant, values, np.arange(low, high))
        jobs.append((place, reader.read(place, true, "normal"), true, expected, doubt))
    with mp.get_context("spawn").Pool(3) as pool:
        rows = [row for some in pool.starmap(installed, jobs, 1) for row in some]
    out = {}
    for seconds in LENGTHS:
        some = [r for r in rows if r["seconds"] == seconds]
        false = {p.name: sum(r["false_alarm"] for r in some if r["place"] == p.name) for p in PLACES}
        out[str(seconds)] = {
            "installations": len(some),
            "with_false_alarm": sum(false.values()),
            "by_place": false,
            "offset_from": round(min(r["offset"] for r in some), 4),
            "offset_to": round(max(r["offset"] for r in some), 4),
        }
    print(json.dumps(out, indent=1))
    (paths.RESULTS / "install.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
