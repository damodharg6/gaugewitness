"""The camera service: takes one picture a second, reads the gauge and publishes the reading."""

import asyncio
import hashlib
import logging

import httpx
from PIL import UnidentifiedImageError

from gaugewitness.adapters.models import open_picture
from gaugewitness.domain.messages import Gauge
from gaugewitness.domain.trust import settle
from gaugewitness.ports import Bus, Camera, GaugeReader
from gaugewitness.services import telemetry
from gaugewitness.services.config import Site

log = logging.getLogger(__name__)
SUBJECT = "witness.gauge"
LIVE = "live.picture"


class Eye:
    def __init__(self, camera: Camera, reader: GaugeReader, bus: Bus, site: Site) -> None:
        self._camera, self._reader, self._bus, self._site = camera, reader, bus, site
        self._face = site.marked()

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
            result = settle(seen.points, seen.spread, seen.guess, self._face) if seen.clear else None
            await self._bus.shout(LIVE, data)
            telemetry.PICTURES.labels("read" if result else "not_trusted").inc()
            span = self._site.high - self._site.low
            value = None if result is None else self._site.low + result[0] * span
            sigma = 0.0 if result is None else result[1] * span
            message = Gauge(second, value, sigma, hashlib.sha256(data).hexdigest(), seen.points)
        await self._bus.publish(SUBJECT, message.pack(), key=f"gauge-{second}")
        return message
