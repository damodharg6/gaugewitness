"""Draws gauges that look like photos and knows the exact place of the seven points on each.

A real photo tells nobody the true position of the needle to a tenth of a degree. A drawing does. So the
reader learns the geometry here, and learns the look of the real world from labelled photos (`photos.py`).
"""

import functools
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).parent / "fonts"  # all under the SIL Open Font License
CANVAS = 448  # twice the size of the final picture, so that thin lines stay smooth
OUT = 224
SOFT = 112  # stains, glare and walls have no fine detail, so they are made small and enlarged

Image8 = NDArray[np.uint8]
Colour = tuple[int, int, int]

# Highest number on the scale. The first row is the list of ranges in EN 837-1, the standard for gauges.
TOPS = (1, 1.6, 2.5, 4, 6, 10, 16, 25, 40, 60, 100, 160, 250, 400, 600, 15, 30, 50, 120, 200, 300, 500, 1000)
UNITS = (
    "bar",
    "psi",
    "kPa",
    "MPa",
    "kg/cm²",
    "°C",
    "°F",
    "V",
    "A",
    "mA",
    "kV",
    "rpm",
    "km/h",
    "%",
    "l/min",
    "mbar",
)
MAKERS = ("WIKO", "Sensora", "Bourdex", "HAENI", "Nuova", "ASHTON", "TEKNO", "Baumex", "IMPA", "GENERAL", "")


@dataclass(frozen=True, slots=True)
class Sample:
    picture: Image8  # OUT x OUT x 3, RGB
    points: NDArray[np.float32]  # 7 x 2 in 0..1: pivot, tip, then 0, 1/4, 1/2, 3/4 and the end of the scale
    fraction: float
    hidden: NDArray[np.bool_]  # which of the seven points something covers


@functools.lru_cache(maxsize=256)
def _font(index: int, size: int) -> ImageFont.FreeTypeFont:
    files = sorted(FONTS.glob("*.ttf"))
    return ImageFont.truetype(str(files[index % len(files)]), size)


def _near(rng: np.random.Generator, colour: Colour, by: int) -> Colour:
    r, g, b = (int(np.clip(c + rng.integers(-by, by + 1), 0, 255)) for c in colour)
    return r, g, b


def _pick(rng: np.random.Generator, items: tuple[Colour, ...], by: int = 14) -> Colour:
    return _near(rng, items[int(rng.integers(len(items)))], by)


def _noise(rng: np.random.Generator, size: int, cells: int) -> NDArray[np.float32]:
    """Smooth random field in 0..1."""
    small = rng.random((cells, cells), dtype=np.float32)
    return np.asarray(cv2.resize(small, (size, size), interpolation=cv2.INTER_CUBIC), dtype=np.float32)


def _background(rng: np.random.Generator) -> Image8:
    base = np.array(rng.integers(20, 225, 3), dtype=np.float32)
    if rng.random() < 0.6:  # most walls and pipes are nearly grey
        base = base.mean() + (base - base.mean()) * 0.25
    wall = np.zeros((SOFT, SOFT), np.float32)
    for cells, strength in ((3, 70), (9, 40), (40, 30)):
        wall += (_noise(rng, SOFT, cells) - 0.5) * strength * rng.random()
    field = np.clip(wall[..., None] + base, 0, 255).astype(np.uint8)
    field = np.asarray(cv2.resize(field, (CANVAS, CANVAS), interpolation=cv2.INTER_LINEAR), np.uint8).copy()
    for _ in range(int(rng.integers(0, 5))):  # pipes, edges, other things in view
        start, end = rng.integers(-60, CANVAS + 60, (2, 2))
        shade = [float(c) for c in rng.integers(15, 235, 3)]
        cv2.line(field, start.tolist(), end.tolist(), shade, int(rng.integers(5, 80)), cv2.LINE_AA)
    return field


def _at(centre: tuple[float, float], radius: float, angle: float) -> tuple[float, float]:
    return centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle)


def _label(value: float) -> str:
    return f"{value:.0f}" if abs(value - round(value)) < 1e-6 else f"{value:.2f}".rstrip("0")


@dataclass(frozen=True, slots=True)
class _Style:
    centre: tuple[float, float]
    radius: float
    middle: float  # angle of the middle of the scale; -pi/2 is straight up
    length: float
    face: Colour
    ink: Colour
    needle: Colour
    panel: bool


