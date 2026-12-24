import asyncio
import io
from collections.abc import Iterable, Sequence
from typing import Any

import httpx
import numpy as np
from fastapi.testclient import TestClient
from gaugewitness.adapters.bus import MemoryBus
from gaugewitness.adapters.ledgers import MemoryEvidence, MemoryLedger
from gaugewitness.adapters.models import LEAST_CONTRAST, contrast
from gaugewitness.domain.messages import BadMessageError, Finding, Gauge, Tags
from gaugewitness.ports import Expected, Picture, Seen
from gaugewitness.services.bench import Bench
from gaugewitness.services.config import Site
from gaugewitness.services.desk import Desk, build
from gaugewitness.services.eye import Eye
from gaugewitness.services.tap import Tap
from numpy.typing import NDArray
from PIL import Image

SITE = Site(name="Boiler room", tag="P", unit="bar", high=2.5, gauge_error=0.02)
TOKEN = "for-tests-only"  # noqa: S105


def _dial(fraction: float) -> list[list[float]]:
    """A round gauge with a scale of 270 degrees that begins at the lower left."""

    def at(share: float, far: float = 0.35) -> list[float]:
        angle = np.deg2rad(135 + 270 * share)
        return [0.5 + far * float(np.cos(angle)), 0.5 + far * float(np.sin(angle))]

    return [[0.5, 0.5], at(fraction, 0.3), *(at(s) for s in (0, 0.25, 0.5, 0.75, 1))]


def _jpeg(shade: int = 90) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (224, 224), (shade, shade, shade)).save(out, "JPEG")
    return out.getvalue()


class _Camera:
    def __init__(self, *pictures: bytes | Exception) -> None:
        self.pictures = list(pictures)

    async def picture(self) -> bytes:
        now = self.pictures.pop(0)
        if isinstance(now, Exception):
            raise now
        return now


class _Reader:
    def __init__(self, seen: Seen) -> None:
        self.seen = seen

    def see(self, picture: Picture) -> Seen:
        assert picture.shape == (224, 224, 3)
        return self.seen


class _Model:
    sensors: Sequence[str] = ("P", "T")

    """Knows the pressure from the other sensors: one value for each second that it is asked."""

    def __init__(self, values: Iterable[float]) -> None:
        self.values = iter(values)

    def expect(self, past: NDArray[np.float32]) -> Expected:
        assert past.shape == (5, 2)
        return Expected(next(self.values), 0.05)


SURE = [0.004] * 7


def test_the_eye_turns_a_picture_into_a_value() -> None:
    async def run() -> Gauge:
        eye = Eye(_Camera(_jpeg()), _Reader(Seen(_dial(0.6), SURE, 0.61)), MemoryBus(), SITE)
        return await eye.look(7)

    message = asyncio.run(run())
    assert message.value is not None
    assert abs(message.value - 1.5) < 0.01
    assert Gauge.unpack(message.pack()) == message


def test_the_eye_uses_the_marks_of_the_installation() -> None:
    marked = SITE.model_copy(update={"face": [(x + 0.2, y) for x, y in [_dial(0)[0], *_dial(0)[2:]]]})

    async def run() -> Gauge:
        return await Eye(_Camera(_jpeg()), _Reader(Seen(_dial(0.6), SURE, 0.6)), MemoryBus(), marked).look(7)

    assert asyncio.run(run()).value is None  # the gauge is not where the camera was mounted for


def test_what_the_network_marks_on_a_covered_lens_is_not_believed() -> None:
    async def run() -> Gauge:
        seen = Seen(_dial(0.6), SURE, 0.6, clear=False)
        return await Eye(_Camera(_jpeg()), _Reader(seen), MemoryBus(), SITE).look(7)

    assert asyncio.run(run()).value is None


def test_a_covered_lens_has_no_contrast() -> None:
    dice = np.random.default_rng(1)
    dial = np.full((224, 224, 3), 90, np.uint8)
    dial[40:180, 40:180] = 200
    assert contrast(dial) > 100
    assert contrast(dice.normal(30, 3, (224, 224, 3)).clip(0, 255).astype(np.uint8)) < LEAST_CONTRAST


def test_a_dead_camera_gives_an_empty_reading_and_no_crash() -> None:
    async def run() -> list[Gauge]:
        broken = _Camera(httpx.ConnectError("gone"), b"not a picture")
        eye = Eye(broken, _Reader(Seen(_dial(0.6), SURE, 0.6)), MemoryBus(), SITE)
        return [await eye.look(1), await eye.look(2)]

    assert [m.value for m in asyncio.run(run())] == [None, None]


def test_the_tap_leaves_out_values_that_are_not_numbers() -> None:
    class Source:
        async def read(self) -> dict[str, float]:
            return {"P": 1.2, "T": float("nan")}

    assert asyncio.run(Tap(Source(), MemoryBus()).look(3)).values == {"P": 1.2}


async def _run_bench(screen: list[float], needle: list[float]) -> list[Finding]:
    bench = Bench(SITE, _Model(needle[4:]), MemoryBus(), window=5)
    out = []
    for i, (s, n) in enumerate(zip(screen, needle, strict=True), 1):
        bench.gauge(Gauge(i, n, 0.01, f"{i}"))
        found = await bench.tags(Tags(i, {"P": s, "T": 40.0}))
        assert found is not None
        out.append(found)
    return out


