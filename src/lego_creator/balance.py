"""Rough balance of a model as drawn and while its `0 !LC TURN` sub-assemblies move.

Each part weighs what the caller's mass table says (`part_mass` is the rough one) and counts at its origin. The
floor contacts are the points of `0 !LC GROUND` parts within 2 LDU of the lowest of them; the centre of gravity
must stay over their hull.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from . import assembly
from .clearance import Placed, Turning
from .geometry import Solid, Vec, apply
from .motion import rotation

Point = tuple[float, float]
# Rough weights in grams; any other part is weighed by its box, beams by their holes.
GRAMS = {"45601c01": 155, "54675": 55, "54675c01": 58, "54696p01": 38, "54696p01c01": 41, "37308c01": 15,
         "37316c01": 20, "37312c01": 15, "39794": 7, "39790": 10, "39369": 20, "64179": 4, "15458": 6, "11954": 6,
         "24119": 4, "41751": 8, "41749": 4, "41750": 4, "3738": 2.5, "39789": 3, "44375b": 4, "32498": 3,
         "46372": 2, "18938": 12, "18939": 8, "57518": 1.2, "57519": 4}
BEAM_HOLES = {"32523": 3, "32316": 5, "32524": 7, "40490": 9, "32525": 11, "41239": 13, "32278": 15}


@dataclass(frozen=True)
class Pose:
    angles: Mapping[str, float]  # degrees per turning placement; the ones left out stay as drawn
    cg: Point  # (x, z)
    margin: float  # LDU inside the nearest edge of the floor contacts; negative outside, -inf without a hull


@dataclass(frozen=True)
class Sweep:
    rest: Pose
    alone: dict[str, Pose]  # per turning placement, its worst angle with the others as drawn
    worst: Pose  # the worst combination of angles
    step: float  # degrees between the angles tried inside each range
    poses: int  # combinations tried


def _hull(pts: list[Point]) -> list[Point]:
    """Convex hull, counter-clockwise in (x, z) (monotone chain)."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o: Point, a: Point, b: Point) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[Point] = []
    upper: list[Point] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _margin(cg: Point, hull: list[Point]) -> float:
    if len(hull) < 3:
        return -math.inf
    return min(((x1 - x0) * (cg[1] - z0) - (z1 - z0) * (cg[0] - x0)) / math.hypot(x1 - x0, z1 - z0)
               for (x0, z0), (x1, z1) in zip(hull, hull[1:] + hull[:1]))


def part_mass(p: Solid) -> float:
    if p.part in GRAMS:
        return GRAMS[p.part]
    if p.part in BEAM_HOLES:
        return 0.23 * BEAM_HOLES[p.part]
    lo, hi = p.shapes.box(p.name) if p.shaped else ([0.0] * 3, [0.0] * 3)
    return min(20.0, 1.5e-5 * (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2]))


def balance_report(ps: list[assembly.Placed]) -> dict:
    """Rough mass and centre of gravity (x, z) against the hull of the lowest points of `0 !LC GROUND` parts."""
    total = sum(part_mass(p) for p in ps)
    cg = (sum(part_mass(p) * p.pos[0] for p in ps) / total, sum(part_mass(p) * p.pos[2] for p in ps) / total)
    ground = [p for p in ps if p.ground]
    floor = max((p.box[1][1] for p in ground), default=0.0)
    hull = _hull([(v[0], v[2]) for p in ground for v in p.points if v[1] >= floor - 2])
    margin = _margin(cg, hull)
    return {"mass": total, "cg": cg, "floor": floor, "support": hull, "margin": margin, "inside": margin > 0}


def _angles(t: Turning, step: float) -> list[float]:
    """Both ends of the range and every multiple of `step` inside it, one of each direction."""
    inside = [k * step for k in range(math.ceil(t.start / step), math.floor(t.end / step) + 1)]
    out: dict[float, float] = {}
    for a in [t.start, t.end, *inside]:
        out.setdefault(round(a % 360, 6), a)
    return sorted(out.values())


class Stance:
    """The model's weight and floor contacts, ready to be posed. A part in nested turning placements turns with
    the inner one first, then with each outer one, each about its axis as drawn."""

    def __init__(self, parts: list[Placed], turnings: list[Turning], mass: Callable[[Solid], float]) -> None:
        self.turnings = turnings
        weights: dict[str, float] = {}
        self._groups: dict[tuple[str, ...], tuple[float, Vec]] = {}
        for p in parts:
            m = weights.setdefault(p.name, mass(p))
            total, moment = self._groups.get(p.turns, (0.0, (0.0, 0.0, 0.0)))
            self._groups[p.turns] = (total + m, tuple(moment[i] + m * p.pos[i] for i in range(3)))
        self.mass = sum(m for m, _ in self._groups.values())
        self._ground: dict[tuple[str, ...], list[Vec]] = {}
        for p in parts:
            if p.ground is not None:
                self._ground.setdefault(p.turns, []).extend(p.points)
        self._fixed = self._support(self._ground) if all(not chain for chain in self._ground) else None

    @staticmethod
    def _support(ground: Mapping[tuple[str, ...], list[Vec]]) -> list[Point]:
        pts = [v for vs in ground.values() for v in vs]
        if not pts:
            return []
        floor = max(v[1] for v in pts)
        return _hull([(v[0], v[2]) for v in pts if v[1] >= floor - 2])

    def pose(self, angles: Mapping[str, float]) -> Pose:
        moves = {t.label: (rotation(t.axis, angles[t.label]), t.pivot) for t in self.turnings if angles.get(t.label)}

        def place(chain: tuple[str, ...], v: Vec) -> Vec:
            for label in reversed(chain):
                if label in moves:
                    r, pivot = moves[label]
                    v = apply(r, pivot, (v[0] - pivot[0], v[1] - pivot[1], v[2] - pivot[2]))
            return v

        x = z = 0.0
        for chain, (m, moment) in self._groups.items():
            if m:
                c = place(chain, (moment[0] / m, moment[1] / m, moment[2] / m))
                x, z = x + m * c[0], z + m * c[2]
        cg = (x / self.mass, z / self.mass) if self.mass else (0.0, 0.0)
        hull = self._fixed if self._fixed is not None else self._support(
            {chain: [place(chain, v) for v in vs] for chain, vs in self._ground.items()})
        return Pose({label: a for label, a in angles.items() if a}, cg, _margin(cg, hull))

    def sweep(self, step: float = 15.0, limit: int = 20000) -> Sweep:
        """Every combination of angles from `_angles`, with `step` doubled until there are at most `limit`."""
        while step < 360 and math.prod(len(_angles(t, step)) for t in self.turnings) > limit:
            step *= 2
        tries = [[(t.label, a) for a in _angles(t, step)] for t in self.turnings]
        rest = self.pose({})
        alone = {t.label: min((self.pose({t.label: a}) for _, a in options), key=lambda p: p.margin)
                 for t, options in zip(self.turnings, tries)}
        poses = [self.pose(dict(combo)) for combo in itertools.product(*tries)]
        return Sweep(rest, alone, min(poses, key=lambda p: p.margin), step, len(poses))
