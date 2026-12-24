"""Lets the language model write the website's reports, one for each kind of alarm, and counts how often its text
is refused.

The website cannot run a language model. So the model writes beforehand about an example alarm, the usual checks
are made, and the example's numbers are replaced by gaps that the visitor's own measurements fill. A text that
says which value is higher is refused as well, because that differs from alarm to alarm.

    python -m gaugewitness_ml.make_reports --url http://127.0.0.1:11436 --model qwen3:4b-instruct
"""

import argparse
import asyncio
import json
import re
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import asdict, replace
from typing import Any

import numpy as np
from gaugewitness.adapters.advice import AdviceSearch
from gaugewitness.adapters.llm import ChatWriter
from gaugewitness.domain.judge import Verdict
from gaugewitness.domain.report import QUESTIONS, Facts, Report, plain_report
from gaugewitness.services.writer import SHAPE, Reporter

from gaugewitness_ml import paths

LIVE = paths.CODE / "frontend" / "public" / "live"
EXAMPLE = Facts("Heat exchanger", "P1_PIT01", "bar", Verdict.UNCLEAR, 1.14, 1.55, 1.51, 0.07, "10:04:31")
GAPS = {"1.14": "{screen}", "1.55": "{gauge}", "0.41": "{difference}", "1.51": "{plant}", "10:04:31": "{started}"}
DIRECTION = re.compile(
    r"\b(high(?:er)?|low(?:er)?|above|below|over|under|more|less|exceed\w*|rise\w*|rose|drop\w*|fell)\b", re.I
)
NAMES = {"qwen3:4b-instruct": "The language model Qwen3 4B"}


def with_gaps(text: str) -> str:
    for number, gap in GAPS.items():
        text = text.replace(number, gap)
    return text


def fits_every_alarm(what: str) -> bool:
    """No direction, no usual error and no number of the example left over."""
    return not DIRECTION.search(what) and not re.search(r"\d", with_gaps(what).replace("P1_PIT01", ""))


async def for_website(reporter: Reporter, name: str) -> dict[str, Any]:
    out = {}
    for verdict in QUESTIONS:
        facts = replace(EXAMPLE, verdict=verdict)
        if verdict is Verdict.CAMERA_WRONG:
            facts = replace(facts, plant=1.12)
        report = await reporter.write(facts)
        if report.written_by != "rules" and not fits_every_alarm(report.what.replace("1.12", "1.51")):
            # The steps are good; only the sentence about the numbers goes back to the fixed rules
            report = replace(report, what=plain_report(facts, report.sources).what)
        out[verdict.value] = prepared(report, name, "1.12" if verdict is Verdict.CAMERA_WRONG else "1.51")
        print(
            verdict.value, json.dumps(out[verdict.value]["steps"], indent=1), out[verdict.value]["what"], flush=True
        )
    return out


def prepared(report: Report, name: str, plant: str) -> dict[str, Any]:
    return {
        "headline": report.headline,
        "what": with_gaps(report.what.replace(plant, "1.51")),
        "steps": [asdict(s) for s in report.steps],
        "sources": [asdict(s) for s in report.sources],
        "written_by": "rules" if report.written_by == "rules" else name,
        "refused": report.refused,
    }


def alarms(count: int) -> Iterator[Facts]:
    """Different alarms, the same ones in every run."""
    rng = np.random.default_rng(2026)
    kinds = [verdict for verdict in QUESTIONS if verdict is not Verdict.BLIND]
    for i in range(count):
        screen = float(rng.uniform(0.6, 1.8))
        gap = float(rng.choice([-1, 1]) * rng.uniform(0.08, 0.6))
        verdict = kinds[i % len(kinds)]
        side = screen if verdict is Verdict.CAMERA_WRONG else screen + gap
        started = f"{rng.integers(0, 24):02}:{rng.integers(0, 60):02}:{rng.integers(0, 60):02}"
        plant = side + float(rng.normal(0, 0.03))
        yield replace(EXAMPLE, verdict=verdict, screen=screen, gauge=screen + gap, plant=plant, started=started)


async def how_often(reporter: Reporter, count: int, model: str) -> dict[str, Any]:
    first = used = 0
    reasons: Counter[str] = Counter()
    seconds = []
    for facts in alarms(count):
        start = time.perf_counter()
        report = await reporter.write(facts)
        seconds.append(time.perf_counter() - start)
        used += report.written_by != "rules"
        first += report.written_by != "rules" and not report.refused
        reasons.update(re.sub(r"[\d.:]+", "N", r).split(":")[0] for r in report.refused)
        print(report.written_by, round(seconds[-1], 1), report.refused, flush=True)
    return {
        "model": model,
        "alarms": count,
        "good_at_once": first,
        "good_after_second_try": used - first,
        "fixed_rules_used": count - used,
        "reasons": dict(reasons.most_common()),
        "median_seconds": round(float(np.median(seconds)), 1),
        "slowest_seconds": round(max(seconds), 1),
    }


async def run(url: str, model: str, count: int) -> None:
    search = AdviceSearch.load(paths.CODE / "ai" / "advice", paths.DATA / "models")
    writer = ChatWriter(url, model, SHAPE, timeout=180)
    reporter = Reporter(search, writer, model)
    reports = await for_website(reporter, NAMES.get(model, f"The language model {model}"))
    (LIVE / "reports.json").write_text(json.dumps(reports, ensure_ascii=False))
    if count:
        measured = await how_often(reporter, count, model)
        (paths.RESULTS / "reports.json").write_text(json.dumps(measured, indent=2) + "\n")
        print(json.dumps(measured, indent=2))
    await writer.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:11436")
    parser.add_argument("--model", default="qwen3:4b-instruct")
    parser.add_argument("--alarms", type=int, default=40)
    args = parser.parse_args()
    asyncio.run(run(args.url, args.model, args.alarms))


if __name__ == "__main__":
    main()
