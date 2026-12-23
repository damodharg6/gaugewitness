"""Word search (BM25). It finds exact terms such as T0832 that meaning search tends to miss."""

import math
import re
from collections import Counter
from collections.abc import Sequence

STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "by",
        "can",
        "could",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "may",
        "me",
        "my",
        "no",
        "not",
        "of",
        "on",
        "or",
        "our",
        "should",
        "so",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
    ]
)
K, B = 1.2, 0.75


def words(text: str) -> list[str]:
    found = re.findall(r"[a-z0-9]+(?:\.[0-9]+)*", text.lower())
    return [_stem(w) for w in found if w not in STOP]


def _stem(word: str) -> str:
    """Only plurals and the commonest endings. More would help little and would confuse technical words."""
    for end, new, rest in (("ies", "y", 3), ("sses", "ss", 2), ("ing", "", 4), ("ed", "", 4), ("s", "", 3)):
        if word.endswith(end) and len(word) - len(end) >= rest and not word.endswith("ss"):
            return word[: -len(end)] + new
    return word


class WordSearch:
    def __init__(self, texts: Sequence[str]) -> None:
        counts = [Counter(words(text)) for text in texts]
        self._lengths = [sum(c.values()) for c in counts]
        self._usual = sum(self._lengths) / max(1, len(self._lengths))
        self._where: dict[str, list[tuple[int, int]]] = {}
        for number, count in enumerate(counts):
            for word, times in count.items():
                self._where.setdefault(word, []).append((number, times))

    def best(self, question: str, count: int) -> list[int]:
        """Positions of the best texts, best first. Texts without any of the words are left out."""
        scores: Counter[int] = Counter()
        total = len(self._lengths)
        for word in set(words(question)):
            places = self._where.get(word, [])
            rare = math.log(1 + (total - len(places) + 0.5) / (len(places) + 0.5))
            for number, times in places:
                size = 1 - B + B * self._lengths[number] / self._usual
                scores[number] += rare * times * (K + 1) / (times + K * size)  # type: ignore[assignment]
        return [number for number, _ in sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:count]]


def fuse(lists: Sequence[Sequence[int]], count: int) -> list[int]:
    """Reciprocal rank fusion: what several searches put near the top wins. No tuning of scores is needed."""
    scores: Counter[int] = Counter()
    for found in lists:
        for place, number in enumerate(found):
            scores[number] += 1 / (60 + place)  # type: ignore[assignment]
    return [number for number, _ in sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:count]]
