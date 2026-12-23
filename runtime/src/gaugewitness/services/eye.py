"""The camera service: takes one picture a second, reads the gauge and publishes the reading."""

import asyncio
import hashlib
import logging
import math

import httpx
from PIL import UnidentifiedImageError

from gaugewitness.adapters.models import open_picture
from gaugewitness.domain.geometry import UnreadableDialError, from_rows, read_dial, reading_spread
from gaugewitness.domain.messages import Gauge
from gaugewitness.ports import Bus, Camera, GaugeReader, Seen
from gaugewitness.services import telemetry
from gaugewitness.services.config import Site

log = logging.getLogger(__name__)
SUBJECT = "witness.gauge"
LIVE = "live.picture"
# A share of the scale. Above this the reader does not trust itself, and the second counts as not readable.
MOST_DOUBT = 0.06
GUESS_ROOM = 0.10


def trusted(seen: Seen) -> tuple[float, float] | None:
    """The reading and its spread as shares of the scale, or None if the picture should not be believed."""
    try:
        dial = from_rows(seen.points)
        fraction, spread = read_dial(dial), reading_spread(dial, seen.spread)
    except UnreadableDialError:
        return None
    # The second opinion is rough, so only a clear disagreement counts
    doubt = math.hypot(spread, max(0.0, abs(fraction - seen.guess) - GUESS_ROOM))
    return (fraction, spread) if doubt < MOST_DOUBT else None


class Eye:
    def __init__(self, camera: Camera, reader: GaugeReader, bus: Bus, site: Site) -> None:
        self._camera, self._reader, self._bus, self._site = camera, reader, bus, site

    async def look(self, second: int) -> Gauge:
        """One second of work. A camera that does not answer is a normal event and gives an empty reading."""
        try:
            data = await self._camera.picture()
            picture = open_picture(data, self._site.box)
        except (httpx.HTTPError, UnidentifiedImageError, OSError) as error:
            log.warning("no picture: %s", type(error).__name__)
            telemetry.PICTURES.labels("missing").inc()
            message = Gauge(second)
        else:
            with telemetry.READING_TIME.time():
                seen = await asyncio.to_thread(self._reader.see, picture)
            result = trusted(seen)
            await self._bus.shout(LIVE, data)
            telemetry.PICTURES.labels("read" if result else "not_trusted").inc()
            span = self._site.high - self._site.low
            value = None if result is None else self._site.low + result[0] * span
            sigma = 0.0 if result is None else result[1] * span
            message = Gauge(second, value, sigma, hashlib.sha256(data).hexdigest(), seen.points)
        await self._bus.publish(SUBJECT, message.pack(), key=f"gauge-{second}")
        return message
