"""Write docs/paper/numbers.tex from the measured files in ai/results/. "make results" runs it.

The paper has no number of ours typed by hand. A new measurement changes the paper with it.
"""

import json
import statistics
from collections.abc import Iterable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "ai" / "results"
Rows = list[dict[str, Any]]
READERS = {
    "vit-tiny": r"\textbf{ViT-Tiny (used)}",
    "dinov2-small": "DINOv2 ViT-S",
    "resnet18": "ResNet-18",
    "vit-tiny-drawings-only": "ViT-Tiny, drawings only",
}
RUNS = {
    "freeze during a real attack": "Freeze, real attack",
    "replay during a real attack": "Replay, real attack",
    "shift by -0.3 bar": r"Shift by $-0.3$\,bar",
    "shift by 0.15 bar": r"Shift by 0.15\,bar",
    "drift of 0.05 bar a minute": r"Drift, 0.05\,bar/min",
    "scale to 80 %": r"Scale to 80\,\%",
}


def read(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((RESULTS / f"{name}.json").read_text())
    return result


def percent(value: float, digits: int = 1) -> str:
    return rf"{100 * value:.{digits}f}\,\%"


def bare(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}"


def of(part: int, whole: int) -> str:
    return f"{part} of {whole}"


def middle(values: Iterable[float]) -> str:
    known = list(values)
    return f"{statistics.median(known):g}" if known else "--"


def readers(data: dict[str, Any]) -> dict[str, str]:
    lines = []
    for name, title in READERS.items():
        m = data["models"].get(name)
        if m is None:
            continue
        cells = (
            f"{m['parameters'] / 1e6:.1f}",
            bare(m["drawn"]["median"], 2),
            bare(m["drawn"]["within_2"]),
            bare(m["real"]["median"]),
            bare(m["real"]["within_5"]),
            bare(m["real_moved"]["median"]),
            bare(m["real_marked_scale"]["median"]),
        )
        lines.append(" & ".join((title, *cells)) + r"\\")
    used, zero = data["models"]["vit-tiny"], data["always_zero"]
    return {
        "ReaderRows": "\n".join(lines),
        "DrawnTrain": f"{data['taught_with']['drawn']:,}",
        "PhotosTrain": str(data["taught_with"]["photos"]),
        "RealPhotos": str(used["real"]["pictures"]),
        "RealMovedCount": str(used["real_moved"]["pictures"]),
        "RealMedian": percent(used["real"]["median"]),
        "RealMovedMedian": percent(used["real_moved"]["median"]),
        "RealMarkedMedian": percent(used["real_marked_scale"]["median"]),
        "RealMarkedWithinFive": percent(used["real_marked_scale"]["within_5"], 0),
        "PersonMedian": percent(data["marked_by_a_person"]["real"]["median"]),
        "ZeroWithinFive": percent(zero["real"]["within_5"], 0),
        "DrawnMedian": percent(used["drawn"]["median"], 2),
        "DrawnTest": f"{used['drawn']['pictures']:,}",
    }


def attacks(data: dict[str, Any], earlier: Rows) -> dict[str, str]:
    """`earlier` holds the same runs, judged with the naming rule before the last change."""
    rows: Rows = data["runs"]
    hidden = [r for r in rows if r["kind"] == "hidden"]
    forged = [r for r in rows if r["kind"] == "forged"]
    found = [r for r in rows if r["after"] is not None]
    lines = []
    for name, title in RUNS.items():
        some = [r for r in rows if r["name"] == name]
        seen = [r for r in some if r["after"] is not None]
        alone = {r["run"]: r["after_plant_only"] for r in some}
        cells = (
            str(len(some)),
            str(len(seen)),
            middle(r["after"] for r in seen),
            str(sum(r["named"] == "screen_false" for r in some)),
            of(sum(v is not None for v in alone.values()), len(alone)),
        )
        lines.append(" & ".join((title, *cells)) + r"\\")
    alone = {r["run"]: r["after_plant_only"] for r in rows}
    faults: Rows = data["camera_faults"]
    return {
        "AttackRows": "\n".join(lines),
        "AttackRuns": str(len(rows)),
        "AttackDifferent": str(len(alone)),
        "AttackFound": str(len(found)),
        "AttackShare": percent(len(found) / len(rows), 0),
        "AttackDelay": middle(r["after"] for r in found),
        "ForgedRuns": str(len(forged)),
        "ForgedNamed": str(sum(r["named"] == "screen_false" for r in forged)),
        "HiddenRuns": str(len(hidden)),
        "HiddenNamed": str(sum(r["named"] == "screen_false" for r in hidden)),
        "HiddenOpen": str(sum(r["named"] is None for r in hidden)),
        "HiddenWrong": str(sum(r["named"] == "camera_wrong" for r in hidden)),
        "HiddenBlamedFirst": str(sum(r["camera_blamed_first"] for r in hidden)),
        "EarlierNamed": str(sum(r["named"] == "screen_false" for r in earlier if r["kind"] == "hidden")),
        "EarlierBlamedFirst": str(sum(r["camera_blamed_first"] for r in earlier if r["kind"] == "hidden")),
        "PlantOnlyFound": of(sum(v is not None for v in alone.values()), len(alone)),
        "FaultNamed": str(sum(r["named"] == "camera_wrong" for r in faults)),
        "FaultRuns": str(len(faults)),
        "FaultWrong": str(sum(r["named"] == "screen_false" for r in faults)),
        **places(rows, data["normal"]),
    }


def places(rows: Rows, normal: Rows) -> dict[str, str]:
    lines = []
    for place in normal:
        some = [r for r in rows if r["place"] == place["place"]]
        cells = (
            bare(place["read_share"]) + r"\,\%",
            f"{place['p95_error_bar']:.3f}",
            of(sum(r["after"] is not None for r in some), len(some)),
            str(place["false_alarms"]),
        )
        lines.append(" & ".join((place["place"].capitalize(), *cells)) + r"\\")
    return {
        "PlaceRows": "\n".join(lines),
        "PlaceErrorLow": f"{min(p['p95_error_bar'] for p in normal):.3f}",
        "PlaceErrorHigh": f"{max(p['p95_error_bar'] for p in normal):.3f}",
        "FalseAlarms": str(sum(p["false_alarms"] for p in normal)),
        "NormalHours": f"{sum(p['hours'] for p in normal):g}",
    }


def judge(rows: Rows) -> dict[str, str]:
    """How the naming rule was chosen: hasty is the first one that we had, then came patient, and strict is in use."""

    def total(error: float, limit: float, fits: float | None, key: str) -> str:
        row = next(r for r in rows if (r["plant_error"], r["belief_limit"], r["fits"]) == (error, limit, fits))
        return str(sum(lie[key] for lie in row["lies"].values()))

    return {
        "JudgeAlarms": total(0.03, 16, 1, "alarms"),
        "JudgeHasty": total(0.0001, 4, None, "wrong_name_at_some_time"),
        "JudgePatient": total(0.03, 16, None, "wrong_name_at_some_time"),
        "JudgeStrict": total(0.03, 16, 1, "wrong_name_at_some_time"),
    }


def install(data: dict[str, Any]) -> dict[str, str]:
    used, longer = data["300"], data["600"]
    return {
        "InstallRuns": str(used["installations"]),
        "InstallFalse": str(used["with_false_alarm"]),
        "InstallDark": str(used["by_place"]["dark and dirty"]),
        "InstallShort": str(data["60"]["with_false_alarm"]),
        "InstallLonger": str(longer["with_false_alarm"]),
    }


def plant(data: dict[str, Any]) -> dict[str, str]:
    alone, network = data["methods"]["transformer"], data["network"]
    return {
        "PlantSensors": str(network["sensors"]),
        "PlantParameters": f"{network['parameters']:,}",
        "PlantMedian": f"{data['pressure']['transformer']['median_bar']:.3f}",
        "LinearMedian": f"{data['pressure']['linear']['median_bar']:.3f}",
        "PlantHigh": f"{data['pressure']['transformer']['p95_bar']:.3f}",
        "LinearHigh": f"{data['pressure']['linear']['p95_bar']:.3f}",
        "HaiAttacks": str(data["attacks"]),
        "PlantFound": str(alone["found"]),
        "LinearFound": str(data["methods"]["linear"]["found"]),
        "PcaFound": str(data["methods"]["pca"]["found"]),
        "PlantFalsePerDay": f"{alone['false_per_day']:.0f}",
        "LinearFalsePerDay": f"{data['methods']['linear']['false_per_day']:.0f}",
        "PcaFalsePerDay": f"{data['methods']['pca']['false_per_day']:.0f}",
    }


def advice(data: dict[str, Any], written: dict[str, Any]) -> dict[str, str]:
    ways = data["final"]
    good = written["good_at_once"] + written["good_after_second_try"]
    return {
        "AdvicePassages": f"{data['passages']:,}",
        "AdviceQuestions": str(ways["words and meaning"]["questions"]),
        "AdviceFinal": percent(ways["words and meaning"]["found_in_5"], 0),
        "AdviceWords": percent(ways["words (BM25)"]["found_in_5"], 0),
        "ReportAlarms": str(written["alarms"]),
        "ReportWritten": percent(good / written["alarms"], 0),
        "ReportModel": r"Qwen3, 4\,B parameters",
    }


def main() -> None:
    macros = {
        **readers(read("reader")),
        **attacks(read("attacks"), read("attacks-earlier-rule")["runs"]),
        **plant(read("plant")),
        **judge(json.loads((RESULTS / "judge.json").read_text())),
        **advice(read("advice"), read("reports")),
        **install(read("install")),
        "SystemFreeze": str(read("e2e")["freeze"]["alarm_after"]),
    }
    lines = ["% Written by fill_in.py from the measured files. Do not edit."]
    lines += [rf"\newcommand{{\{name}}}{{{value}}}" for name, value in macros.items()]
    (HERE / "numbers.tex").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
