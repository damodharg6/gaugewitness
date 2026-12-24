"""What the core needs from the outside world. Tests use simple stand-ins, the services use real adapters."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

from gaugewitness.domain.ledger import Entry

Picture = NDArray[np.uint8]  # height x width x 3, RGB


@dataclass(frozen=True, slots=True)
class Seen:
    points: list[list[float]]  # pivot, tip and five scale points, 0..1 of the picture
    spread: list[float]
    guess: float
    clear: bool = True  # False when the picture shows almost no contrast, as with a covered lens


@dataclass(frozen=True, slots=True)
class Expected:
    value: float
    sigma: float


class Camera(Protocol):
    async def picture(self) -> bytes: ...


class TagSource(Protocol):
    """Read only on purpose: there is no method that writes to the plant."""

    async def read(self) -> dict[str, float]: ...


class GaugeReader(Protocol):
    def see(self, picture: Picture) -> Seen: ...


class PlantModel(Protocol):
    @property
    def sensors(self) -> Sequence[str]: ...

    def expect(self, past: NDArray[np.float32]) -> Expected: ...


class Bus(Protocol):
    async def publish(self, subject: str, data: bytes, *, key: str) -> None:
        """Stored, and delivered at least once. The same key is counted only once."""

    async def shout(self, subject: str, data: bytes) -> None:
        """Not stored: whoever is there hears it. For live pictures."""

    def overhear(self, subject: str) -> AsyncIterator[bytes]: ...

    def listen(self, subject: str, reader: str) -> AsyncIterator[bytes]: ...


class Ledger(Protocol):
    async def append(self, body: dict[str, object]) -> Entry: ...

    async def newest(self, count: int) -> list[Entry]: ...

    async def broken_at(self) -> int | None: ...


class Evidence(Protocol):
    """Pictures from the moment of an alarm. The name of a picture is its SHA-256 fingerprint."""

    async def keep(self, picture: bytes) -> str: ...

    async def fetch(self, mark: str) -> bytes | None: ...


class Writer(Protocol):
    """A language model."""

    async def write(self, system: str, text: str) -> str: ...
