"""Turns the trained models into ONNX files and proves that they still give the same answers.

ai/models/reader.onnx      full precision, for the camera service
ai/models/reader-web.onnx  weights in 8 bits, about a quarter of the size, for the website
ai/models/plant.onnx       expected pressure from the other sensors
ai/models/plant.json       names and usual values of the sensors
"""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import onnx
import onnxruntime as ort
import torch
from gaugewitness.adapters.models import OnnxPlantModel
from onnxruntime.quantization import QuantType, quantize_dynamic
from torch import Tensor, nn

from gaugewitness_ml import paths, plant_data, score, score_plant
from gaugewitness_ml.plant_model import STEP, WINDOW, PlantModel
from gaugewitness_ml.reader import GaugeReader, Reading

TARGET = paths.CODE / "ai" / "models"


class ReaderForExport(nn.Module):
    def __init__(self, model: GaugeReader) -> None:
        super().__init__()
        self.model = model

    def forward(self, picture: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        out = self.model(picture)
        return out.points, out.spread, out.guess


class PlantForExport(nn.Module):
    """Always hides the pressure and its copy: the witness must not look at the value it checks."""

    hidden: Tensor

    def __init__(self, model: PlantModel, group: list[int], target: int) -> None:
        super().__init__()
        self.model, self.target = model, target
        hidden = torch.zeros(1, model.who.shape[0], dtype=torch.bool)
        hidden[0, group] = True
        self.register_buffer("hidden", hidden)

    def forward(self, past: Tensor) -> tuple[Tensor, Tensor]:
        mean, spread = self.model(past, self.hidden.expand(past.shape[0], -1))
        return mean[:, self.target], spread[:, self.target].exp()


def write(model: nn.Module, example: Tensor, path: Path, name: str, outputs: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        model.eval(),
        (example,),
        str(path),
        input_names=[name],
        output_names=outputs,
        dynamic_shapes={name: {0: torch.export.Dim.AUTO}},
        dynamo=True,
        external_data=False,
        verbose=False,
    )
    onnx.checker.check_model(str(path))


def session(path: Path) -> ort.InferenceSession:
    return ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])


def reader(name: str) -> dict[str, Any]:
    cpu = torch.device("cpu")
    model = score.load(name, cpu)
    full, small = TARGET / "reader.onnx", TARGET / "reader-web.onnx"
    write(ReaderForExport(model), torch.rand(2, 3, 224, 224), full, "picture", ["points", "spread", "guess"])
    quantize_dynamic(full, small, weight_type=QuantType.QUInt8, op_types_to_quantize=["MatMul", "Gemm"])
    pictures, truth = score.drawn("test", 200)
    photos, photo_truth, _ = score.real("test")
    out: dict[str, Any] = {"model": name}
    for kind, sees, right in (("drawn", pictures, truth), ("real", photos, photo_truth)):
        own = score.run(model, sees, cpu, 50)
        out[kind] = {"torch": score.summary(own.value, right)}
        for file in (full, small):
            values = through(session(file), sees)
            out[kind][file.stem] = {
                **score.summary(values, right),
                "largest_change": round(float(np.nanmax(np.abs(values - own.value))), 4),
                "median_change": round(float(np.nanmedian(np.abs(values - own.value))), 5),
            }
    out["megabytes"] = {f.stem: round(f.stat().st_size / 1e6, 1) for f in (full, small)}
    return out


def through(run: ort.InferenceSession, pictures: np.ndarray[Any, np.dtype[np.uint8]]) -> score.Values:
    """The readings of an ONNX file, by the same geometry as everywhere else."""

    class Same(nn.Module):
        def forward(self, seen: Tensor) -> Reading:
            found = run.run(["points", "spread", "guess"], {"picture": seen.numpy()})
            points, spread, guess = (torch.from_numpy(x) for x in found)
            return Reading(points, spread, guess, torch.empty(0))

    return score.run(Same(), pictures, torch.device("cpu"), 25).value


def plant() -> dict[str, Any]:
    loaded = score_plant.load(torch.device("cpu"))
    group = next(g for g in loaded.groups if loaded.pressure in g)
    path = TARGET / "plant.onnx"
    write(
        PlantForExport(loaded.model, group, loaded.pressure),
        torch.rand(2, len(loaded.sensors), WINDOW // STEP),
        path,
        "past",
        ["expected", "spread"],
    )
    card = {
        "sensors": loaded.sensors,
        "target": loaded.pressure,
        "hidden": group,
        "window": WINDOW,
        "step": STEP,
        "mean": [round(float(v), 6) for v in loaded.mean],
        "std": [round(float(v), 6) for v in loaded.std],
    }
    (TARGET / "plant.json").write_text(json.dumps(card) + "\n")
    calm = plant_data.load("train4")
    values = loaded.standard(calm)[5000:5400]
    ends = np.arange(60, 400, 20)
    own, _ = score_plant.pressure_guess(loaded, values, ends)
    runtime = OnnxPlantModel(path, TARGET / "plant.json")
    columns = [calm.columns.index(s) for s in loaded.sensors]
    raw = calm.values[5000:5400][:, columns]
    same = np.array([runtime.expect(raw[e - WINDOW + 1 : e + 1]).value for e in ends])
    return {
        "largest_change_bar": round(float(np.abs(own - same).max()), 5),
        "megabytes": round(path.stat().st_size / 1e6, 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reader", help="name of the trained reader")
    parser.add_argument("--plant", action="store_true")
    args = parser.parse_args()
    kept = paths.RESULTS / "export.json"
    out = json.loads(kept.read_text()) if kept.exists() else {}
    if args.reader:
        out["reader"] = reader(args.reader)
    if args.plant:
        out["plant"] = plant()
    paths.RESULTS.mkdir(parents=True, exist_ok=True)
    kept.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
