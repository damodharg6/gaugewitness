"""Cuts the pieces of the HAI recording that the simulated plant plays: five calm minutes, then a real attack.

The attack is number AP40 in the official list: on 12 August 2022 at 22:47:01 somebody drove the pressure from
about 1.1 to 1.6 bar and held it there for ten minutes. In the recording the screen told the truth about it.

The pressure of this plant always wanders, by up to half a bar. The calm minutes run in a loop in the demo, so they
come from a steady time four hours earlier on the same day, whose values fit both to each other and to the attack.
"""

import numpy as np
from gaugewitness_plant.story import Story

from gaugewitness_ml import paths, plant_data
from gaugewitness_ml.train_plant import FOLDER

BEGAN = "2022-08-12 22:47:01"
STEADY = "2022-08-12 18:26:18"
CALM, AFTER = 300, 300
TARGET = paths.CODE / "plant" / "src" / "gaugewitness_plant" / "story.npz"


def main() -> None:
    import torch

    sensors = tuple(torch.load(FOLDER / "model.ckpt", map_location="cpu", weights_only=True)["sensors"])
    recording = plant_data.load("test1")
    start = recording.times.index(BEGAN)
    end = dict(plant_data.attacks(recording))[start]
    steady = recording.times.index(STEADY)
    if recording.attack[steady : steady + CALM].any():
        raise ValueError("the calm part is not calm")
    cut = np.concatenate((recording.values[steady : steady + CALM], recording.values[start : end + AFTER]))
    rows = cut[:, [recording.columns.index(s) for s in sensors]]
    note = f"HAI 23.05 (CC BY 4.0), test1: {CALM} seconds from {STEADY}, then attack AP40 from {BEGAN}"
    Story(sensors, np.round(rows, 4), CALM, CALM, CALM + end - start, note).save(TARGET)
    pressure = rows[:, sensors.index(plant_data.PRESSURE)]
    print(
        TARGET.stat().st_size // 1000,
        "kB",
        rows.shape,
        "calm",
        pressure[:CALM].min(),
        pressure[:CALM].max(),
        "attack",
        pressure[CALM : CALM + end - start].max(),
    )


if __name__ == "__main__":
    main()
