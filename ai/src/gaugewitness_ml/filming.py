"""Draws the film that a fixed camera would take of the gauge.

A module of its own without PyTorch: every helper process loads it, and loading PyTorch takes longer than the drawing.
"""

from dataclasses import dataclass

import cv2
import numpy as np
from gaugewitness_plant.dials import FixedCamera
from numpy.typing import NDArray


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    seed: int
    tilt: float
    hard: float


@dataclass(frozen=True, slots=True)
class Scene:
    place: Place
    needle: tuple[float, ...]  # one share of the scale for every second
    first: int  # the noise of a picture depends on its second


def film(scene: Scene) -> NDArray[np.uint8]:
    cv2.setNumThreads(1)
    place = scene.place
    camera = FixedCamera(place.seed, top=2.5, unit="bar", tilt=place.tilt, hard=place.hard)
    return np.stack([camera.frame(share, scene.first + i) for i, share in enumerate(scene.needle)])
