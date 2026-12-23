"""Which small text model should do the meaning search? Compared on the development questions only."""

import json
from collections.abc import Callable
from functools import partial
from typing import Any

import numpy as np
from gaugewitness.adapters.advice import ASK, Floats, Meaning, full_text, load_passages
from gaugewitness.domain.words import WordSearch, fuse

from gaugewitness_ml import paths
from gaugewitness_ml.score_advice import ADVICE, MODELS, ranks, summary

QUESTIONS = paths.CODE / "ml" / "questions" / "questions.json"
# folder, how a question begins, whether the text vector is the mean of all tokens instead of the first one
CANDIDATES = (("bge", ASK, False), ("arctic", ASK, False), ("minilm", "", True), ("bge-base", ASK, False))


def _near(vectors: Floats, asked: dict[str, Floats], question: str) -> list[int]:
    return [int(i) for i in np.argsort(-(vectors @ asked[question]), kind="stable")[:24]]


def _both(by_words: WordSearch, near: Callable[[str], list[int]], question: str) -> list[int]:
    return fuse((by_words.best(question, 24), near(question)), 24)


def main() -> None:
    passages = load_passages(ADVICE / "passages.json")
    long, texts = [full_text(p) for p in passages], [p.text for p in passages]
    questions: list[dict[str, Any]] = json.loads(QUESTIONS.read_text())["questions"]
    by_words = WordSearch(long)
    out = {}
    for folder, begin, average in CANDIDATES:
        model = Meaning(MODELS / folder, average=average)
        vectors = model.vectors(long)
        asked = {
            q["q"]: v for q, v in zip(questions, model.vectors([begin + q["q"] for q in questions]), strict=True)
        }

        near = partial(_near, vectors, asked)
        both = partial(_both, by_words, near)
        for name, search in ((folder, near), (f"{folder} + words", both)):
            places = ranks(search, questions, texts)
            other = [p for p, q in zip(places, questions, strict=True) if q["words"] == "other"]
            out[name] = {**summary(places), "other_words_in_5": summary(other)["found_in_5"]}
            print(name, out[name], flush=True)
    (paths.RESULTS / "advice-models.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
