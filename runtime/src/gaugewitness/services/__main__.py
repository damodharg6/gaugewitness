"""Starts one service: python -m gaugewitness.services eye | tap | bench | desk"""

import argparse
import asyncio
import logging
import os
import time
from collections.abc import Awaitable, Callable
from typing import Any

import uvicorn
from prometheus_client import start_http_server

from gaugewitness.adapters.advice import AdviceSearch
from gaugewitness.adapters.bus import NatsBus
from gaugewitness.adapters.ledgers import PostgresEvidence, PostgresLedger
from gaugewitness.adapters.llm import ChatWriter
from gaugewitness.adapters.models import OnnxGaugeReader, OnnxPlantModel
from gaugewitness.adapters.plant_io import HttpCamera, OpcUaTags
from gaugewitness.domain.messages import BadMessageError, Finding, Gauge, Message, Tags
from gaugewitness.services import bench, eye, tap
from gaugewitness.services.config import Config
from gaugewitness.services.desk import Desk, build
from gaugewitness.services.writer import SHAPE, Reporter

log = logging.getLogger("witness")


async def every_second(work: Callable[[int], Awaitable[Any]]) -> None:
    """Runs `work` once for each second of our own clock. If one second takes too long, the next ones are skipped."""
    done = 0
    while True:
        now = time.time()
        if int(now) > done:
            done = int(now)
            await work(done)
        await asyncio.sleep(max(0.0, done + 1 - time.time()))


async def hear[M: Message](
    bus: NatsBus, subject: str, reader: str, kind: type[M], use: Callable[[M], Awaitable[Any]]
) -> None:
    async for data in bus.listen(subject, reader):
        try:
            message = kind.unpack(data)
        except BadMessageError as error:
            log.error("a message on %s was not understood: %s", subject, error)
            continue
        await use(message)


async def run_eye(config: Config, bus: NatsBus) -> None:
    reader = OnnxGaugeReader(config.models / "reader.onnx")
    await every_second(eye.Eye(HttpCamera(config.camera), reader, bus, config.load_site()).look)


async def run_tap(config: Config, bus: NatsBus) -> None:
    while True:
        source = OpcUaTags(config.opcua, config.folder)
        try:
            await source.open()
            await every_second(tap.Tap(source, bus).look)
        except (OSError, TimeoutError, ConnectionError) as error:
            log.warning("no connection to the plant (%s), trying again", type(error).__name__)
            await asyncio.sleep(2)


async def run_bench(config: Config, bus: NatsBus) -> None:
    plant = OnnxPlantModel(config.models / "plant.onnx", config.models / "plant.json")
    judge = bench.Bench(config.load_site(), plant, bus, plant.window)

    async def gauge(message: Gauge) -> None:
        judge.gauge(message)

    await asyncio.gather(
        hear(bus, eye.SUBJECT, "bench-gauge", Gauge, gauge),
        hear(bus, tap.SUBJECT, "bench-tags", Tags, judge.tags),
    )


async def run_desk(config: Config, bus: NatsBus) -> None:
    ledger = PostgresLedger(config.database.get_secret_value())
    await ledger.open()
    writer = ChatWriter(config.llm_url, config.llm_model, SHAPE) if config.llm_url else None
    reporter = Reporter(AdviceSearch.load(config.advice, config.models), writer, config.llm_model)
    desk = Desk(config.load_site(), ledger, PostgresEvidence(ledger), reporter)
    await desk.start()

    async def pictures() -> None:
        async for data in bus.overhear(eye.LIVE):
            desk.picture = data

    async def gauge(message: Gauge) -> None:
        desk.gauge(message)

    app = build(desk, config.token.get_secret_value(), config.web)
    server = uvicorn.Server(uvicorn.Config(app, host=config.host, port=config.port, log_level="warning"))
    await asyncio.gather(
        server.serve(),
        pictures(),
        hear(bus, eye.SUBJECT, "desk-gauge", Gauge, gauge),
        hear(bus, bench.SUBJECT, "desk-finding", Finding, desk.finding),
    )


SERVICES = {"eye": run_eye, "tap": run_tap, "bench": run_bench, "desk": run_desk}


async def start(name: str) -> None:
    config = Config()
    bus = NatsBus(config.nats)
    await bus.open()
    if name != "desk":  # the desk has its own web server and shows its numbers there
        start_http_server(config.metrics_port)
    log.info("%s is running", name)
    await SERVICES[name](config, bus)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=SERVICES)
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(start(parser.parse_args().service))


if __name__ == "__main__":
    main()
