"""Real gauge photos: which ones teach, which ones check, and which ones only test.

Source: Open Analog Gauge Keypoints (Hugging Face, denys-cherniavskyi/open-gauge-keypoints), photos from
Wikimedia Commons and Openverse under free licences. The photos stay out of this repository.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Literal

import cv2
import numpy as np
from gaugewitness_plant.dials import OUT, Image8
from numpy.typing import NDArray

from gaugewitness_ml import paths

Split = Literal["train", "check", "test"]
MISSING = np.nan
HALF = OUT / 2


@dataclass(frozen=True, slots=True)
class Photo:
    name: str
    split: Split
    box: tuple[float, float, float, float]
    points: NDArray[np.float32]  # 7 x 2 in pixels; unknown points are NaN
    fraction: float  # from the reading a person wrote down; NaN if there is none
    low: float
    high: float
    kind: str

    def picture(self) -> Image8:
        read = cv2.imread(str(paths.PHOTOS / self.name), cv2.IMREAD_COLOR)
        if read is None:
            raise FileNotFoundError(self.name)
        return np.asarray(cv2.cvtColor(read, cv2.COLOR_BGR2RGB), np.uint8)


def _split(author: str, complete: bool) -> Split:
    """One author's photos stay together, because they often show the same gauge again.

    Only photos with a reading can test. Of those authors, 60 % test, 15 % check and 25 % teach.
    """
    if not complete:
        return "train"
    share = int(hashlib.sha256(author.strip().lower().encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return "test" if share < 0.60 else "check" if share < 0.75 else "train"


def _photo(row: dict[str, Any], split: Split) -> Photo:
    points = np.full((7, 2), MISSING, np.float32)
    for i, key in ((0, "pivot_xy"), (1, "needle_tip_xy"), (2, "scale_start_xy"), (6, "scale_end_xy")):
        if row.get(key):
            points[i] = row[key]
    low, high = row.get("scale_low"), row.get("scale_high")
    known = row.get("reading") is not None and low is not None and high is not None and high != low
    fraction = (row["reading"] - low) / (high - low) if known else MISSING
    return Photo(
        row["file_name"],
        split,
        tuple(row["dial_box_xyxy"]),
        points,
        fraction,
        low if known else MISSING,
        high if known else MISSING,
        row.get("kind") or "",
    )


def load() -> list[Photo]:
    with (paths.PHOTOS / "labels.jsonl").open() as lines:
        rows = [json.loads(line) for line in lines]
    rows = [r for r in rows if r["dial_box_xyxy"] and r["pivot_xy"] and r["needle_tip_xy"]]

    def complete(r: dict[str, Any]) -> bool:
        return r.get("reading") is not None and bool(r["scale_start_xy"]) and bool(r["scale_end_xy"])

    testers = {r["author"].strip().lower() for r in rows if _split(r["author"], complete(r)) != "train"}
    photos = []
    for r in rows:
        split = _split(r["author"], complete(r))
        # An author with test photos teaches nothing, not even with photos that have no reading
        if split == "train" and r["author"].strip().lower() in testers:
            continue
        photos.append(_photo(r, split))
    return photos


def crop(photo: Photo, picture: Image8, view: NDArray[np.float64]) -> tuple[Image8, NDArray[np.float32]]:
    """Cuts the dial out. `view` maps photo pixels to the small picture. Returns points in 0..1."""
    # A big photo made small needs smoothing first, or thin ticks break up
    shrink = 1 / max(1e-6, float(np.sqrt(abs(np.linalg.det(view[:2, :2])))))
    if shrink > 1.6:
        picture = np.asarray(cv2.GaussianBlur(picture, (0, 0), 0.32 * shrink), np.uint8)
    small = cv2.warpPerspective(
        picture, view, (OUT, OUT), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )
    placed = np.column_stack((photo.points, np.ones(7))) @ view.T
    return np.asarray(small, np.uint8), ((placed[:, :2] / placed[:, 2:]) / OUT).astype(np.float32)


def straight_view(photo: Photo, room: float = 1.08) -> NDArray[np.float64]:
    """The plain cut: the dial's box in the middle with a little room around it."""
    x0, y0, x1, y1 = photo.box
    k = OUT / (max(x1 - x0, y1 - y0) * room)
    return np.array([[k, 0, HALF - k * (x0 + x1) / 2], [0, k, HALF - k * (y0 + y1) / 2], [0, 0, 1.0]])


def random_view(photo: Photo, rng: np.random.Generator) -> NDArray[np.float64]:
    """A slightly different camera: turned, moved, nearer or farther, and a little tilted."""
    view = straight_view(photo, float(rng.uniform(0.92, 1.35)))
    a, k = rng.normal(0, 0.14), rng.uniform(0.9, 1.1, 2)
    lean = rng.normal(0, 0.0006, 2)
    turn = np.array([[np.cos(a) * k[0], -np.sin(a), 0], [np.sin(a), np.cos(a) * k[1], 0], [*lean, 1.0]])
    there = np.array([[1, 0, HALF], [0, 1, HALF], [0, 0, 1.0]])
    back = np.array([[1, 0, -HALF], [0, 1, -HALF], [0, 0, 1.0]])
    shift = np.array([[1, 0, rng.normal(0, 7)], [0, 1, rng.normal(0, 7)], [0, 0, 1.0]])
    return np.asarray(shift @ there @ turn @ back @ view)
