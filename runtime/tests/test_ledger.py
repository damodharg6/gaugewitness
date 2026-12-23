from dataclasses import replace

from gaugewitness.domain.ledger import Entry, first_broken, following


def _chain(count: int) -> list[Entry]:
    out: list[Entry] = []
    for i in range(count):
        out.append(following(out[-1] if out else None, {"event": "opened", "incident": i, "screen": 1.13}))
    return out


def test_an_untouched_log_is_whole() -> None:
    assert first_broken([]) is None
    assert first_broken(_chain(20)) is None


def test_a_changed_value_is_found() -> None:
    log = _chain(9)
    log[4] = replace(log[4], body={**log[4].body, "screen": 1.58})
    assert first_broken(log) == 5


def test_a_removed_entry_is_found() -> None:
    log = _chain(9)
    del log[3]
    assert first_broken(log) == 4


def test_a_forged_entry_with_a_fitting_mark_breaks_the_next_one() -> None:
    log = _chain(9)
    forged = following(log[3], {"event": "nothing happened"})
    log[4] = forged
    assert first_broken(log) == 6


def test_the_order_of_the_keys_does_not_matter() -> None:
    assert following(None, {"a": 1, "b": 2}).mark == following(None, {"b": 2, "a": 1}).mark
