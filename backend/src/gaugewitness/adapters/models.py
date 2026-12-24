"""The two trained models, run with ONNX Runtime. The same files run in the browser on the website."""

import json
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray
from PIL import Image

from gaugewitness.ports import Expected, Picture, Seen

SIDE = 224
LEAST_CONTRAST = 40  # of 255. Dark and dirty glass still has 89 and more, a covered lens at most 28


def _session(path: Path, threads: int) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.log_severity_level = 3
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def open_picture(data: bytes, box: Sequence[float] | None = None) -> Picture:
    """Cuts the gauge out of the camera's picture. `box` is left, top, right, bottom as shares of the picture."""
    with Image.open(BytesIO(data)) as image:
        image.draft("RGB", (SIDE, SIDE))
        whole = image.convert("RGB")
    if box:
        w, h = whole.size
        whole = whole.crop((round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)))
    if whole.size != (SIDE, SIDE):
        whole = whole.resize((SIDE, SIDE), Image.Resampling.BILINEAR)
    return np.asarray(whole, np.uint8)


def contrast(picture: Picture) -> float:
    """How far the bright and the dark parts are apart. The network marks points even on a black picture."""
    grey = picture @ np.array([0.299, 0.587, 0.114], np.float32)
    dark, bright = np.percentile(grey, [5, 95])
    return float(bright - dark)


class OnnxGaugeReader:
    def __init__(self, path: Path, threads: int = 2) -> None:
        self._session = _session(path, threads)

    def see(self, picture: Picture) -> Seen:
        if picture.shape != (SIDE, SIDE, 3):
            raise ValueError(f"the picture must be {SIDE} x {SIDE} x 3")
        numbers = (picture.astype(np.float32) / 255).transpose(2, 0, 1)[None]
        points, spread, guess = self._session.run(["points", "spread", "guess"], {"picture": numbers})
        clear = contrast(picture) >= LEAST_CONTRAST
        return Seen(points[0].tolist(), spread[0].tolist(), float(guess[0]), clear)


class OnnxPlantModel:
    """Works out the pressure from all the other sensors. `card` holds the sensor names and their usual range."""

    def __init__(self, path: Path, card: Path, threads: int = 1) -> None:
        facts = json.loads(card.read_text())
        self._sensors = tuple(facts["sensors"])
        self._mean, self._std = (np.array(facts[k], np.float32) for k in ("mean", "std"))
        self._target: int = facts["target"]
        self.window: int = facts["window"]
        self.step: int = facts["step"]
        self._session = _session(path, threads)

    @property
    def sensors(self) -> Sequence[str]:
        return self._sensors

    def expect(self, past: NDArray[np.float32]) -> Expected:
        """`past`: the last `window` seconds, oldest first, one column per sensor."""
        if past.shape != (self.window, len(self._sensors)):
            raise ValueError(f"expected {self.window} seconds of {len(self._sensors)} sensors, got {past.shape}")
        rows = np.clip((past[self.step - 1 :: self.step] - self._mean) / self._std, -12, 12).astype(np.float32)
        mean, spread = self._session.run(["expected", "spread"], {"past": rows.T[None]})
        scale = float(self._std[self._target])
        return Expected(float(mean[0]) * scale + float(self._mean[self._target]), float(spread[0]) * scale)
