import asyncio
import json
from dataclasses import replace
from typing import cast

import pytest
from gaugewitness.adapters.advice import AdviceSearch, Passage
from gaugewitness.domain.judge import Verdict
from gaugewitness.domain.report import (
    PLAIN,
    QUESTIONS,
    Advice,
    Facts,
    Step,
    plain_report,
    problems,
    what_happened,
)
from gaugewitness.services.writer import Reporter

FACTS = Facts(
    "Boiler room", "P1_PIT01", "bar", Verdict.SCREEN_FALSE, 1.137, 1.552, 1.5, 0.06, "2022-08-12 22:48:40 UTC"
)
SOURCES = [
    Advice(
        "MITRE",
        "Out-of-band",
        "https://a",
        "Use radio to obtain messages from field technicians that can locally obtain status data.",
    ),
    Advice(
        "NIST",
        "6.2.4.5",
        "https://b",
        "Disconnecting infected systems from the network; Transitioning to manual operations.",
    ),
]
WHAT = "The control screen showed 1.14 bar, but the needle of the gauge showed 1.55 bar."
STEPS = [
    Step("Ask field technicians to read the gauge locally and report by radio.", 1),
    Step("Prepare the transition to manual operations and disconnect infected systems.", 2),
]


def test_a_correct_text_is_accepted() -> None:
    assert problems(FACTS, WHAT, STEPS, SOURCES) == []


@pytest.mark.parametrize(
    ("what", "steps", "reason"),
    [
        (WHAT + " The pressure rose by 37 percent.", STEPS, "37 was not measured"),
        (WHAT + " The difference was -0.42 bar.", STEPS, "-0.42 was not measured"),
        ("The screen showed 1.14 bar.", STEPS, "1.55 is missing"),
        (WHAT, STEPS[:1], "1 steps"),
        (WHAT, [*STEPS, Step("Do this at once.", 9)], "source 9 does not exist"),
        (WHAT, [*STEPS, Step("Buy new pumps and paint the hall green.", 2)], "does not say this"),
        (WHAT, [*STEPS, Step("Disconnect infected systems within 15 minutes.", 2)], "15 is not in source 2"),
        (WHAT + " This is the work of Iranian hackers.", STEPS, "blames somebody"),
        (WHAT + " This is definitely an attack.", STEPS, "more certain"),
    ],
)
def test_every_kind_of_bad_text_is_refused(what: str, steps: list[Step], reason: str) -> None:
    assert any(reason in p for p in problems(FACTS, what, steps, SOURCES))


def test_a_phone_number_is_checked_as_a_whole() -> None:
    call = Advice("CISA", "Report", "", "Contact the operations center at 1-844-729-2472 to report the incident.")
    good, short = (Step(f"Contact the operations center at {n} now.", 3) for n in ("1-844-729-2472", "-844-729-2472"))
    assert problems(FACTS, WHAT, [*STEPS, good], [*SOURCES, call]) == []
    assert problems(FACTS, WHAT, [*STEPS, short], [*SOURCES, call]) == ["the number -844-729-2472 is not in source 3"]


def test_the_plain_report_needs_no_language_model() -> None:
    report = plain_report(FACTS, SOURCES)
    assert "1.14 bar" in report.what
    assert "1.55 bar" in report.what
    assert "fits the gauge better" in report.what
    assert [s.source for s in report.steps] == [1, 2]


def test_every_alarm_has_one_plain_step_for_each_question() -> None:
    assert {v: len(q) for v, q in QUESTIONS.items()} == {v: len(p) for v, p in PLAIN.items()}


def test_without_a_plant_model_no_side_is_taken() -> None:
    assert "other sensors" not in what_happened(replace(FACTS, plant=None, plant_sigma=None))


def test_a_blind_camera_is_never_quoted_with_a_reading() -> None:
    text = what_happened(replace(FACTS, verdict=Verdict.BLIND))
    assert f"{FACTS.gauge:.2f}" not in text
    assert f"{FACTS.screen:.2f}" in text


class _Search:
    def find(self, question: str, count: int) -> list[Passage]:
        return [Passage(i, s.source, s.title, s.url, s.text) for i, s in enumerate(SOURCES)]


class _Writer:
    def __init__(self, *answers: str) -> None:
        self.answers, self.asked = list(answers), 0

    async def write(self, system: str, text: str) -> str:
        assert "1.14 bar" in text
        assert "SOURCE 2" in text
        self.asked += 1
        return self.answers.pop(0)


def _write(writer: _Writer | None):  # type: ignore[no-untyped-def]  # noqa: ANN202
    return asyncio.run(Reporter(cast(AdviceSearch, _Search()), writer, "a model").write(FACTS))


GOOD = json.dumps({"what": WHAT, "steps": [{"text": s.text, "source": s.source} for s in STEPS]})
BAD = json.dumps(
    {
        "what": WHAT + " 99 people are in danger.",
        "steps": [{"text": s.text, "source": s.source} for s in STEPS],
    }
)


def test_a_good_answer_of_the_model_is_used() -> None:
    assert _write(_Writer(GOOD)).written_by == "a model"


def test_a_bad_answer_gets_a_second_chance() -> None:
    writer = _Writer(BAD, GOOD)
    report = _write(writer)
    assert (report.written_by, writer.asked) == ("a model", 2)
    assert "99 was not measured" in report.refused[0]


@pytest.mark.parametrize("answer", [BAD, "I cannot help with that.", "{}", '{"what": "x", "steps": [{"text": "a"}]}'])
def test_two_bad_answers_give_the_plain_report(answer: str) -> None:
    report = _write(_Writer(answer, answer))
    assert report.written_by == "rules"
    assert report.refused
    assert "1.14 bar" in report.what


def test_without_a_model_the_plain_report_comes_at_once() -> None:
    assert _write(None).written_by == "rules"
