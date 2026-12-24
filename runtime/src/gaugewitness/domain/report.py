"""The report an operator reads after an alarm: what was seen, what it may mean, what to do and who says so.

Numbers come from the measurements and never from a language model. A model may only put the facts and the
official advice into words, and `problems` checks its text. A text with one problem is thrown away, and the
plain version built by `plain_report` is used.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from gaugewitness.domain.judge import Verdict
from gaugewitness.domain.words import words


@dataclass(frozen=True, slots=True)
class Facts:
    """What was measured when the alarm began."""

    place: str
    tag: str
    unit: str
    verdict: Verdict
    screen: float
    gauge: float
    plant: float | None
    plant_sigma: float | None
    started: str  # time of the alarm, as text

    def lines(self) -> list[str]:
        out = [
            f"Place: {self.place}, value {self.tag}",
            f"The control screen showed {self.screen:.2f} {self.unit}.",
            f"The needle of the gauge showed {self.gauge:.2f} {self.unit}.",
            # From the rounded values, so that everybody who checks the subtraction gets the same
            f"Screen and gauge were {abs(round(self.gauge, 2) - round(self.screen, 2)):.2f} {self.unit} apart.",
        ]
        if self.plant is not None and self.plant_sigma is not None:
            out.append(
                f"From all other sensors, about {self.plant:.2f} {self.unit} was expected "
                f"(usual error {self.plant_sigma:.2f} {self.unit})."
            )
        return [*out, f"The alarm began at {self.started}."]


@dataclass(frozen=True, slots=True)
class Advice:
    source: str
    title: str
    url: str
    text: str


@dataclass(frozen=True, slots=True)
class Step:
    text: str
    source: int  # number in the list of sources, from 1


@dataclass(frozen=True, slots=True)
class Report:
    headline: str
    what: str
    steps: list[Step]
    sources: list[Advice]
    written_by: str  # "rules", or the name of the language model
    refused: list[str] = field(default_factory=list)  # why the model's text was not used


HEADLINES = {
    Verdict.SCREEN_FALSE: "The control screen is probably wrong. Trust the gauge.",
    Verdict.CAMERA_WRONG: "The camera is probably wrong. Go and look at the gauge.",
    Verdict.UNCLEAR: "The screen and the gauge disagree. Nobody can say yet which one is right.",
    Verdict.BLIND: "The camera cannot read the gauge. This value has no witness now.",
}

# What to look up for each kind of alarm. The order is the order of the steps in the report
QUESTIONS: dict[Verdict, tuple[str, ...]] = {
    Verdict.SCREEN_FALSE: (
        "Get the true value from a field technician who reads it locally, using radio or another channel",
        "Response actions: transition to manual operations, disconnect infected systems from the network",
        "Review project files running on PLCs for unauthorized changes and compare with known good logic",
        "Report the incident: contact CISA or the FBI, date, time and location, type of equipment",
    ),
    Verdict.CAMERA_WRONG: (
        "Physical access control and monitoring with cameras, unauthorized people near equipment",
        "Validate the integrity of data from the primary channel with out-of-band communication",
        "Not all events and anomalies are malicious or require investigation",
    ),
    Verdict.UNCLEAR: (
        "Get the true value from a field technician who reads it locally, using radio or another channel",
        "Not all events and anomalies are malicious or require investigation",
        "Response actions: transition to manual operations, disconnect infected systems from the network",
    ),
    Verdict.BLIND: (
        "Get the true value from a field technician who reads it locally, using radio or another channel",
        "Physical access control and monitoring with cameras, unauthorized people near equipment",
    ),
}

# The step that goes with each question, in the words of this project. The source stands beside it
PLAIN: dict[Verdict, tuple[str, ...]] = {
    Verdict.SCREEN_FALSE: (
        "Send somebody to read the gauge and report the value by radio, not over the control network.",
        "Decide with the shift leader whether to run the plant by hand and to separate the affected controller.",
        "Compare the program in the controller with the last version you know to be good.",
        "Report the incident with time, place and type of equipment.",
    ),
    Verdict.CAMERA_WRONG: (
        "Check who was near the camera and whether it was moved, covered or replaced.",
        "Read the gauge on site and compare it with the screen over a second channel.",
        "Write down the cause. A fault is as likely as an attack.",
    ),
    Verdict.UNCLEAR: (
        "Send somebody to read the gauge and report the value by radio, not over the control network.",
        "Check for a simple cause first: a blocked pipe to the gauge, a loose cable, dirt on the glass.",
        "Until it is clear, be ready to run the plant by hand.",
    ),
    Verdict.BLIND: (
        "Send somebody to read the gauge until the camera works again.",
        "Check whether something hangs in front of the camera or somebody touched it.",
    ),
}


def what_happened(facts: Facts) -> str:
    a, b = f"{facts.screen:.2f} {facts.unit}", f"{facts.gauge:.2f} {facts.unit}"
    if facts.verdict is Verdict.BLIND:
        return (
            f"At {facts.started} the camera had delivered no readable picture for half a minute. "
            f"The control screen showed {a} for {facts.tag}, and nothing checks this value now."
        )
    text = f"At {facts.started} the control screen showed {a} for {facts.tag}, but the needle stood at {b}."
    if facts.plant is None:
        return text
    side = {
        Verdict.SCREEN_FALSE: "This fits the gauge better than the screen.",
        Verdict.CAMERA_WRONG: "This fits the screen better than the gauge.",
    }.get(facts.verdict, "This does not clearly fit either of them.")
    return f"{text} The other sensors suggest about {facts.plant:.2f} {facts.unit}. {side}"


def plain_report(facts: Facts, sources: Sequence[Advice], refused: Sequence[str] = ()) -> Report:
    steps = [Step(text, i + 1) for i, text in enumerate(PLAIN[facts.verdict][: len(sources)])]
    return Report(HEADLINES[facts.verdict], what_happened(facts), steps, list(sources), "rules", list(refused))


# A phone number is one number: with a digit missing, its parts alone would still look right. A minus sign counts too
NUMBER = re.compile(r"(?<![A-Za-z\d.])(?:(?<![\w)])-)?\d+(?:[.,:-]\d+)*(?![A-Za-z\d])")
# The advice names groups and countries. A measurement of one gauge can never tell who was behind it
BLAME = re.compile(r"\b(iran\w*|irgc|cyberav3ngers|russia\w*|chin(?:a|ese)|north korea\w*|israel\w*)\b", re.I)
SURE = re.compile(r"\b(certainly|definitely|without (?:any )?doubt|proves?|proven|guaranteed)\b", re.I)


def problems(facts: Facts, what: str, steps: Sequence[Step], sources: Sequence[Advice]) -> list[str]:
    """Everything that is wrong with a model's text. An empty list means that it may be shown."""
    found = []
    known = set(NUMBER.findall(" ".join(facts.lines())))
    for number in NUMBER.findall(what):
        if number not in known:
            found.append(f"the number {number} was not measured")
    for needed in (f"{facts.screen:.2f}", f"{facts.gauge:.2f}"):
        if needed not in what:
            found.append(f"the measured value {needed} is missing")
    if not 2 <= len(steps) <= 6:
        found.append(f"{len(steps)} steps instead of 2 to 6")
    for step in steps:
        if not 1 <= step.source <= len(sources):
            found.append(f"source {step.source} does not exist")
            continue
        text = f"{sources[step.source - 1].title} {sources[step.source - 1].text}"
        allowed = known | set(NUMBER.findall(text))
        found += [
            f"the number {n} is not in source {step.source}" for n in NUMBER.findall(step.text) if n not in allowed
        ]
        mine = set(words(step.text))
        if len(mine & set(words(text))) < max(2, len(mine) // 5):
            found.append(f"source {step.source} does not say this: {step.text[:60]}")
    whole = " ".join([what, *(s.text for s in steps)])
    if BLAME.search(whole):
        found.append("the text blames somebody")
    if SURE.search(whole):
        found.append("the text is more certain than the measurement")
    return found