def test_a_lie_on_the_screen_is_named() -> None:
    needle = [1.1] * 20 + [1.1 + 0.02 * i for i in range(30)]
    found = asyncio.run(_run_bench([1.1] * 50, needle))
    assert {f.verdict for f in found[:20]} == {"agree"}
    assert found[-1].verdict == "screen_false"


def test_old_seconds_and_repeats_are_ignored() -> None:
    async def run() -> list[Finding | None]:
        bench = Bench(SITE, None, MemoryBus())
        return [await bench.tags(Tags(s, {"P": 1.0})) for s in (5, 5, 4, 6)]

    assert [f is None for f in asyncio.run(run())] == [False, True, True, False]


def test_a_standing_picture_is_noticed_but_a_late_one_is_not() -> None:
    async def run(marks: list[str], seconds: list[int]) -> list[str]:
        bench, out = Bench(SITE, None, MemoryBus()), []
        for i, (mark, second) in enumerate(zip(marks, seconds, strict=True), 1):
            bench.gauge(Gauge(second, 1.0, 0.01, mark))
            found = await bench.tags(Tags(i, {"P": 1.0}))
            out.append(found.verdict if found else "")
        return out

    many = 40
    assert asyncio.run(run(["same"] * many, list(range(1, many + 1))))[-1] == "blind"
    late = [i - i % 2 for i in range(1, many + 1)]  # every reading arrives once for two seconds
    assert asyncio.run(run([str(s) for s in late], late))[-1] == "agree"


def _finding(second: int, verdict: str, screen: float = 1.1, gauge: float = 1.5) -> Finding:
    return Finding(second, verdict, False, screen, gauge, 1.45, 0.05, gauge - screen, 1.0, 5.0)


def _desk() -> tuple[Desk, TestClient]:
    desk = Desk(SITE, MemoryLedger(), MemoryEvidence(), None)
    desk.picture = _jpeg()
    return desk, TestClient(build(desk, TOKEN))


async def _feed(desk: Desk, verdicts: list[str]) -> None:
    for i, verdict in enumerate(verdicts, 1_700_000_000):
        await desk.finding(_finding(i, verdict))


def test_one_alarm_is_one_incident_with_its_picture_in_the_log() -> None:
    desk, web = _desk()
    asyncio.run(_feed(desk, ["agree", "watch", "unclear", "unclear", "screen_false", "screen_false", "agree"]))
    listed: list[dict[str, Any]] = web.get("/api/incidents").json()
    assert len(listed) == 1
    assert listed[0]["verdict"] == "screen_false"
    assert listed[0]["ended"] is not None
    log = web.get("/api/ledger").json()
    assert [e["body"]["event"] for e in log] == ["closed", "renamed", "opened"]
    assert web.get(f"/api/evidence/{log[-1]['body']['picture']}").content == desk.picture
    assert web.get("/api/ledger/check").json() == {"whole": True, "first_broken": None}


def test_only_a_signed_in_operator_may_answer() -> None:
    desk, web = _desk()
    asyncio.run(_feed(desk, ["screen_false"]))
    body = {"by": "Shift leader", "note": "Gauge read by hand: 1.5 bar"}
    assert web.post("/api/incidents/1/answer", json=body).status_code == 401
    assert (
        web.post("/api/incidents/1/answer", json=body, headers={"Authorization": "Bearer wrong"}).status_code == 401
    )
    good = {"Authorization": f"Bearer {TOKEN}"}
    assert web.post("/api/incidents/1/answer", json=body, headers=good).status_code == 201
    assert web.get("/api/ledger").json()[0]["body"]["note"] == body["note"]
    assert web.post("/api/incidents/9/answer", json=body, headers=good).status_code == 404


def test_without_a_token_in_the_settings_nobody_can_answer() -> None:
    desk = Desk(SITE, MemoryLedger(), MemoryEvidence(), None)
    asyncio.run(_feed(desk, ["screen_false"]))
    body = {"by": "Somebody", "note": "hello"}
    headers = {"Authorization": "Bearer "}
    assert TestClient(build(desk, "")).post("/api/incidents/1/answer", json=body, headers=headers).status_code == 401


def test_the_numbering_goes_on_after_a_restart() -> None:
    async def run() -> int:
        ledger = MemoryLedger()
        first = Desk(SITE, ledger, MemoryEvidence(), None)
        await _feed(first, ["screen_false", "agree", "screen_false"])
        second = Desk(SITE, ledger, MemoryEvidence(), None)
        await second.start()
        await _feed(second, ["agree", "unclear"])
        assert second.incidents.current is not None
        return second.incidents.current.number

    assert asyncio.run(run()) == 3


def test_a_message_from_another_version_is_refused() -> None:
    for data in (b'{"v":2,"second":1}', b"not json", b'{"v":1,"second":1,"new":3}', b"[]"):
        try:
            Tags.unpack(data)
        except BadMessageError:
            continue
        raise AssertionError(data)


def test_the_bus_counts_a_repeated_key_once() -> None:
    async def run() -> int:
        bus, heard = MemoryBus(), []

        async def listen() -> None:
            async for data in bus.listen("witness.>", "x"):
                heard.append(data)

        task = asyncio.create_task(listen())
        await asyncio.sleep(0)
        for key in ("a", "a", "b"):
            await bus.publish("witness.tags", b"1", key=key)
        await asyncio.sleep(0.01)
        task.cancel()
        return len(heard)

    assert asyncio.run(run()) == 2
