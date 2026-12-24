"""Puts the measured numbers into the README and the website, so that nobody types them by hand."""

import json
import re
import statistics
from collections.abc import Iterable
from typing import Any

from gaugewitness_ml import paths

README = paths.CODE / "README.md"
WEBSITE = paths.CODE / "frontend" / "src" / "landing" / "measured.json"
BLOCK = re.compile(r"(<!-- measured:begin -->\n).*?(<!-- measured:end -->)", re.DOTALL)
ATTACKS = {
    "freeze during a real attack": "Real attack, screen frozen",
    "replay during a real attack": "Real attack, screen shows old values",
    "shift by -0.3 bar": "Screen shows 0.3 bar too little",
    "shift by 0.15 bar": "Screen shows 0.15 bar too much",
    "drift of 0.05 bar a minute": "Screen drifts away by 0.05 bar a minute",
    "scale to 80 %": "Screen shows 80 % of the pressure",
}
READERS = {
    "vit-tiny": "Vision transformer, small (used)",
    "dinov2-small": "DINOv2, vision transformer",
    "resnet18": "ResNet-18, no transformer",
    "vit-tiny-drawings-only": "The used one, taught with drawings only",
}
Rows = list[dict[str, Any]]


def read(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((paths.RESULTS / f"{name}.json").read_text())
    return result


def middle(values: Iterable[int | None]) -> float | None:
    known = [v for v in values if v is not None]
    return float(statistics.median(known)) if known else None


def names(rows: Rows, kind: str) -> dict[str, int]:
    """Whom the alarm named in the end. `forged`: the plant ran normally; `hidden`: a real attack ran behind it."""
    some = [r["named"] for r in rows if r["kind"] == kind]
    counts = {"runs": len(some), "screen": some.count("screen_false"), "camera": some.count("camera_wrong")}
    return {**counts, "open": some.count(None)}


def again(data: dict[str, Any]) -> dict[str, Any]:
    """Every camera installed again at many moments, for five minutes: how many of them raised a false alarm later?"""
    some = data["300"]
    worst = max(some["by_place"], key=lambda place: some["by_place"][place])
    return {
        "installations": some["installations"],
        "false": some["with_false_alarm"],
        "worst": worst,
        "worst_false": some["by_place"][worst],
    }


def attack_facts(data: dict[str, Any], plant: dict[str, Any], install: dict[str, Any]) -> dict[str, Any]:
    rows: Rows = data["runs"]
    found = [r for r in rows if r["after"] is not None]
    alone = {r["run"]: r["after_plant_only"] is not None for r in rows}
    kinds = []
    for name, title in ATTACKS.items():
        some = [r for r in rows if r["name"] == name]
        kinds.append(
            {
                "title": title,
                "seconds": sorted(r["after"] for r in some if r["after"] is not None),
                "missed": sum(r["after"] is None for r in some),
                "middle": middle(r["after"] for r in some),
            }
        )
    return {
        "runs": len(rows),
        "different": len(alone),
        "cameras": len(data["normal"]),
        "found": len(found),
        "middle": middle(r["after"] for r in rows),
        "slowest": max(r["after"] for r in found),
        "names": {"calm": names(rows, "forged"), "hidden": names(rows, "hidden")},
        "without_camera": sum(alone.values()),
        "false_without_camera": round(plant["methods"]["transformer"]["false_per_day"]),
        "hours": sum(p["hours"] for p in data["normal"]),
        "false_alarms": sum(p["false_alarms"] for p in data["normal"]),
        "again": again(install),
        "kinds": kinds,
        "places": [
            {
                "title": p["place"],
                "read": p["read_share"],
                "error": p["p95_error_bar"],
                "found": sum(r["after"] is not None for r in rows if r["place"] == p["place"]),
                "runs": sum(r["place"] == p["place"] for r in rows),
            }
            for p in data["normal"]
        ],
    }


def reader_facts(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "photos": data["models"]["vit-tiny"]["real"]["pictures"],
        "drawn": data["models"]["vit-tiny"]["drawn"]["pictures"],
        "person": data["marked_by_a_person"]["real"]["median"],
        "readers": [
            {
                "title": title,
                "drawn": m["drawn"]["median"],
                "marked": m["real_marked_scale"]["median"],
                "marked_within_5": m["real_marked_scale"]["within_5"],
                "alone": m["real"]["median"],
                "alone_within_5": m["real"]["within_5"],
            }
            for name, title in READERS.items()
            if (m := data["models"].get(name))
        ],
    }


def percent(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f} %"


def table(attacks: dict[str, Any], reader: dict[str, Any], advice: dict[str, Any], system: dict[str, Any]) -> str:
    used, search = reader["readers"][0], advice["final"]["words and meaning"]
    calm, hidden, new = attacks["names"]["calm"], attacks["names"]["hidden"], attacks["again"]
    # `e2e.py` stops at the first trick with a wrong name, so every trick in its file was named rightly
    waits = [trick["alarm_after"] for trick in system.values()]
    lines = [
        "| | |",
        "|---|---|",
        f"| False screens found | **{attacks['found']} of {attacks['runs']}** "
        f"({attacks['different']} attacks, each seen by {attacks['cameras']} cameras from clean to dirty) |",
        f"| Time from the start of the lie to the alarm | **{attacks['middle']:g} seconds**, median; "
        f"{attacks['slowest']} seconds in the slowest case |",
        f"| The screen named as the liar while the plant ran normally | {calm['screen']} of {calm['runs']} |",
        f"| The same with a real attack hidden behind the lie | {hidden['screen']} of {hidden['runs']}; "
        f"left open {hidden['open']} times, camera wrongly blamed {hidden['camera']} times |",
        f"| False alarms | {attacks['false_alarms']} in {attacks['hours']:g} hours of normal running, each camera "
        f"installed once. When we installed them again at other moments, {new['false']} of {new['installations']} "
        f"installations led to a false alarm later, {new['worst_false']} of them with the camera “{new['worst']}” |",
        f"| The complete system in containers, attacked from outside | {len(waits)} of {len(waits)} tricks "
        f"named rightly, alarm after {min(waits)} to {max(waits)} seconds |",
        f"| The same attacks without the camera | {attacks['without_camera']} of {attacks['different']} found, "
        f"but as an alarm of its own, this model raises {attacks['false_without_camera']} false ones a day |",
        f"| Reading error on {reader['photos']} photographs of real gauges | {percent(used['marked'])} of the scale, "
        f"median, if a person marked the scale once; {percent(used['alone'])} if nobody did |",
        f"| Right advice among the first five | {percent(search['found_in_5'], 0)} of {search['questions']} "
        "questions that were kept for the last test |",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    attacks, reader = attack_facts(read("attacks"), read("plant"), read("install")), reader_facts(read("reader"))
    WEBSITE.write_text(json.dumps({"attacks": attacks, "reader": reader}, indent=1, ensure_ascii=False) + "\n")
    text, many = BLOCK.subn(
        lambda found: found[1] + table(attacks, reader, read("advice"), read("e2e")) + found[2], README.read_text()
    )
    if many != 1:
        raise ValueError("the README has lost its place for the measured numbers")
    README.write_text(text)


if __name__ == "__main__":
    main()
