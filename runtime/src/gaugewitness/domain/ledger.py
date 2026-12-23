"""A log that shows if somebody changed it later.

Each entry holds the fingerprint of the entry before it. Changing or removing one entry breaks every
fingerprint after it. This does not prevent a change, it makes one visible; the newest fingerprint should
therefore also be kept somewhere else, for example printed on the shift report.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

FIRST = "0" * 64


@dataclass(frozen=True, slots=True)
class Entry:
    number: int
    body: dict[str, Any]
    before: str
    mark: str


def fingerprint(number: int, before: str, body: dict[str, Any]) -> str:
    """The same content always gives the same text, whatever the order of the keys."""
    text = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(f"{number}\n{before}\n{text}".encode()).hexdigest()


def following(last: Entry | None, body: dict[str, Any]) -> Entry:
    number, before = (last.number + 1, last.mark) if last else (1, FIRST)
    return Entry(number, body, before, fingerprint(number, before, body))


def first_broken(entries: Iterable[Entry]) -> int | None:
    """The number of the first entry that does not fit, or None if the log is whole."""
    number, before = 1, FIRST
    for entry in entries:
        fits = entry.number == number and entry.before == before
        if not fits or entry.mark != fingerprint(entry.number, entry.before, entry.body):
            return number
        number, before = number + 1, entry.mark
    return None
