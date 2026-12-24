"""What a technician does once after mounting the camera: mark the scale and compare the gauge with the screen.

    python -m gaugewitness.services install --seconds 300 > site.json

Do this while the plant is known to be healthy, and look at the gauge yourself: from now on, the difference that is
measured here counts as normal. The reader's small error depends on where the needle stands, so give the
needle time to move: after one minute instead of five, 8 of 10 installations blamed a healthy camera later.
"""

import asyncio
from dataclasses import dataclass
from statistics import median

from gaugewitness.adapters.models import open_picture
from gaugewitness.domain.trust import Face, settle
from gaugewitness.ports import Camera, GaugeReader, Seen, TagSource
from gaugewitness.services.config import Site

SMALLEST_ERROR = 0.008  # of the scale. A gauge of class 1.6 may be wrong by twice as much


class InstallationError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Pair:
    seen: Seen
    screen: float


def measure(site: Site, pairs: list[Pair]) -> Site:
    """The marks, the constant difference between gauge and screen, and how much the two usually differ."""
    clear = [p for p in pairs if p.seen.clear]
    if not clear:
        raise InstallationError("the pictures show nothing: is the lens covered?")
    face = Face.learn([p.seen.points for p in clear])
    span = site.high - site.low
    off = []
    for p in clear:
        read = settle(p.seen.points, p.seen.spread, p.seen.guess, face)
        if read:
            off.append(site.low + read[0] * span - p.screen)
    if len(off) < len(pairs) / 2:
        raise InstallationError(
            f"only {len(off)} of {len(pairs)} pictures could be read: move the camera or clean the glass"
        )
    offset = median(off)
    if abs(offset) > 0.05 * span:
        raise InstallationError(f"the gauge and the screen differ by {offset:.3f} {site.unit}: find out why first")
    usual = 1.4826 * median(abs(v - offset) for v in off)
    return site.model_copy(
        update={
            "face": [(round(x, 5), round(y, 5)) for x, y in face.points],
            "offset": round(offset, 5),
            "gauge_error": round(max(SMALLEST_ERROR * span, usual), 5),
        }
    )


async def collect(site: Site, camera: Camera, reader: GaugeReader, tags: TagSource, seconds: int) -> list[Pair]:
    pairs = []
    for _ in range(seconds):
        data, values = await asyncio.gather(camera.picture(), tags.read())
        seen = await asyncio.to_thread(reader.see, open_picture(data, site.box))
        if site.tag not in values:
            raise InstallationError(f"the control system has no value {site.tag}")
        pairs.append(Pair(seen, values[site.tag]))
        await asyncio.sleep(1)
    return pairs
