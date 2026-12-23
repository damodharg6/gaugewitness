"""Search in the official safety advice."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray
from tokenizers import Padding, Tokenizer, Truncation

from gaugewitness.domain.words import WordSearch, fuse

Floats = NDArray[np.float32]
MODEL = "bge"
ASK = "Represent this sentence for searching relevant passages: "  # how this model expects a question
DEEP = 24  # how many passages each of the two searches may propose
CODE = re.compile(r"\b(?:T\d{4}(?:\.\d{3})?|M\d{4}|AA\d\d-\d{3}A)\b")


@dataclass(frozen=True, slots=True)
class Passage:
    id: int
    source: str
    title: str
    url: str
    text: str


class Describer(Protocol):
    def vectors(self, texts: Sequence[str]) -> Floats: ...


class Meaning:
    """bge-small-en-v1.5: turns a text into 384 numbers. Texts about the same thing get similar numbers."""

    def __init__(self, folder: Path, threads: int = 2, *, average: bool = False) -> None:
        self._tokens = Tokenizer.from_file(folder / "tokenizer.json").compile()
        self._cut, self._fill = Truncation(max_length=384), Padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.log_severity_level = 3
        file = str(folder / "model_quantized.onnx")
        self._session = ort.InferenceSession(file, options, providers=["CPUExecutionProvider"])
        self._average = average  # this model describes a text by its first token, some others by all of them

    def vectors(self, texts: Sequence[str], batch: int = 32) -> Floats:
        # Texts of similar length go together, so that short ones are not filled up to the longest one
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        parts = [self._describe([texts[i] for i in order[k : k + batch]]) for k in range(0, len(order), batch)]
        rows = np.empty_like(sorted_rows := np.concatenate(parts))
        rows[order] = sorted_rows
        return np.asarray(rows / np.linalg.norm(rows, axis=1, keepdims=True), np.float32)

    def _describe(self, texts: Sequence[str]) -> Floats:
        rows = self._tokens.encode_batch(list(texts), padding=self._fill, truncation=self._cut)
        real = np.array([r.attention_mask for r in rows], np.int64)
        feed = {
            "input_ids": np.array([r.ids for r in rows], np.int64),
            "attention_mask": real,
            "token_type_ids": np.array([r.type_ids for r in rows], np.int64),
        }
        out = np.asarray(self._session.run(None, feed)[0], np.float32)
        if not self._average:
            return out[:, 0]
        return np.asarray((out * real[..., None]).sum(1) / real.sum(1, keepdims=True), np.float32)


def load_passages(path: Path) -> list[Passage]:
    return [Passage(**row) for row in json.loads(path.read_text())]


def full_text(passage: Passage) -> str:
    return f"{passage.title}. {passage.text}"


class AdviceSearch:
    """Asks for the same meaning and for the same words, and joins both lists.

    Codes such as T0832 mean nothing to a language model and are rare words, so their passages come first.
    """

    def __init__(self, passages: Sequence[Passage], vectors: Floats, meaning: Describer) -> None:
        if len(passages) != len(vectors):
            raise ValueError("the vectors belong to another version of the passages: run `make advice`")
        self.passages = list(passages)
        self._vectors, self._meaning = vectors, meaning
        self._words = WordSearch([full_text(p) for p in passages])

    @classmethod
    def load(cls, advice: Path, models: Path) -> "AdviceSearch":
        vectors = np.load(advice / "vectors.npy").astype(np.float32)
        return cls(load_passages(advice / "passages.json"), vectors, Meaning(models / MODEL))

    def places(self, question: str, count: int) -> list[int]:
        near = self._vectors @ self._meaning.vectors([ASK + question])[0]
        meant = [int(i) for i in np.argsort(-near, kind="stable")[:DEEP]]
        order = fuse((self._words.best(question, DEEP), meant), 2 * DEEP)
        codes = set(CODE.findall(question.upper()))
        if codes:
            named = [i for i, p in enumerate(self.passages) if codes & set(CODE.findall(p.title))]
            order = sorted(named, key=lambda i: -near[i]) + [i for i in order if i not in named]
        return order[:count]

    def find(self, question: str, count: int = 4) -> list[Passage]:
        return [self.passages[i] for i in self.places(question, count)]
