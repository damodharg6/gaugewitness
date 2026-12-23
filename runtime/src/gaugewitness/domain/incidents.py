"""Turns the judge's opinions into incidents: one entry from the start of an alarm until it is over."""

from dataclasses import dataclass, field

from gaugewitness.domain.judge import ALARMS, Verdict
from gaugewitness.domain.messages import Finding

SERIOUS = frozenset({*ALARMS, Verdict.BLIND})


@dataclass(slots=True)
class Incident:
    number: int
    started: int  # second
    verdict: Verdict
    first: Finding  # what was measured when it began
    ended: int | None = None
    history: list[tuple[int, Verdict]] = field(default_factory=list)

    @property
    def open(self) -> bool:
        return self.ended is None


@dataclass(frozen=True, slots=True)
class Change:
    kind: str  # "opened", "renamed" or "closed"
    incident: Incident


class Incidents:
    def __init__(self, last_number: int = 0) -> None:
        self._number = last_number
        self.current: Incident | None = None

    def take(self, finding: Finding) -> Change | None:
        """At most one change for each second."""
        verdict = Verdict(finding.verdict)
        now = self.current
        if now is None:
            if verdict not in SERIOUS:
                return None
            self._number += 1
            self.current = Incident(
                self._number, finding.second, verdict, finding, history=[(finding.second, verdict)]
            )
            return Change("opened", self.current)
        if verdict not in SERIOUS:
            now.ended, self.current = finding.second, None
            return Change("closed", now)
        if verdict is not now.verdict:
            now.verdict = verdict
            now.history.append((finding.second, verdict))
            return Change("renamed", now)
        return None
