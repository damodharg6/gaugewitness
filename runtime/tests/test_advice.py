from collections.abc import Sequence

import numpy as np
import pytest
from gaugewitness.adapters.advice import AdviceSearch, Floats, Passage

PASSAGES = [
    Passage(1, "MITRE", "Technique T0832, Manipulation of View", "", "Operators see false values."),
    Passage(2, "MITRE", "Technique T0809, Data Destruction", "", "Files are destroyed."),
    Passage(3, "MITRE", "Data Backup against T0809, Data Destruction", "", "Keep remote backups."),
]
VECTORS = np.eye(3, dtype=np.float32)


class _Near:
    """Always finds passage 1 closest, then 3, then 2."""

    def vectors(self, texts: Sequence[str]) -> Floats:
        return np.tile(np.array([[3, 1, 2]], np.float32), (len(texts), 1))


SEARCH = AdviceSearch(PASSAGES, VECTORS, _Near())


def test_finds_the_nearest_meaning_when_no_word_matches() -> None:
    assert [p.id for p in SEARCH.find("the screen lies", 3)] == [1, 3, 2]


def test_a_word_match_moves_a_passage_up() -> None:
    assert [p.id for p in SEARCH.find("remote", 2)] == [3, 1]


def test_a_code_in_the_question_comes_before_the_meaning() -> None:
    assert [p.id for p in SEARCH.find("what helps against t0809?", 3)] == [3, 2, 1]


def test_old_vectors_are_refused() -> None:
    with pytest.raises(ValueError, match="make advice"):
        AdviceSearch(PASSAGES, VECTORS[:2], _Near())
