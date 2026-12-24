"""Prepares the advice for meaning search and measures how often each way of searching finds the right passage."""

import json
import math
import time
from collections.abc import Callable
from functools import partial
from typing import Any

import numpy as np
from gaugewitness.adapters.advice import MODEL, AdviceSearch, Meaning, full_text, load_passages
from gaugewitness.domain.words import WordSearch

from gaugewitness_ml import paths

ADVICE = paths.CODE / "ai" / "advice"
MODELS = paths.DATA / "models"
QUESTIONS = paths.CODE / "ai" / "questions"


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


def measure(search: Callable[[str], list[int]], questions: list[dict[str, Any]], texts: list[str]) -> dict[str, Any]:
    start = time.perf_counter()
    places = ranks(search, questions, texts)
    took = (time.perf_counter() - start) / len(questions) * 1000
    row: dict[str, Any] = {"questions": len(questions), **summary(places), "ms_each": round(took, 1)}
    for kind in ("same", "other"):
        some = [p for p, q in zip(places, questions, strict=True) if q["words"] == kind]
        row[f"{kind}_words"] = {"questions": len(some), **summary(some)}
    row["missed"] = [q["id"] for p, q in zip(places, questions, strict=True) if p > 5]
    return row


def main() -> None:
    passages = load_passages(ADVICE / "passages.json")
    vectors, texts = ADVICE / "vectors.npy", [p.text for p in passages]
    made = Meaning(MODELS / MODEL).vectors([full_text(p) for p in passages]).astype(np.float16)
    if not vectors.exists() or not np.array_equal(np.load(vectors), made):
        np.save(vectors, made)
    engine, by_words = AdviceSearch.load(ADVICE, MODELS), WordSearch([full_text(p) for p in passages])
    ways = {"words (BM25)": partial(by_words.best, count=24), "words and meaning": partial(engine.places, count=24)}
    out: dict[str, Any] = {"passages": len(passages)}
    # The way of searching was chosen on the development questions. The final ones were used once, after that choice.
    for name, files in (("development", ("questions.json", "fresh.json")), ("final", ("final.json",))):
        questions = [q for file in files for q in json.loads((QUESTIONS / file).read_text())["questions"]]
        out[name] = {way: measure(search, questions, texts) for way, search in ways.items()}
        for way, row in out[name].items():
            print(name, way, row["found_in_5"], row["mean_reciprocal_rank"], row["other_words"]["found_in_5"])
    paths.RESULTS.mkdir(parents=True, exist_ok=True)
    (paths.RESULTS / "advice.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
