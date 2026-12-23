"""Search in the official safety advice by words and by meaning. A second model then sorts the best ones."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
from numpy.typing import NDArray
from tokenizers import Encoding, Padding, Tokenizer, Truncation

from gaugewitness.domain.words import WordSearch, fuse

Floats = NDArray[np.float32]
ASK = "Represent this sentence for searching relevant passages: "  # how bge-small was trained to read questions
POOL = 24  # candidates that the second model reads


@dataclass(frozen=True, slots=True)
class Passage:
    id: int
    source: str
    title: str
    url: str
    text: str


class _TextModel:
    """A small BERT in ONNX format together with its tokenizer."""

    def __init__(self, folder: Path, longest: int, threads: int) -> None:
        self._tokens = Tokenizer.from_file(folder / "tokenizer.json").compile()
        self._cut, self._fill = Truncation(max_length=longest), Padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.log_severity_level = 3
        self._session = ort.InferenceSession(
            str(folder / "model_quantized.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: Sequence[str] | Sequence[tuple[str, str]]) -> list[Encoding]:
        return self._tokens.encode_batch(list(texts), padding=self._fill, truncation=self._cut)

    def run(self, texts: Sequence[str] | Sequence[tuple[str, str]]) -> Floats:
        rows = self.encode(texts)
        feed = {
            "input_ids": np.array([r.ids for r in rows], np.int64),
            "attention_mask": np.array([r.attention_mask for r in rows], np.int64),
            "token_type_ids": np.array([r.type_ids for r in rows], np.int64),
        }
        return np.asarray(self._session.run(None, feed)[0], np.float32)


class Meaning(_TextModel):
    """bge-small-en-v1.5: turns a text into 384 numbers. Texts about the same thing get similar numbers."""

    def __init__(self, folder: Path, threads: int = 2, *, average: bool = False) -> None:
        super().__init__(folder, 384, threads)
        self._average = average  # some other models describe a text by the mean of all its tokens

    def vectors(self, texts: Sequence[str], batch: int = 32) -> Floats:
        # Texts of similar length go together, so that short ones are not filled up to the longest one
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        parts = [self._describe([texts[i] for i in order[k : k + batch]]) for k in range(0, len(order), batch)]
        rows = np.empty_like(sorted_rows := np.concatenate(parts))
        rows[order] = sorted_rows
        return np.asarray(rows / np.linalg.norm(rows, axis=1, keepdims=True), np.float32)

    def _describe(self, texts: Sequence[str]) -> Floats:
        out = self.run(texts)
        if not self._average:
            return out[:, 0]
        real = np.array([r.attention_mask for r in self.encode(texts)], np.float32)[..., None]
        return np.asarray((out * real).sum(1) / real.sum(1), np.float32)


class Sorter(_TextModel):
    """ms-marco-MiniLM-L-6-v2: reads the question and one passage together and says how well they fit."""

    def __init__(self, folder: Path, threads: int = 2) -> None:
        super().__init__(folder, 320, threads)

    def scores(self, question: str, texts: Sequence[str]) -> Floats:
        return self.run([(question, text) for text in texts])[:, 0]


def load_passages(path: Path) -> list[Passage]:
    return [Passage(**row) for row in json.loads(path.read_text())]


def full_text(passage: Passage) -> str:
    return f"{passage.title}. {passage.text}"


class AdviceSearch:
    def __init__(self, passages: Sequence[Passage], vectors: Floats, meaning: Meaning, sorter: Sorter | None) -> None:
        if len(passages) != len(vectors):
            raise ValueError("the vectors belong to another version of the passages: run `make advice`")
        self.passages = list(passages)
        self._texts = [full_text(p) for p in passages]
        self._words = WordSearch(self._texts)
        self._vectors, self._meaning, self._sorter = vectors, meaning, sorter

    @classmethod
    def load(cls, advice: Path, models: Path) -> "AdviceSearch":
        vectors = np.load(advice / "vectors.npy").astype(np.float32)
        return cls(
            load_passages(advice / "passages.json"),
            vectors,
            Meaning(models / "bge"),
            Sorter(models / "rerank"),
        )

    def by_words(self, question: str, count: int = POOL) -> list[int]:
        return self._words.best(question, count)

    def by_meaning(self, question: str, count: int = POOL) -> list[int]:
        near = self._vectors @ self._meaning.vectors([ASK + question])[0]
        return [int(i) for i in np.argsort(-near, kind="stable")[:count]]

    def by_both(self, question: str, count: int = POOL) -> list[int]:
        return fuse((self.by_words(question), self.by_meaning(question)), count)

    def by_all(self, question: str, count: int = POOL) -> list[int]:
        found = self.by_both(question)
        if self._sorter is None or not found:
            return found[:count]
        scores = self._sorter.scores(question, [self._texts[i] for i in found])
        return [found[int(i)] for i in np.argsort(-scores, kind="stable")[:count]]

    def find(self, question: str, count: int = 4) -> list[Passage]:
        return [self.passages[i] for i in self.by_all(question, count)]
