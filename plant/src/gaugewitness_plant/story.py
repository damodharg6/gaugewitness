"""A piece of a real plant recording that the simulator plays again and again.

It has a calm part and then a real attack from the HAI recordings, in which the pressure really moved.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class Story:
    sensors: tuple[str, ...]
    values: NDArray[np.float32]  # one row per second
    calm_end: int  # the calm part is played in a loop until somebody attacks
    push_start: int  # from here on the real attackers of 2022 move the pressure
    push_end: int
    note: str

    @classmethod
    def load(cls, path: Path) -> "Story":
        with np.load(path) as data:
            facts = json.loads(str(data["facts"]))
            return cls(
                tuple(facts["sensors"]),
                data["values"],
                facts["calm_end"],
                facts["push_start"],
                facts["push_end"],
                facts["note"],
            )

    def save(self, path: Path) -> None:
        facts = {
            "sensors": self.sensors,
            "calm_end": self.calm_end,
            "push_start": self.push_start,
            "push_end": self.push_end,
            "note": self.note,
        }
        np.savez_compressed(path, values=self.values, facts=np.array(json.dumps(facts)))
