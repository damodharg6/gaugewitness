"""The plant recordings: HAI 23.05, a real boiler and turbine test plant with real attacks (CC BY 4.0).

The CSV files are read once and kept as one Parquet file each, which loads in a second.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np
import polars as pl
from numpy.typing import NDArray

from gaugewitness_ml import paths

TRAIN, TEST = ("train1", "train2", "train3", "train4"), ("test1", "test2")
PRESSURE = "P1_PIT01"  # the value the camera watches: pressure at the heat exchanger's outlet, in bar


@dataclass(frozen=True, slots=True)
class Recording:
    name: str
    columns: tuple[str, ...]
    values: NDArray[np.float32]  # one row per second
    attack: NDArray[np.bool_]
    times: list[str]

    def column(self, name: str) -> NDArray[np.float32]:
        return self.values[:, self.columns.index(name)]


def _minutes(times: pl.Series) -> list[str]:
    """One label file leaves out the seconds and writes 0:05 for 00:05, so compare up to the minute."""
    day, clock = (times.str.split(" ").list.get(i) for i in (0, 1))
    hour, minute = (clock.str.split(":").list.get(i) for i in (0, 1))
    return [f"{d} {int(h):02d}:{m}" for d, h, m in zip(day, hour, minute, strict=True)]


def load(name: str) -> Recording:
    kept = paths.DATA / "hai" / f"{name}.parquet"
    if not kept.exists():
        table = pl.read_csv(paths.HAI / f"hai-{name}.csv", infer_schema_length=None)
        numbers = [c for c in table.columns if c != "timestamp"]
        table = table.with_columns(pl.col(numbers).cast(pl.Float32))
        attack = pl.Series("attack", np.zeros(len(table), np.int8))
        if name in TEST:
            label = pl.read_csv(paths.HAI / f"label-{name}.csv")
            if _minutes(label["timestamp"]) != _minutes(table["timestamp"]):
                raise ValueError(f"{name}: the labels do not have the same times as the recording")
            attack = label["label"].cast(pl.Int8).alias("attack")
        table.with_columns(attack).write_parquet(kept)
    table = pl.read_parquet(kept)
    columns = tuple(c for c in table.columns if c not in ("timestamp", "attack"))
    return Recording(
        name,
        columns,
        table.select(columns).to_numpy().astype(np.float32),
        table["attack"].to_numpy() == 1,
        table["timestamp"].to_list(),
    )


def attacks(recording: Recording) -> list[tuple[int, int]]:
    """First and last second (not included) of every attack."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], recording.attack.astype(np.int8), [0]))))
    return [(int(a), int(b)) for a, b in edges.reshape(-1, 2)]


def describe(recording: Recording) -> dict[str, Any]:
    return {
        "seconds": len(recording.values),
        "from": recording.times[0],
        "to": recording.times[-1],
        "attacks": len(attacks(recording)),
    }
