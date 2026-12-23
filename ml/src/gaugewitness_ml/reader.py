"""The gauge reader: a vision transformer that marks seven points and says how sure it is of each.

    picture 224 x 224 -> backbone -> 14 x 14 or 16 x 16 patches -> 56 x 56 cells -> one heat map per point

A point is the centre of mass of its heat map, so it can lie between two cells. The model never outputs the
reading itself: `gaugewitness.domain.geometry` works it out from the points, and a person can check it on the
picture. A second small head guesses the reading directly from the whole picture. If the two disagree, the
picture is not trusted.
"""

from dataclasses import dataclass
from typing import NamedTuple

import timm
import torch
from torch import Tensor, nn

POINTS = 7
MAP = 56
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


class Reading(NamedTuple):
    points: Tensor  # B x 7 x 2 in 0..1
    spread: Tensor  # B x 7, one standard deviation in the same unit
    guess: Tensor  # B, the reading guessed from the whole picture
    maps: Tensor  # B x 7 x 56 x 56 before the softmax, only for training


@dataclass(frozen=True, slots=True)
class Backbone:
    name: str
    transformer: bool


BACKBONES = {
    # All three have an Apache-2.0 licence
    "vit-tiny": Backbone("vit_tiny_patch16_224.augreg_in21k_ft_in1k", True),
    "dinov2-small": Backbone("vit_small_patch14_dinov2.lvd142m", True),
    "resnet18": Backbone("resnet18.a1_in1k", False),
}


class GaugeReader(nn.Module):
    def __init__(self, backbone: str, *, pretrained: bool = True, width: int = 128) -> None:
        super().__init__()
        plan = BACKBONES[backbone]
        self.transformer = plan.transformer
        extra = (
            {"img_size": 224, "num_classes": 0}
            if plan.transformer
            else {"features_only": True, "out_indices": (3,)}
        )
        self.backbone = timm.create_model(plan.name, pretrained=pretrained, **extra)
        channels = (
            self.backbone.num_features if plan.transformer else self.backbone.feature_info.channels()[-1]
        )
        self.first = getattr(self.backbone, "num_prefix_tokens", 0)
        self.enlarge = nn.Sequential(
            nn.Conv2d(channels, width, 1),
            nn.GroupNorm(8, width),
            nn.GELU(),
            nn.ConvTranspose2d(width, width, 4, 2, 1),
            nn.GroupNorm(8, width),
            nn.GELU(),
            nn.ConvTranspose2d(width, width // 2, 4, 2, 1),
            nn.GroupNorm(8, width // 2),
            nn.GELU(),
            nn.Conv2d(width // 2, POINTS, 3, padding=1),
        )
        self.whole = nn.Sequential(
            nn.LayerNorm(channels), nn.Linear(channels, width), nn.GELU(), nn.Linear(width, POINTS + 1)
        )
        self.register_buffer("mean", torch.tensor(MEAN).view(1, 3, 1, 1), persistent=False)
        self.register_buffer("std", torch.tensor(STD).view(1, 3, 1, 1), persistent=False)
        self.register_buffer("cells", (torch.arange(MAP) + 0.5) / MAP, persistent=False)

    def _grid(self, picture: Tensor) -> Tensor:
        if not self.transformer:
            grid: Tensor = self.backbone(picture)[-1]
            return grid
        tokens: Tensor = self.backbone.forward_features(picture)[:, self.first :]
        side = round(tokens.shape[1] ** 0.5)
        return tokens.transpose(1, 2).reshape(tokens.shape[0], -1, side, side)

    def forward(self, picture: Tensor) -> Reading:
        """`picture`: B x 3 x 224 x 224, RGB, 0..1. The scaling happens inside, so nobody can forget it."""
        grid = self._grid((picture - self.mean) / self.std)
        maps = self.enlarge(grid)
        if maps.shape[-1] != MAP:
            maps = nn.functional.interpolate(maps, size=(MAP, MAP), mode="bilinear", align_corners=False)
        share = maps.flatten(2).softmax(-1).view_as(maps)
        x = (share.sum(2) * self.cells).sum(-1)
        y = (share.sum(3) * self.cells).sum(-1)
        whole = self.whole(grid.mean((2, 3)))
        spread = nn.functional.softplus(whole[:, :POINTS] - 4) + 1e-3
        return Reading(torch.stack((x, y), -1), spread, whole[:, POINTS], maps)


def loss(out: Reading, points: Tensor, fraction: Tensor) -> tuple[Tensor, dict[str, float]]:
    """Unknown points and readings are NaN and do not count."""
    known = torch.isfinite(points).all(-1) & (points > 0).all(-1) & (points < 1).all(-1)
    goal = torch.nan_to_num(points, nan=0.5, posinf=0.5, neginf=0.5)
    # 1. The heat map: a small round spot at the right place
    cells = (torch.arange(MAP, device=points.device) + 0.5) / MAP
    far = (cells[None, None, None, :] - goal[..., 0, None, None]) ** 2 + (
        cells[None, None, :, None] - goal[..., 1, None, None]
    ) ** 2
    spot = torch.softmax(-far.flatten(2) / (2 * (1.1 / MAP) ** 2), -1)
    heat = -(spot * out.maps.flatten(2).log_softmax(-1)).sum(-1)
    # 2. The exact place, with the model's own doubt: a wide spread costs, a wrong narrow one costs more
    off = (out.points - goal).abs().sum(-1)
    place = off / out.spread + 2 * out.spread.log()
    # 3. The direct guess of the reading
    read = torch.isfinite(fraction)
    guess = (out.guess - torch.nan_to_num(fraction)).abs()
    weight, many = known.float(), known.sum().clamp(min=1)
    heat_loss, place_loss = (heat * weight).sum() / many, (place * weight).sum() / many
    guess_loss = (guess * read).sum() / read.sum().clamp(min=1)
    total = heat_loss + 0.25 * place_loss + 2 * guess_loss
    parts = {"heat": heat_loss, "pixels": (off * weight).sum() / many * 224 / 2, "guess": guess_loss}
    return total, {k: float(v.detach()) for k, v in parts.items()}
