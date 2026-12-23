"""Numbers for Prometheus."""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from gaugewitness.domain.judge import Verdict
from gaugewitness.domain.messages import Finding

PICTURES = Counter("witness_pictures_total", "Pictures taken, by what came of them", ["result"])
TAGS = Counter("witness_tag_reads_total", "Reads of all tags from the control system")
READING_TIME = Histogram(
    "witness_reading_seconds", "Time to read one picture", buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.5, 1)
)
JUDGING_TIME = Histogram(
    "witness_judging_seconds",
    "Time for one second of judging",
    buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.1, 0.5),
)
REPORTS = Counter("witness_reports_total", "Alarm reports, by who wrote the text", ["writer"])
VERDICT = Gauge("witness_verdict", "1 for the present verdict, 0 for the others", ["verdict"])
DIFFERENCE = Gauge("witness_difference", "Camera minus screen, in the gauge's unit")


def show(finding: Finding) -> None:
    for verdict in Verdict:
        VERDICT.labels(verdict.value).set(verdict.value == finding.verdict)
    DIFFERENCE.set(finding.difference)


def page() -> tuple[bytes, int, None, str]:
    """Body, status, headers and type, in the order in which FastAPI's `Response` takes them."""
    return generate_latest(), 200, None, CONTENT_TYPE_LATEST
