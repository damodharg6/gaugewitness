"""What the services tell each other. Every message carries the second it belongs to, on the witness's clock.

The plant's own time stamps are not used: whoever controls the plant controls its clock as well.
"""

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Self

VERSION = 1


class BadMessageError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Message:
    second: int

    def pack(self) -> bytes:
        return json.dumps({"v": VERSION, **asdict(self)}, separators=(",", ":"), allow_nan=False).encode()

    @classmethod
    def unpack(cls, data: bytes) -> Self:
        try:
            fields: dict[str, Any] = json.loads(data)
            if fields.pop("v") != VERSION:
                raise BadMessageError("another message version")
            return cls(**fields)
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            raise BadMessageError(str(error)) from error


@dataclass(frozen=True, slots=True)
class Tags(Message):
    """All sensor values of one second, as the control system reports them."""

    values: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Gauge(Message):
    """What the camera saw. `value` is None if the reader does not trust the picture."""

    value: float | None = None
    sigma: float = 0.0
    picture: str = ""  # fingerprint of the picture
    points: list[list[float]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Finding(Message):
    """The judge's opinion about one second."""

    verdict: str = "agree"
    changed: bool = False
    screen: float = 0.0
    camera: float | None = None
    plant: float | None = None
    plant_sigma: float | None = None
    difference: float = 0.0
    level: float = 0.0  # 0 calm, 1 alarm
    belief: float = 0.0
