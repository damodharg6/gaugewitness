"""The tag service: reads the values the control system reports and passes them on. It never writes."""

import logging
import math

from gaugewitness.domain.messages import Tags
from gaugewitness.ports import Bus, TagSource
from gaugewitness.services import telemetry

log = logging.getLogger(__name__)
SUBJECT = "witness.tags"


class Tap:
    def __init__(self, source: TagSource, bus: Bus) -> None:
        self._source, self._bus = source, bus

    async def look(self, second: int) -> Tags:
        values = {name: value for name, value in (await self._source.read()).items() if math.isfinite(value)}
        message = Tags(second, values)
        await self._bus.publish(SUBJECT, message.pack(), key=f"tags-{second}")
        telemetry.TAGS.inc()
        return message