def _style(rng: np.random.Generator) -> _Style:
    panel = bool(rng.random() < 0.16)
    if panel:  # a meter in a rectangular frame, with the pivot at the bottom
        length = math.radians(rng.uniform(65, 125))
        centre = (CANVAS / 2 + rng.uniform(-8, 8), CANVAS * rng.uniform(0.64, 0.76))
        radius = CANVAS * rng.uniform(0.34, 0.44)
        middle = -math.pi / 2
    else:
        lengths, weights = (270, 300, 240, 180, 330, 90, 210), (0.6, 0.1, 0.09, 0.08, 0.04, 0.04, 0.05)
        length = math.radians(float(rng.choice(lengths, p=weights)) + rng.normal(0, 6))
        length = min(length, math.radians(342))
        centre = (CANVAS / 2, CANVAS / 2)
        radius = CANVAS * rng.uniform(0.27, 0.36)
        middle = -math.pi / 2 + (rng.normal(0, 0.05) if rng.random() < 0.85 else rng.uniform(-1.6, 1.6))
    dark = rng.random() < 0.16
    face = _pick(
        rng,
        ((22, 22, 24), (12, 12, 12), (30, 34, 44))
        if dark
        else ((248, 248, 246), (238, 236, 226), (225, 218, 190), (214, 222, 226), (205, 198, 176)),
    )
    ink = _pick(rng, ((240, 240, 236), (235, 225, 180)) if dark else ((18, 18, 20), (30, 30, 60), (45, 40, 36)))
    needle = _pick(
        rng,
        ((240, 240, 238), (235, 90, 40), (230, 200, 60))
        if dark
        else ((14, 14, 16), (14, 14, 16), (14, 14, 16), (180, 26, 28), (30, 50, 120), (120, 90, 40)),
    )
    return _Style(centre, radius, middle, length, face, ink, needle, panel)


def _face(rng: np.random.Generator, picture: Image.Image, s: _Style) -> None:
    draw = ImageDraw.Draw(picture)
    metals = ((150, 152, 155), (105, 106, 110), (190, 192, 194), (28, 28, 30), (150, 116, 60), (120, 30, 30))
    bezel = _pick(rng, metals, 24)
    (x, y), r = s.centre, s.radius
    if s.panel:
        side, top = CANVAS * rng.uniform(0.42, 0.48), CANVAS * rng.uniform(0.1, 0.22)
        box = (
            CANVAS / 2 - side,
            top,
            CANVAS / 2 + side,
            min(CANVAS - 10, y + CANVAS * rng.uniform(0.06, 0.18)),
        )
        edge = CANVAS * rng.uniform(0.006, 0.04)
        draw.rounded_rectangle((box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge), 18, fill=bezel)
        draw.rounded_rectangle(box, int(rng.integers(2, 20)), fill=s.face)
        return
    outer = r * rng.uniform(1.08, 1.34)
    draw.ellipse((x - outer, y - outer, x + outer, y + outer), fill=bezel)
    inner = outer - r * rng.uniform(0.03, 0.12)
    draw.ellipse((x - inner, y - inner, x + inner, y + inner), fill=_near(rng, bezel, 40))
    inner = max(r * 1.03, inner - r * rng.uniform(0.0, 0.05))
    draw.ellipse((x - inner, y - inner, x + inner, y + inner), fill=s.face)


