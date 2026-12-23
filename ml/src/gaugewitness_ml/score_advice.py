"""Prepares the advice for meaning search and measures how often each way of searching finds the right passage."""

import json
import math
import time
from collections.abc import Callable
from typing import Any

import numpy as np
from gaugewitness.adapters.advice import AdviceSearch, Meaning, full_text, load_passages

from gaugewitness_ml import paths

ADVICE = paths.CODE / "advice"
MODELS = paths.DATA / "models"
QUESTIONS = paths.CODE / "ml" / "questions" / "questions.json"


def ranks(search: Callable[[str], list[int]], questions: list[dict[str, Any]], texts: list[str]) -> list[float]:
    out = []
    for q in questions:
        found = search(q["q"])
        good = (place + 1 for place, i in enumerate(found) if any(piece in texts[i] for piece in q["any"]))
        out.append(next(good, math.inf))
    return out


def summary(places: list[float]) -> dict[str, float]:
    row = {f"found_in_{k}": round(sum(p <= k for p in places) / len(places), 3) for k in (1, 3, 5)}
    return {**row, "mean_reciprocal_rank": round(sum(1 / p for p in places) / len(places), 3)}


def main() -> None:
    passages = load_passages(ADVICE / "passages.json")
    newer = [ADVICE / "vectors.npy", ADVICE / "passages.json"]
    if not newer[0].exists() or newer[0].stat().st_mtime < newer[1].stat().st_mtime:
        vectors = Meaning(MODELS / "bge").vectors([full_text(p) for p in passages])
        np.save(newer[0], vectors.astype(np.float16))
    engine = AdviceSearch.load(ADVICE, MODELS)
    questions = json.loads(QUESTIONS.read_text())["questions"]
    texts = [p.text for p in passages]
    ways = {
        "words (BM25)": engine.by_words,
        "meaning (bge-small)": engine.by_meaning,
        "both": engine.by_both,
        "both, then sorted": engine.by_all,
    }
    out: dict[str, Any] = {"passages": len(passages), "questions": len(questions), "ways": {}}
    for name, search in ways.items():
        start = time.perf_counter()
        places = ranks(search, questions, texts)
        row: dict[str, Any] = {
            **summary(places),
            "ms_each": round((time.perf_counter() - start) / len(questions) * 1000, 1),
        }
        for kind in ("same", "other"):
            some = [p for p, q in zip(places, questions, strict=True) if q["words"] == kind]
            row[f"{kind}_words"] = {"questions": len(some), **summary(some)}
        row["missed"] = [q["id"] for p, q in zip(places, questions, strict=True) if p > 5]
        out["ways"][name] = row
        print(name, {k: v for k, v in row.items() if not isinstance(v, dict)}, row["other_words"]["found_in_5"])
    paths.RESULTS.mkdir(parents=True, exist_ok=True)
    (paths.RESULTS / "advice.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
