from gaugewitness.domain.words import WordSearch, fuse, words

TEXTS = (
    "T0832 Manipulation of View. Adversaries manipulate the information reported to operators.",
    "Place the physical mode switch into run position.",
    "Create and test strong backups of the logic of PLCs.",
)


def test_exact_terms_are_found() -> None:
    search = WordSearch(TEXTS)
    assert search.best("t0832", 3) == [0]
    assert search.best("Which position should the mode switch have?", 3)[0] == 1


def test_plural_and_singular_meet() -> None:
    assert words("Backups of PLCs") == words("backup PLC")
    assert WordSearch(TEXTS).best("one backup", 3) == [2]


def test_nothing_in_common_gives_nothing() -> None:
    assert WordSearch(TEXTS).best("the banana", 3) == []


def test_fusing_prefers_what_both_searches_found() -> None:
    assert fuse([[7, 1, 2], [3, 1, 9]], 2)[0] == 1