def _scale(rng: np.random.Generator, picture: Image.Image, s: _Style, fixed: tuple[float, str] | None = None) -> None:
    draw = ImageDraw.Draw(picture)
    (x, y), r = s.centre, s.radius
    first = s.middle - s.length / 2
    if rng.random() < 0.28:  # coloured zones
        greens = ((40, 150, 70), (210, 40, 40), (235, 190, 40))
        edges = np.sort(rng.random(int(rng.integers(1, 4)) * 2))
        width, at = int(r * rng.uniform(0.03, 0.09)), r * rng.uniform(0.86, 1.0)
        for i, (low, high) in enumerate(zip(edges[::2], edges[1::2], strict=True)):
            angles = [math.degrees(first + s.length * float(v)) for v in (low, high)]
            box = (x - at, y - at, x + at, y + at)
            draw.arc(box, angles[0], angles[1], fill=_near(rng, greens[i % 3], 20), width=width)
    majors = int(rng.choice((4, 5, 6, 8, 10, 12)))
    minors = int(rng.choice((2, 4, 5, 10)))
    long, short = r * rng.uniform(0.09, 0.17), r * rng.uniform(0.035, 0.08)
    thick, thin = max(2, int(r * rng.uniform(0.015, 0.04))), max(1, int(r * rng.uniform(0.005, 0.017)))
    for i in range(majors * minors + 1):
        big = i % minors == 0
        angle = first + s.length * i / (majors * minors)
        draw.line(
            (*_at(s.centre, r, angle), *_at(s.centre, r - (long if big else short), angle)),
            fill=s.ink,
            width=thick if big else thin,
        )
    if rng.random() < 0.4:
        draw.arc(
            (x - r, y - r, x + r, y + r),
            math.degrees(first),
            math.degrees(first + s.length),
            fill=s.ink,
            width=max(1, int(r * rng.uniform(0.005, 0.022))),
        )
    top = fixed[0] if fixed else float(rng.choice(TOPS))
    low = 0.0 if fixed or rng.random() < 0.86 else -top * float(rng.choice((0.25, 0.5, 1)))
    font_index, size = int(rng.integers(64)), int(r * rng.uniform(0.13, 0.21))
    font, every = _font(font_index, size), 1 if majors <= 6 or rng.random() < 0.7 else 2
    at = r - long - size * rng.uniform(0.75, 1.05)
    for i in range(0, majors + 1, every):
        where = _at(s.centre, at, first + s.length * i / majors)
        draw.text(where, _label(low + (top - low) * i / majors), font=font, fill=s.ink, anchor="mm")
    if rng.random() < 0.3 and not s.panel:  # a second scale inside, as on bar/psi gauges
        inner, other = r * rng.uniform(0.5, 0.6), _pick(rng, ((170, 30, 30), (30, 60, 150), (60, 60, 60)))
        for i in range(31):
            angle = first + s.length * i / 30
            tick = r * (0.05 if i % 5 == 0 else 0.025)
            draw.line((*_at(s.centre, inner, angle), *_at(s.centre, inner + tick, angle)), fill=other, width=1)
        for i in range(0, 7, 2):
            where = _at(s.centre, inner - r * 0.07, first + s.length * i / 6)
            draw.text(
                where,
                _label(round(14.5 * top * i / 6)),
                font=_font(font_index, max(7, int(r * 0.09))),
                fill=other,
                anchor="mm",
            )
    side = -1 if s.panel else 1
    unit = fixed[1] if fixed else UNITS[int(rng.integers(len(UNITS)))]
    draw.text(
        (x, y + side * r * rng.uniform(0.3, 0.5)),
        unit,
        font=_font(font_index, int(size * 1.1)),
        fill=s.ink,
        anchor="mm",
    )
    draw.text(
        (x, y - r * rng.uniform(0.22, 0.4)),
        MAKERS[int(rng.integers(len(MAKERS)))],
        font=_font(int(rng.integers(64)), int(size * 0.7)),
        fill=_near(rng, s.ink, 50),
        anchor="mm",
    )
    if rng.random() < 0.35:
        draw.text(
            (x, y + r * rng.uniform(0.55, 0.75)),
            rng.choice(("CL 1.0", "EN 837-1", "KL 2.5", "316L", "Made in India")),
            font=_font(font_index, max(7, int(size * 0.5))),
            fill=s.ink,
            anchor="mm",
        )


Outline = list[tuple[float, float]]  # along the needle and across it, seen from the pivot


@dataclass(frozen=True, slots=True)
class _Needle:
    """Everything about a needle except where it points."""

    outline: Outline
    reach: float
    limit: tuple[Outline, float, Colour] | None  # a second pointer for a limit or a maximum, not the value
    shadow: tuple[float, float, int, float] | None  # shift in x and y, darkness, blur
    cap: tuple[float, Colour]
    dot: tuple[float, Colour] | None


def _outline(rng: np.random.Generator, s: _Style, reach: float) -> Outline:
    """The corner at (reach, 0) is the tip."""
    r = s.radius
    wide, tail = r * rng.uniform(0.018, 0.06), r * rng.choice((0.0, rng.uniform(0.1, 0.35)))
    kind = int(rng.integers(4))
    end = wide * (1.0 if kind == 1 else 0.18)  # 1: a straight bar, the others get thinner
    shape = [(-tail, -wide * 1.2), (0.0, -wide), (reach * 0.97, -end), (reach, 0.0), (reach * 0.97, end)]
    if kind == 2:  # an arrow head
        shape = [
            (-tail, -wide),
            (0.0, -wide * 0.6),
            (reach * 0.8, -wide * 0.5),
            (reach * 0.8, -wide * 1.6),
            (reach, 0.0),
            (reach * 0.8, wide * 1.6),
            (reach * 0.8, wide * 0.5),
            (0.0, wide * 0.6),
        ]
    return [*shape, (0.0, wide if kind != 2 else wide * 0.6), (-tail, wide * 1.2)]


