"""The desk service: what the operator sees. It keeps the log, opens incidents, writes reports and serves the website.

It hears everything over the message bus and has no way to reach the plant.
"""

import asyncio
import hmac
import json
import logging
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from gaugewitness.domain.incidents import Change, Incident, Incidents
from gaugewitness.domain.judge import Verdict
from gaugewitness.domain.messages import Finding, Gauge
from gaugewitness.domain.report import Facts, Report
from gaugewitness.ports import Evidence, Ledger
from gaugewitness.services import telemetry
from gaugewitness.services.config import Site
from gaugewitness.services.writer import Reporter

log = logging.getLogger(__name__)
KEEP = 900  # seconds of history for a freshly opened page


def clock(second: int) -> str:
    return datetime.fromtimestamp(second, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def facts_of(site: Site, incident: Incident) -> Facts:
    first = incident.first
    gauge = first.camera if first.camera is not None else float("nan")
    return Facts(
        site.name,
        site.tag,
        site.unit,
        incident.verdict,
        first.screen,
        gauge,
        first.plant,
        first.plant_sigma,
        clock(incident.started),
    )


class Desk:
    def __init__(self, site: Site, ledger: Ledger, evidence: Evidence, reporter: Reporter | None) -> None:
        self.site, self.ledger, self.evidence, self._reporter = site, ledger, evidence, reporter
        self.incidents = Incidents()
        self.history: deque[Finding] = deque(maxlen=KEEP)
        self.reports: dict[int, Report] = {}
        self.known: dict[int, Incident] = {}
        self.picture = b""
        self.points: list[list[float]] = []
        self._pages: set[asyncio.Queue[str]] = set()
        self._work: set[asyncio.Task[None]] = set()

    async def start(self) -> None:
        """Continue the numbering after a restart. The log itself is the memory."""
        for entry in await self.ledger.newest(500):
            if entry.body.get("event") == "opened":
                self.incidents = Incidents(int(entry.body["incident"]))
                break

    def gauge(self, message: Gauge) -> None:
        self.points = message.points

    async def finding(self, message: Finding) -> None:
        self.history.append(message)
        self._tell("finding", {**asdict(message), "points": self.points})
        change = self.incidents.take(message)
        if change:
            await self._changed(change)

    async def _changed(self, change: Change) -> None:
        incident = change.incident
        self.known[incident.number] = incident
        body: dict[str, Any] = {
            "event": change.kind,
            "incident": incident.number,
            "verdict": incident.verdict.value,
            "tag": self.site.tag,
            "time": clock(incident.ended or incident.history[-1][0]),
        }
        if change.kind == "opened":
            body |= {
                "screen": round(incident.first.screen, 4),
                "gauge": _round(incident.first.camera),
                "expected": _round(incident.first.plant),
            }
            if self.picture:
                body["picture"] = await self.evidence.keep(self.picture)
        await self.ledger.append(body)
        self._tell("incident", describe(incident))
        # A blind camera has no reading to report about, and a closed incident already has its report
        if change.kind != "closed" and self._reporter and incident.first.camera is not None:
            task = asyncio.create_task(self._report(incident))
            self._work.add(task)
            task.add_done_callback(self._work.discard)

    async def _report(self, incident: Incident) -> None:
        assert self._reporter is not None  # noqa: S101 - for the type checker
        verdict = incident.verdict
        report = await self._reporter.write(facts_of(self.site, incident))
        if incident.verdict is not verdict:
            return  # the name of the alarm changed while this was written; a newer report is on its way
        self.reports[incident.number] = report
        await self.ledger.append(
            {
                "event": "report",
                "incident": incident.number,
                "written_by": report.written_by,
                "steps": [s.text for s in report.steps],
                "refused": len(report.refused),
            }
        )
        self._tell("report", {"incident": incident.number})

    async def answer(self, number: int, by: str, note: str) -> None:
        await self.ledger.append(
            {
                "event": "answered",
                "incident": number,
                "by": by,
                "note": note,
                "time": clock(int(datetime.now(UTC).timestamp())),
            }
        )
        self._tell("answered", {"incident": number, "by": by})

    def _tell(self, kind: str, data: dict[str, Any]) -> None:
        text = f"event: {kind}\ndata: {json.dumps(data)}\n\n"
        for page in self._pages:
            if page.full():
                page.get_nowait()  # a slow page loses its oldest message; the service never waits for it
            page.put_nowait(text)

    async def stream(self) -> AsyncIterator[str]:
        page: asyncio.Queue[str] = asyncio.Queue(maxsize=60)
        self._pages.add(page)
        try:
            while True:
                try:
                    yield await asyncio.wait_for(page.get(), 15)
                except TimeoutError:
                    yield ": still here\n\n"
        finally:
            self._pages.discard(page)


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def describe(incident: Incident) -> dict[str, Any]:
    return {
        "number": incident.number,
        "started": clock(incident.started),
        "ended": incident.ended and clock(incident.ended),
        "verdict": incident.verdict,
        "screen": incident.first.screen,
        "gauge": incident.first.camera,
        "expected": incident.first.plant,
        "history": [[clock(s), v] for s, v in incident.history],
    }


class Answer(BaseModel):
    by: str = Field(min_length=2, max_length=60)
    note: str = Field(min_length=3, max_length=600)


def build(desk: Desk, token: str, web: Path | None = None) -> FastAPI:
    app = FastAPI(title="GaugeWitness", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")

    def signed_in(authorization: Annotated[str, Header()] = "") -> None:
        given = authorization.removeprefix("Bearer ").encode()
        if not token or not hmac.compare_digest(given, token.encode()):
            raise HTTPException(401, "a valid token is needed", {"WWW-Authenticate": "Bearer"})

    def one(number: int) -> Incident:
        if number not in desk.known:
            raise HTTPException(404, "no such incident since the last start; see the log")
        return desk.known[number]

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        last = desk.history[-1].second if desk.history else 0
        late = int(datetime.now(UTC).timestamp()) - last
        return {"ok": late < 10, "seconds_since_last_finding": late if last else None}

    @app.get("/api/site")
    def site() -> dict[str, Any]:
        return desk.site.model_dump()

    @app.get("/api/history")
    def history(seconds: Annotated[int, Query(ge=1, le=KEEP)] = 300) -> list[dict[str, Any]]:
        return [asdict(f) for f in list(desk.history)[-seconds:]]

    @app.get("/api/live")
    def live() -> StreamingResponse:
        return StreamingResponse(
            desk.stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/picture", response_class=Response)
    def picture() -> Response:
        if not desk.picture:
            raise HTTPException(503, "no picture yet")
        return Response(desk.picture, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/evidence/{mark}", response_class=Response)
    async def evidence(mark: str) -> Response:
        data = await desk.evidence.fetch(mark)
        if data is None:
            raise HTTPException(404, "no such picture")
        return Response(
            data, media_type="image/jpeg", headers={"Cache-Control": "private, immutable, max-age=31536000"}
        )

    @app.get("/api/incidents")
    def incidents() -> list[dict[str, Any]]:
        return [describe(i) for i in sorted(desk.known.values(), key=lambda i: -i.number)]

    @app.get("/api/incidents/{number}/report")
    def report(number: int) -> dict[str, Any]:
        incident = one(number)
        if number not in desk.reports:
            raise HTTPException(
                404, "the report is being written" if incident.verdict is not Verdict.BLIND else "no report"
            )
        return asdict(desk.reports[number])

    @app.post("/api/incidents/{number}/answer", status_code=201, dependencies=[Depends(signed_in)])
    async def answer(number: int, body: Answer) -> dict[str, bool]:
        one(number)
        await desk.answer(number, body.by, body.note)
        return {"saved": True}

    @app.get("/api/ledger")
    async def ledger(count: Annotated[int, Query(ge=1, le=500)] = 50) -> list[dict[str, Any]]:
        return [asdict(e) for e in await desk.ledger.newest(count)]

    @app.get("/api/ledger/check")
    async def check() -> dict[str, Any]:
        broken = await desk.ledger.broken_at()
        return {"whole": broken is None, "first_broken": broken}

    @app.get("/metrics", response_class=Response)
    def metrics() -> Response:
        return Response(*telemetry.page())

    if web and web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    return app
