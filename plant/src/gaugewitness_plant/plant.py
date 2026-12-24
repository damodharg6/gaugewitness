"""The state of the simulated plant: where the story is, what is attacked, what each side shows. No network here."""

from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np
from numpy.typing import NDArray

from gaugewitness_plant.dials import FixedCamera
from gaugewitness_plant.story import Story
from gaugewitness_plant.tamper import CALM, Fault, Lie, ScreenAttack

WATCHED = "P1_PIT01"
# The turbine system gets a copy of the pressure. In the real hidden attacks the copy showed the lie as well
COPY = "P4_ST_PT01"
TOP = 2.5  # bar
QUALITY = 88


@dataclass(frozen=True, slots=True)
class Now:
    second: int
    true: float  # known only to the simulator, never sent to the witness
    screen: dict[str, float]


class Plant:
    def __init__(self, story: Story, camera: FixedCamera) -> None:
        self._story, self._camera = story, camera
        self._watched, self._copy = story.sensors.index(WATCHED), story.sensors.index(COPY)
        self._place = 0
        self._second = 0
        # The calm part runs in a loop, so its end is what happened before the first second
        before = story.values[: story.calm_end]
        self._past: deque[float] = deque(before[:, self._watched].tolist(), maxlen=CALM)
        self._copies: deque[float] = deque(before[:, self._copy].tolist(), maxlen=CALM)
        self._attack: ScreenAttack | None = None
        self._copy_attack: ScreenAttack | None = None
        self._attack_from = 0
        self._fault: Fault | None = None
        self._fault_from = 0
        self._film: tuple[float, ...] = ()
        self._still = b""
        self._picture = b""
        self.now = self._step()

    def tick(self) -> Now:
        self._second += 1
        self._place += 1
        # An old film hides the real attack from the camera, so the story has to go on
        if self._place == self._story.calm_end and not self._attack and self._fault is not Fault.OLD_FILM:
            self._place = 0
        if self._place >= len(self._story.values):
            self.heal()
            self._place = 0
        self.now = self._step()
        return self.now

    def _step(self) -> Now:
        row = self._story.values[self._place]
        true = float(row[self._watched])
        screen = {name: float(v) for name, v in zip(self._story.sensors, row, strict=True)}
        since = self._second - self._attack_from
        if self._attack and self._copy_attack:
            screen[WATCHED] = self._attack.show(true, since)
            screen[COPY] = self._copy_attack.show(screen[COPY], since)
        else:
            self._past.append(true)
            self._copies.append(screen[COPY])
        return Now(self._second, true, screen)

    def attack(self, kind: Lie, amount: float) -> None:
        """Freeze and replay hide the real attack of the story. The other lies are told while all is calm."""
        self._attack = ScreenAttack.begin(kind, tuple(self._past), amount)
        self._copy_attack = ScreenAttack.begin(Lie.FREEZE, tuple(self._copies))
        self._attack_from = self._second + 1
        if kind in (Lie.FREEZE, Lie.REPLAY):
            self._place = self._story.push_start - 1

    def fault(self, kind: Fault) -> None:
        self._film, self._still = tuple(self._past), self._picture
        self._fault, self._fault_from = kind, self._second
        if kind is Fault.OLD_FILM:
            self._place = self._story.push_start - 1

    def heal(self) -> None:
        """Ends every trick. A real attack that it was hiding ends too, so the next trick starts from calm minutes."""
        self._attack = self._copy_attack = self._fault = None
        if self._place >= self._story.calm_end:
            self._place = 0

    @property
    def state(self) -> dict[str, str | None]:
        return {"screen": self._attack.kind if self._attack else None, "camera": self._fault}

    def picture(self) -> bytes:
        """What the camera sends: a JPEG. A real camera has new noise in every picture, so this one has too."""
        if self._fault is Fault.STILL and self._still:
            return self._still
        value = self.now.true
        if self._fault is Fault.OLD_FILM and self._film:
            value = self._film[(self._second - self._fault_from) % len(self._film)]
        frame: NDArray[np.uint8] = self._camera.frame(value / TOP, self._second)
        if self._fault is Fault.COVERED:
            noise = np.random.default_rng(self._second).normal(28, 3, frame.shape)
            frame = np.clip(cv2.GaussianBlur(frame, (0, 0), 24) * 0.12 + noise, 0, 255).astype(np.uint8)
        done, data = cv2.imencode(".jpg", frame[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, QUALITY])
        if not done:
            raise RuntimeError("the picture could not be written")
        self._picture = data.tobytes()
        return self._picture