def _turned(outline: Outline, s: _Style, angle: float) -> Outline:
    side = angle + math.pi / 2
    out = []
    for along, across in outline:
        px, py = _at(s.centre, along, angle)
        out.append((px + across * math.cos(side), py + across * math.sin(side)))
    return out


def _plan_needle(rng: np.random.Generator, s: _Style) -> _Needle:
    r, limit = s.radius, None
    if rng.random() < 0.12:
        at = s.middle - s.length / 2 + s.length * rng.random()
        outline = _outline(rng, s, r * rng.uniform(0.5, 0.95))
        limit = outline, at, _pick(rng, ((205, 30, 30), (40, 140, 60), (230, 170, 30)))
    reach = r * rng.uniform(0.72, 1.0)
    outline = _outline(rng, s, reach)
    shadow = None
    if rng.random() < 0.75:
        dx, dy = rng.normal(0, r * 0.03, 2)
        shadow = float(dx), float(dy), int(rng.integers(40, 140)), float(CANVAS // 2 * rng.uniform(0.003, 0.01))
    cap = r * rng.uniform(0.04, 0.13), _pick(rng, (s.needle, (150, 150, 150), (180, 150, 80)), 10)
    dot = None
    if rng.random() < 0.5:
        dot = cap[0] * rng.uniform(0.2, 0.6), _pick(rng, ((90, 90, 90), (210, 210, 205)))
    return _Needle(outline, reach, limit, shadow, cap, dot)


def _needles(plan: _Needle, picture: Image.Image, s: _Style, fraction: float) -> tuple[float, float]:
    """Paints the needle and returns the place of its tip."""
    x, y = s.centre
    draw = ImageDraw.Draw(picture)
    if plan.limit:
        outline, at, colour = plan.limit
        draw.polygon([((px - x) * 0.96 + x, (py - y) * 0.96 + y) for px, py in _turned(outline, s, at)], fill=colour)
    angle = s.middle - s.length / 2 + s.length * fraction
    shape = _turned(plan.outline, s, angle)
    if plan.shadow:
        dx, dy, dark, blur = plan.shadow
        shadow = Image.new("L", (CANVAS // 2, CANVAS // 2), 0)
        ImageDraw.Draw(shadow).polygon([((px + dx) / 2, (py + dy) / 2) for px, py in shape], fill=dark)
        soft = cv2.GaussianBlur(np.asarray(shadow), (0, 0), blur)
        soft = cv2.resize(soft, picture.size, interpolation=cv2.INTER_LINEAR)
        picture.paste((0, 0, 0), mask=Image.fromarray(soft))
    draw = ImageDraw.Draw(picture)
    draw.polygon(shape, fill=s.needle)
    for part in (plan.cap, plan.dot):
        if part:
            size, colour = part
            draw.ellipse((x - size, y - size, x + size, y + size), fill=colour)
    return _at(s.centre, plan.reach, angle)


Mask = NDArray[np.float32]


def _wear(rng: np.random.Generator, field: Image8, s: _Style, hard: float) -> tuple[Mask, Mask, Mask]:
    """Dirt, scratches and glare on the glass, and light from one side, all in the small size.

    Returns the share of the dial that stays visible, the paint on top of it, and how much is covered. The
    scratches go straight into `field`.
    """
    keep = np.ones((SOFT, SOFT), np.float32)  # the share of the dial that is still visible
    paint = np.zeros((SOFT, SOFT, 3), np.float32)
    k = SOFT / CANVAS

    def lay(mask: NDArray[np.float32], colour: Colour) -> None:
        nonlocal keep, paint
        paint = paint * (1 - mask[..., None]) + np.array(colour, np.float32) * mask[..., None]
        keep = keep * (1 - mask)

    if rng.random() < 0.18:
        for _ in range(int(rng.integers(1, 9))):
            a, b = rng.integers(CANVAS // 10, CANVAS * 9 // 10, (2, 2))
            cv2.line(field, a.tolist(), b.tolist(), [float(rng.integers(120, 255))] * 3, 1, cv2.LINE_AA)
    if rng.random() < 0.25 + 0.35 * hard:  # stains
        spots = np.clip((_noise(rng, SOFT, int(rng.integers(5, 24))) - rng.uniform(0.6, 0.85)) * 4, 0, 1)
        browns = ((110, 80, 50), (70, 62, 50), (130, 70, 30), (90, 90, 88))
        lay(spots * float(rng.uniform(0.2, 0.6 + 0.35 * hard)), _pick(rng, browns))
    if rng.random() < 0.35 + 0.35 * hard:  # a lamp or a window in the glass
        mask = np.zeros((SOFT, SOFT), np.float32)
        r = s.radius * k
        for _ in range(int(rng.integers(1, 3))):
            cx, cy = _at((s.centre[0] * k, s.centre[1] * k), r * rng.uniform(0, 1), rng.uniform(0, 2 * math.pi))
            wide, high = r * rng.uniform(0.04, 0.2 + 0.3 * hard), r * rng.uniform(0.04, 0.2 + 0.35 * hard)
            turn = float(rng.uniform(0, 180))
            if rng.random() < 0.6:
                cv2.ellipse(mask, (int(cx), int(cy)), (max(1, int(wide)), max(1, int(high))), turn, 0, 360, 1.0, -1)
            else:
                box = cv2.boxPoints(((cx, cy), (wide * 2.0, high * 2.0), turn))
                cv2.fillPoly(mask, [box.astype(np.int32)], 1.0)
        mask = np.asarray(cv2.GaussianBlur(mask, (0, 0), float(rng.uniform(0.6, 4.5))), np.float32)
        lay(
            mask * float(rng.uniform(0.35, 1.0)),
            _pick(rng, ((255, 255, 255), (255, 246, 225), (225, 238, 255))),
        )
    cover = 1 - keep
    if rng.random() < 0.4:
        a = rng.uniform(0, 2 * math.pi)
        line = np.linspace(-1, 1, SOFT, dtype=np.float32)
        light = 1 + float(rng.uniform(0.1, 0.55)) * (line[None] * math.cos(a) + line[:, None] * math.sin(a))
        keep, paint = keep * light, paint * light[..., None]
    return keep, paint, cover


def _worn(field: Image8, keep: Mask, paint: Mask) -> Image8:
    size = (CANVAS, CANVAS)
    many = cv2.merge([cv2.resize(keep, size, interpolation=cv2.INTER_LINEAR)] * 3)
    out = cv2.multiply(field, many, dtype=cv2.CV_32F)
    out = cv2.add(out, cv2.resize(paint, size, interpolation=cv2.INTER_LINEAR), dtype=cv2.CV_8U)
    return np.asarray(out, np.uint8)


def _camera(rng: np.random.Generator, s: _Style, tilt: float, loose: float) -> NDArray[np.float64]:
    """The view of a camera that does not look straight at the dial, as a 3x3 matrix."""
    yaw, pitch = rng.uniform(-tilt, tilt), rng.uniform(-tilt, tilt)
    roll = rng.normal(0, 0.08)
    cy, sy, cp, sp, cr, sr = (f(a) for a in (yaw, pitch, roll) for f in (math.cos, math.sin))
    turn = (
        np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
        @ np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
        @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    )
    half = CANVAS * (0.42 if s.panel else s.radius / CANVAS * 1.12)
    far = rng.uniform(3.0, 9.0)
    middle = CANVAS / 2
    # Canvas -> plane in units of the dial -> turned plane -> picture
    flat = np.array([[1 / half, 0, -middle / half], [0, 1 / half, -middle / half], [0, 0, 1]])
    lift = np.column_stack((turn[:, 0], turn[:, 1], np.array([0, 0, far])))
    size = OUT * 0.5 * far * rng.uniform(1 - loose, 1 + loose * 0.35)
    shift = OUT / 2 + rng.normal(0, OUT * loose * 0.25, 2)
    shot = np.array([[size, 0, shift[0]], [0, size, shift[1]], [0, 0, 1]])
    return np.asarray(shot @ lift @ flat)


def _lens(
    rng: np.random.Generator,
    picture: NDArray[np.float32],
    hard: float,
    grain: np.random.Generator | None = None,
) -> Image8:
    """Blur, light, colour, noise and JPEG. `grain` makes new noise and leaves everything else the same."""
    out = picture
    if rng.random() < 0.55:
        out = cv2.GaussianBlur(out, (0, 0), float(rng.uniform(0.3, 1.1 + 1.6 * hard)))
    if rng.random() < 0.12:
        n = int(rng.integers(3, 6 + int(6 * hard)))
        kernel = np.zeros((n, n), np.float32)
        cv2.line(kernel, (0, int(rng.integers(n))), (n - 1, int(rng.integers(n))), 1.0, 1)
        out = cv2.filter2D(out, -1, kernel / max(kernel.sum(), 1))
    warm = 1 + rng.normal(0, 0.07, 3)
    out = out * warm.astype(np.float32) * rng.uniform(0.45 - 0.2 * hard, 1.25) + rng.uniform(-14, 22)
    if rng.random() < 0.1:  # an old photo or an infrared camera
        out = np.repeat(out.mean(2, keepdims=True), 3, 2)
    noise = (grain or rng).standard_normal(out.shape, dtype=np.float32)
    out = out + noise * np.float32(rng.uniform(0.5, 7 + 12 * hard))
    done = np.clip(out, 0, 255).astype(np.uint8)
    if rng.random() < 0.5:
        ok, code = cv2.imencode(".jpg", done, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(25, 95))])
        if ok:
            done = np.asarray(cv2.imdecode(code, cv2.IMREAD_COLOR), np.uint8)
    return done


def draw_dial(
    rng: np.random.Generator,
    *,
    tilt: float = 0.75,
    loose: float = 0.16,
    fraction: float | None = None,
    hard: float | None = None,
) -> Sample:
    """One drawn gauge. `tilt`: largest camera angle in radians. `hard`: 0 to 1, a worse picture."""
    s = _style(rng)
    difficulty = float(rng.random() ** 2) if hard is None else hard
    if fraction is None:
        fraction = float(rng.uniform(-0.015, 1.01)) if rng.random() > 0.06 else float(rng.normal(0, 0.01))
    picture = Image.fromarray(_background(rng))
    _face(rng, picture, s)
    _scale(rng, picture, s)
    tip = _needles(_plan_needle(rng, s), picture, s, fraction)
    field = np.asarray(picture).copy()
    keep, paint, cover = _wear(rng, field, s, difficulty)
    field = _worn(field, keep, paint)
    matrix = _camera(rng, s, tilt * float(rng.random() ** 0.7), loose)
    # The picture gets smaller, so blur first. Without this, thin ticks turn into a false pattern.
    field = np.asarray(cv2.GaussianBlur(field, (0, 0), 0.32 * CANVAS / OUT), np.uint8)
    edge = [float(c) for c in field[:8].mean((0, 1))]
    seen = cv2.warpPerspective(field, matrix, (OUT, OUT), flags=cv2.INTER_LINEAR, borderValue=edge)
    first = s.middle - s.length / 2
    known = np.array([s.centre, tip, *(_at(s.centre, s.radius, first + s.length * i / 4) for i in range(5))])
    placed = np.column_stack((known, np.ones(len(known)))) @ matrix.T
    points = (placed[:, :2] / placed[:, 2:]) / OUT
    where = np.clip((known * SOFT / CANVAS).astype(int), 0, SOFT - 1)
    hidden = cover[where[:, 1], where[:, 0]] > 0.8
    return Sample(_lens(rng, np.asarray(seen, np.float32), difficulty), points.astype(np.float32), fraction, hidden)


class FixedCamera:
    """One camera in front of one gauge. Every frame has the needle somewhere else and new sensor noise.

    The gauge, the angle, the dirt and the light belong to the place and are drawn from `seed`. The camera
    trembles by a fraction of a pixel, and the lamp reflected in the glass gets brighter and darker.
    """

    def __init__(
        self, seed: int, *, top: float, unit: str, tilt: float = 0.3, hard: float = 0.0, wall: Colour | None = None
    ) -> None:
        self._seed, self._hard = seed, hard
        dice = np.random.default_rng((seed, 0))
        style = _style(dice)
        while style.panel or not 4.4 < style.length < 5.1 or abs(style.middle + math.pi / 2) > 0.2:
            style = _style(dice)  # a pressure gauge in a plant is round and has a scale of about 270 degrees
        self._style = style
        behind = _background(dice)
        if wall:  # a plain painted wall with soft light instead of a random one
            shade = 1.12 - 0.3 * np.linspace(0, 1, CANVAS, dtype=np.float32)[:, None, None]
            behind = np.clip(np.array(wall, np.float32) * shade * np.ones((1, CANVAS, 1)), 0, 255).astype(np.uint8)
        self._empty = Image.fromarray(behind)
        _face(dice, self._empty, style)
        _scale(dice, self._empty, style, (top, unit))
        self._matrix = _camera(dice, style, tilt, 0.05)
        self._needle = _plan_needle(np.random.default_rng((seed, 1)), style)

    def frame(self, fraction: float, tick: int) -> Image8:
        picture = self._empty.copy()
        _needles(self._needle, picture, self._style, fraction)
        field = np.asarray(picture).copy()
        keep, paint, _ = _wear(np.random.default_rng((self._seed, 2)), field, self._style, self._hard)
        field = _worn(field, keep, paint)
        field = np.asarray(cv2.GaussianBlur(field, (0, 0), 0.32 * CANVAS / OUT), np.uint8)
        now = np.random.default_rng((self._seed, 3, tick))
        tremble = np.array([[1, 0, now.normal(0, 0.12)], [0, 1, now.normal(0, 0.12)], [0, 0, 1.0]])
        seen = cv2.warpPerspective(
            field, tremble @ self._matrix, (OUT, OUT), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
        light = np.float32(1 + 0.12 * math.sin(tick / 37.0 + self._seed) * self._hard)
        return _lens(np.random.default_rng((self._seed, 4)), np.asarray(seen, np.float32) * light, self._hard, now)

    def layers(self, size: int, *, washed: bool = False) -> "Layers":
        """The same place in parts, so that a browser can paint the needle itself: dial, needle, dirty glass."""
        empty = np.asarray(self._empty).copy()
        keep, paint = np.ones((SOFT, SOFT), np.float32), np.zeros((SOFT, SOFT, 3), np.float32)
        if not washed:
            keep, paint, _ = _wear(np.random.default_rng((self._seed, 2)), empty, self._style, self._hard)
        # Light from one side brightens or darkens the dial; only what covers it belongs to the glass
        light = np.maximum(keep / np.maximum(1e-3, np.clip(keep, 0, 1)), 1)
        grown = cv2.resize(light, (CANVAS, CANVAS), interpolation=cv2.INTER_LINEAR)[..., None]
        dial = np.clip(empty * grown, 0, 255).astype(np.uint8)
        cover = 1 - np.clip(keep, 0, 1)
        colour = np.clip(paint / np.maximum(cover, 0.02)[..., None], 0, 255)
        glass = np.dstack((colour, cover * 255)).astype(np.uint8)
        matrix = np.diag([size / OUT, size / OUT, 1.0]) @ self._matrix
        lift = matrix @ np.diag([CANVAS / SOFT, CANVAS / SOFT, 1.0])
        soft = {**view, "borderMode": cv2.BORDER_CONSTANT}
        return Layers(
            np.asarray(
                cv2.warpPerspective(
                    dial, matrix, (size, size), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
                ),
                np.uint8,
            ),
            np.asarray(cv2.warpPerspective(glass, lift, (size, size), **soft), np.uint8),
            matrix,
            self._style,
            self._needle,
        )


@dataclass(frozen=True, slots=True)
class Layers:
    dial: Image8  # without needle, seen by the camera
    glass: Image8  # red, green, blue and how much is covered
    matrix: NDArray[np.float64]  # drawing plane -> picture
    style: _Style
    needle: _Needle

    def recipe(self) -> dict[str, Any]:
        """Everything a program needs to paint the needle at any reading."""
        s, n = self.style, self.needle
        first = s.middle - s.length / 2
        limit = n.limit and {"outline": n.limit[0], "angle": n.limit[1], "colour": n.limit[2]}
        shadow = n.shadow and dict(zip(("x", "y", "dark", "blur"), n.shadow, strict=True))
        parts = [{"radius": p[0], "colour": p[1]} for p in (n.cap, n.dot) if p]
        return {
            "size": self.dial.shape[0],
            "matrix": self.matrix.round(9).tolist(),
            "centre": s.centre,
            "first": first,
            "length": s.length,
            "colour": s.needle,
            "outline": n.outline,
            "limit": limit,
            "shadow": shadow,
            "caps": parts,
        }
