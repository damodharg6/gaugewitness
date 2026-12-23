"""The plant transformer: guesses what a sensor should show from all the other sensors.

Each sensor is one token that holds its last minute. Some sensors are hidden, and the model has to work out
their value from the rest. Afterwards it can say for any sensor "the others think this should be 1.4 bar".

Sensors that carry the same measurement are always hidden together. In the hidden attacks of the HAI data the
false pressure also reached the controller and the turbine system: a copy of a lie is not a second witness.
"""

import torch
from torch import Tensor, nn

WINDOW = 60  # seconds
STEP = 2  # every second value is enough and halves the work

# Same measurement, or the command and the position of the same valve
FAMILIES: tuple[tuple[str, ...], ...] = (
    ("P1_PIT01", "P4_ST_PT01"),
    ("P1_TIT01", "P4_ST_TT01"),
    ("P1_FCV01D", "P1_FCV01Z"),
    ("P1_FCV02D", "P1_FCV02Z"),
    ("P1_FCV03D", "P1_FCV03Z"),
    ("P1_LCV01D", "P1_LCV01Z"),
    ("P1_PCV01D", "P1_PCV01Z"),
    ("P1_PCV02D", "P1_PCV02Z"),
    ("P1_FT01", "P1_FT01Z"),
    ("P1_FT02", "P1_FT02Z"),
    ("P1_FT03", "P1_FT03Z"),
    ("P1_PP04", "P1_PP04D"),
    ("P2_SIT01", "P2_VT01"),
    ("P4_ST_PO", "P4_ST_GOV", "P4_ST_LD"),
    ("P4_HT_PO", "P4_HT_FD"),
)


def families(sensors: tuple[str, ...]) -> list[list[int]]:
    """Every sensor belongs to exactly one family; most are alone."""
    known = {name: i for i, family in enumerate(FAMILIES) for name in family}
    groups: dict[int | str, list[int]] = {}
    for i, name in enumerate(sensors):
        groups.setdefault(known.get(name, name), []).append(i)
    return list(groups.values())


class PlantModel(nn.Module):
    def __init__(self, sensors: int, *, width: int = 96, layers: int = 4, heads: int = 6) -> None:
        super().__init__()
        self.past = nn.Linear(WINDOW // STEP, width)
        self.who = nn.Parameter(torch.randn(sensors, width) * 0.02)
        self.unknown = nn.Parameter(torch.randn(width) * 0.02)
        layer = nn.TransformerEncoderLayer(
            width, heads, width * 3, dropout=0.05, activation="gelu", batch_first=True, norm_first=True
        )
        self.layers = nn.TransformerEncoder(
            layer, layers, norm=nn.LayerNorm(width), enable_nested_tensor=False
        )
        self.answer = nn.Linear(width, 2)

    def forward(self, past: Tensor, hidden: Tensor) -> tuple[Tensor, Tensor]:
        """`past`: B x sensors x 30, in standard units. `hidden`: B x sensors, true where it may not look.

        Returns the expected present value of every sensor and the logarithm of its spread.
        """
        seen = self.past(past)
        mask = hidden.unsqueeze(-1).to(seen.dtype)
        tokens = seen * (1 - mask) + self.unknown * mask + self.who
        out = self.answer(self.layers(tokens))
        return out[..., 0], out[..., 1].clamp(-5, 3)


def loss(expected: Tensor, spread: Tensor, now: Tensor, hidden: Tensor) -> Tensor:
    """Laplace likelihood of the hidden sensors: doubt costs a little, being sure and wrong costs a lot."""
    each = (expected - now).abs() * torch.exp(-spread) + spread
    weight = hidden.to(each.dtype)
    return (each * weight).sum() / weight.sum().clamp(min=1)
