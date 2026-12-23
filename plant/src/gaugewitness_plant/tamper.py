"""The attacks. The experiment, the simulated plant and (in TypeScript) the website all use these rules.

On the screen: what an intruder in the control system can do to one number.
At the camera: what somebody in the hall, or bad luck, can do to the picture.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

CALM = 170  # seconds of the past that an attacker needs to have recorded


class Lie(StrEnum):
    FREEZE = "freeze"  # keep the last value, with its usual small noise. The HAI team hid attacks like this
    REPLAY = "replay"  # show the last calm minutes again
    SHIFT = "shift"  # always a little too high or too low
    DRIFT = "drift"  # slowly away from the truth, `amount` per minute
    SCALE = "scale"  # multiply by `amount`


class Fault(StrEnum):
    OLD_FILM = "old_film"  # an earlier recording of the gauge is played to the camera
    STILL = "still"  # one single picture, again and again
    COVERED = "covered"  # something hangs in front of the lens


@dataclass(frozen=True, slots=True)
class ScreenAttack:
    kind: Lie
    amount: float
    before: tuple[float, ...]  # the true values of the last seconds before the attack, oldest first

    @classmethod
    def begin(cls, kind: Lie, past: Sequence[float], amount: float = 0.0) -> "ScreenAttack":
        if len(past) < 2:
            raise ValueError("an attacker needs to see some values first")
        return cls(kind, amount, tuple(past[-CALM:]))

    def show(self, true: float, since: int) -> float:
        """What the screen shows `since` seconds after the attack began, while the real value is `true`."""
        if self.kind is Lie.FREEZE:
            noise = self.before[-60:]
            return self.before[-1] + noise[since % len(noise)] - sum(noise) / len(noise)
        if self.kind is Lie.REPLAY:
            return self.before[since % len(self.before)]
        if self.kind is Lie.SHIFT:
            return true + self.amount
        if self.kind is Lie.DRIFT:
            return true + self.amount * since / 60
        return true * self.amount
