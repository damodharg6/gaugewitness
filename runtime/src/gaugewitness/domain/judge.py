"""Decides, second by second, whether the control screen, the camera or nobody is wrong.

Three independent views of one value come in:
    screen   what the control system reports. This is what an attacker changes.
    camera   what the gauge reader sees on the real needle
    plant    what the plant model expects from all the other sensors

The screen and the camera are compared first. Only when they disagree for long enough is the plant model
asked which of the two it believes. It is the least exact of the three, so it never raises an alarm alone.

Pure logic: no clock, no network, no NumPy. The website runs the same rules in TypeScript.
"""

import math
from collections import deque
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum


class Verdict(StrEnum):
    AGREE = "agree"  # the screen and the gauge show the same
    WATCH = "watch"  # they differ, but not for long enough to be sure
    SCREEN_FALSE = "screen_false"  # alarm: the plant model supports the gauge
    CAMERA_WRONG = "camera_wrong"  # alarm: the plant model supports the screen
    UNCLEAR = "unclear"  # alarm: they differ and nobody can say who is right
    BLIND = "blind"  # the camera has shown nothing readable for a while, or the picture stands still


ALARMS = frozenset({Verdict.SCREEN_FALSE, Verdict.CAMERA_WRONG, Verdict.UNCLEAR})


@dataclass(frozen=True, slots=True)
class Settings:
    """All values are in the unit of the gauge, except where a name says otherwise.

    `gauge_error` is how far a healthy gauge and a healthy sensor may differ. It is measured once when the
    camera is installed and then stays fixed: a value that adapts by itself could be led away slowly.
    """

    gauge_error: float
    offset: float = 0.0  # gauge minus sensor, from the installation
    delay_seconds: int = 3  # the camera may be this late
    slack: float = 1.0  # differences below this many sigmas do not count at all
    limit: float = 12.0  # sum of the sigmas above the slack that raises an alarm
    largest_step: float = 4.0  # one single bad picture may not add more than this
    clear_seconds: int = 20  # agreement needed to end an alarm
    blind_seconds: int = 30
    plant_error: float = 0.03  # in a fast change the plant model is this far off, whatever sigma it states
    belief_limit: float = 16.0  # how clearly the plant model must favour one side; chosen by `tune_judge`
    belief_memory: float = 0.95
    fits: float = 1.0  # the plant model votes only while one side is this many doubts from its value, or nearer


@dataclass(frozen=True, slots=True)
class Look:
    """One second. A value is None when it is missing: no picture, not readable, no plant model."""

    screen: float
    camera: float | None = None
    camera_sigma: float = 0.0
    plant: float | None = None
    plant_sigma: float = 1.0
    same_picture: bool = False  # the picture is bit for bit the one before; a live camera never does that


@dataclass(frozen=True, slots=True)
class Opinion:
    verdict: Verdict
    difference: float  # camera minus screen, beyond what the delay explains
    pressure: float  # 0 = calm, 1 = alarm
    belief: float  # above 0: the plant model supports the camera; below 0: the screen
    changed: bool  # the verdict is new in this second


def beyond(value: float, lately: Collection[float]) -> float:
    """How far a value is outside of everything that the other side showed lately."""
    low, high = min(lately), max(lately)
    return value - high if value > high else value - low if value < low else 0.0


class Judge:
    def __init__(self, settings: Settings) -> None:
        if settings.gauge_error <= 0:
            raise ValueError("gauge_error must be above zero")
        self._set = settings
        self._screens: deque[float] = deque(maxlen=settings.delay_seconds + 1)
        self._sum = 0.0
        self._belief = 0.0
        self._calm = 0
        self._unread = 0
        self._verdict = Verdict.AGREE

    @property
    def verdict(self) -> Verdict:
        return self._verdict

    def look(self, now: Look) -> Opinion:
        if not math.isfinite(now.screen):
            raise ValueError("the screen value is not a number")
        self._screens.append(now.screen)
        before = self._verdict
        if now.camera is None or not math.isfinite(now.camera) or now.same_picture:
            self._unread += 1
            if self._unread >= self._set.blind_seconds and self._verdict not in ALARMS:
                self._verdict = Verdict.BLIND
            return self._opinion(0.0, before)
        self._unread = 0
        needle = now.camera - self._set.offset
        difference = beyond(needle, self._screens)  # the camera is a little late
        sigma = math.hypot(now.camera_sigma, self._set.gauge_error)
        self._add(abs(difference) / sigma)
        self._ask_plant(now, needle)
        self._verdict = self._decide(abs(difference) / sigma)
        return self._opinion(difference, before)

    def _add(self, sigmas: float) -> None:
        step = min(sigmas - self._set.slack, self._set.largest_step)
        # Without an upper end, a long alarm would need as long again to go away
        self._sum = min(max(0.0, self._sum + step), 2 * self._set.limit)

    def _ask_plant(self, now: Look, needle: float) -> None:
        if now.plant is None or not math.isfinite(now.plant):
            self._belief *= self._set.belief_memory
            return
        # How much nearer the camera is to the plant model than the screen. One second alone cannot decide.
        to_screen, to_needle = abs(now.plant - now.screen), abs(now.plant - needle)
        doubt = max(now.plant_sigma, self._set.plant_error)
        # A witness who fits neither side supports nobody, even if one side is a little nearer
        favour = (to_screen - to_needle) / doubt if min(to_screen, to_needle) <= self._set.fits * doubt else 0.0
        self._belief = self._belief * self._set.belief_memory + max(-1.5, min(1.5, favour))

    def _decide(self, sigmas: float) -> Verdict:
        if self._verdict in ALARMS:
            self._calm = self._calm + 1 if sigmas <= self._set.slack else 0
            if self._calm >= self._set.clear_seconds:
                self._sum, self._belief, self._calm = 0.0, 0.0, 0
                return Verdict.AGREE
        elif self._sum < self._set.limit:
            return Verdict.WATCH if self._sum > self._set.limit / 3 else Verdict.AGREE
        else:
            self._calm = 0
        if self._belief >= self._set.belief_limit:
            return Verdict.SCREEN_FALSE
        if self._belief <= -self._set.belief_limit:
            return Verdict.CAMERA_WRONG
        # An alarm that already named one side keeps the name; later doubt does not take it back
        return self._verdict if self._verdict in (Verdict.SCREEN_FALSE, Verdict.CAMERA_WRONG) else Verdict.UNCLEAR

    def _opinion(self, difference: float, before: Verdict) -> Opinion:
        return Opinion(
            self._verdict,
            difference,
            min(1.0, self._sum / self._set.limit),
            self._belief,
            self._verdict != before,
        )
