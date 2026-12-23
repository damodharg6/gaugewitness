"""Cuts the piece of the HAI recording that the simulated plant plays: ten calm minutes, then a real attack.

The attack is number AP40 in the official list: on 12 August 2022 at 22:47:01 somebody drove the pressure from
about 1.1 to 1.6 bar and held it there for ten minutes. In the recording the screen told the truth about it.
"""

import numpy as np
from gaugewitness_plant.story import Story

from gaugewitness_ml import paths, plant_data
from gaugewitness_ml.train_plant import FOLDER

BEGAN = "2022-08-12 22:47:01"
CALM, AFTER = 600, 300
TARGET = paths.CODE / "plant" / "src" / "gaugewitness_plant" / "story.npz"


def main() -> None:
    import torch

    sensors = tuple(torch.load(FOLDER / "model.ckpt", map_location="cpu", weights_only=True)["sensors"])
    recording = plant_data.load("test1")
    start = recording.times.index(BEGAN)
    end = dict(plant_data.attacks(recording))[start]
    rows = recording.values[start - CALM : end + AFTER][:, [recording.columns.index(s) for s in sensors]]
    if recording.attack[start - CALM : start].any():
        raise ValueError("the calm part is not calm")
    note = "HAI 23.05 (CC BY 4.0), test1, attack AP40, 12 August 2022 22:47:01"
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
