"""Cuts the pieces of the HAI recording that the simulated plant plays: five calm minutes, then a real attack.

The attack is number 18 in the list of the recording `test2`: on 17 August 2022 at 22:41:01 somebody drove the
pressure down from about 1.25 to 1.05 bar within three and a half minutes. In the recording the screen told the truth.

We chose it because the other sensors can name the liar in it. That is not always so: behind the attack of 12 August
at 22:47:01, which we played first, the plant model fits neither screen nor needle. `attack_runs` measures them all.

The pressure of this plant always wanders, by up to half a bar. The calm minutes run in a loop in the demo, so they
come from a steady time earlier on the same day, whose values fit both to each other and to the attack.
"""

import numpy as np
from gaugewitness_plant.story import Story

from gaugewitness_ml import paths, plant_data
from gaugewitness_ml.train_plant import FOLDER

RECORDING = "test2"
BEGAN = "2022-08-17 22:41:01"
STEADY = "2022-08-17 06:47:41"
CALM, AFTER = 300, 300
TARGET = paths.CODE / "simulator" / "src" / "gaugewitness_plant" / "story.npz"


def main() -> None:
    import torch

    sensors = tuple(torch.load(FOLDER / "model.ckpt", map_location="cpu", weights_only=True)["sensors"])
    recording = plant_data.load(RECORDING)
    start = recording.times.index(BEGAN)
    end = dict(plant_data.attacks(recording))[start]
    steady = recording.times.index(STEADY)
    if recording.attack[steady : steady + CALM].any():
        raise ValueError("the calm part is not calm")
    cut = np.concatenate((recording.values[steady : steady + CALM], recording.values[start : end + AFTER]))
    rows = cut[:, [recording.columns.index(s) for s in sensors]]
    note = f"HAI 23.05 (CC BY 4.0), {RECORDING}: {CALM} seconds from {STEADY}, then the attack of {BEGAN}"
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
        pressure[CALM : CALM + end - start].min(),
    )


if __name__ == "__main__":
    main()
