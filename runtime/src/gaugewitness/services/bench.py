"""The judge service: brings the screen, the camera and the plant model together, one second at a time."""

import logging
from collections import deque

import numpy as np

from gaugewitness.domain.judge import Judge, Look
from gaugewitness.domain.messages import Finding, Gauge, Tags
from gaugewitness.ports import Bus, Expected, PlantModel
from gaugewitness.services import telemetry
from gaugewitness.services.config import Site

log = logging.getLogger(__name__)
SUBJECT = "witness.finding"
FRESH = 3  # a reading older than this many seconds is not used


class Bench:
    def __init__(self, site: Site, plant: PlantModel | None, bus: Bus, window: int = 60) -> None:
        self._site, self._plant, self._bus = site, plant, bus
        self._judge = Judge(site.judge())
        self._past: deque[list[float]] = deque(maxlen=window)
        self._seen: Gauge | None = None
        self._used: Gauge | None = None
        self._last_second = 0

    def gauge(self, message: Gauge) -> None:
        if self._seen is None or message.second > self._seen.second:
            self._seen = message

    def _expected(self, tags: Tags) -> Expected | None:
        if self._plant is None:
            return None
        row = [tags.values.get(name) for name in self._plant.sensors]
        if any(value is None for value in row):
            self._past.clear()  # a hole in the history would look like a jump
            return None
        self._past.append([float(v) for v in row if v is not None])
        if len(self._past) < (self._past.maxlen or 0):
            return None
        return self._plant.expect(np.array(self._past, np.float32))

    def _stands_still(self, seen: Gauge | None) -> bool:
        """A new picture that is bit for bit the one before. Using one late reading twice does not count."""
        before, self._used = self._used, seen or self._used
        return bool(seen and before and seen.second != before.second and seen.picture == before.picture != "")

    async def tags(self, message: Tags) -> Finding | None:
        """Tags set the pace: each new second of tags gives one finding. Old or repeated seconds are ignored."""
        screen = message.values.get(self._site.tag)
        if message.second <= self._last_second or screen is None:
            return None
        self._last_second = message.second
        with telemetry.JUDGING_TIME.time():
            expected = self._expected(message)
            seen = self._seen if self._seen and message.second - self._seen.second < FRESH else None
            same = self._stands_still(seen)
            opinion = self._judge.look(
                Look(
                    screen,
                    seen.value if seen else None,
                    seen.sigma if seen else 0.0,
                    expected.value if expected else None,
                    expected.sigma if expected else 1.0,
                    same_picture=same,
                )
            )
        needle = None if seen is None or seen.value is None else seen.value - self._site.offset
        finding = Finding(
            message.second,
            opinion.verdict.value,
            opinion.changed,
            screen,
            needle,
            expected.value if expected else None,
            expected.sigma if expected else None,
            opinion.difference,
            opinion.pressure,
            opinion.belief,
        )
        await self._bus.publish(SUBJECT, finding.pack(), key=f"finding-{message.second}")
        telemetry.show(finding)
        if opinion.changed:
            log.info("verdict: %s", opinion.verdict)
        return finding
