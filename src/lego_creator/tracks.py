"""Tread loops read back from a placed model.

A track is the tread links one submodel instance places. Its wheels are found from geometry, and from them
come the loop the links must close around, the slack, wheels that run into each other and other parts in the
links' way.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .geometry import GEARS, Solid

Vec = tuple[float, float, float]
Flat = tuple[float, float]

# Link pitch, inferred from the geometry and not checked on real links (ldraw-spike skill, spike-parts.md).
TREAD_PITCH = {"57518": 30.0, "88323": 30.0}
# Radius of the hinge circle around a wheel. 57519: ten links of 30 around it. 32498: taken equal to the
# sprocket, as gen_tank_rhombus_track.py and tank 4 do; how the links ride on its teeth is unknown. Any other
# wheel takes the nearest link hinge.
WRAP_RADIUS = {"57519": 48.5, "32498": 48.5}
# A wheel's centre stands within this of the links' middle plane; a round part further out runs into them.
WHEEL_CENTRING = 20.0
OPEN = 1.25  # neighbouring hinges further apart than this many pitches leave the loop open
CLOSE = 20.0  # wheel pairs whose rims are closer than this are listed
SAMPLES = 720  # points per wrap circle when tracing the loop
TOUCH = 2.0  # a wheel's rim within the links' inner reach plus this touches them
PAST = 0.5  # a part that reaches this far beyond the links' outer face stands outside the track


@dataclass(frozen=True)
class Wheel:
    labels: tuple[str, ...]  # concentric parts count as one wheel (a rim and its tyre)
    at: Vec  # model position of the first part
    rim: float  # outer radius, from the part's geometry
    wrap: float  # radius of the circle the link hinges follow around it
    wrap_from: str  # "table" or "links"
    on_loop: bool  # the loop touches it; False for a wheel inside the loop that the links pass by


@dataclass(frozen=True)
class Clash:
    a: str
    b: str
    gap: float  # between the rims; negative when they overlap


@dataclass(frozen=True)
class Intruder:
    label: str
    vertices: int  # of the part inside a link's box
    depth: float  # deepest of them, from the nearest face of that box


@dataclass(frozen=True)
class Outside:
    label: str
    past: float  # how far the part reaches beyond the links' outer face


@dataclass(frozen=True)
class Track:
    name: str  # submodel instance that places the links, "main" for the main model
    centre: Vec  # mean of the link hinges
    links: int
    pitch: float  # nominal link pitch
    spacing: float  # mean distance between neighbouring hinges as placed
    gaps: tuple[tuple[str, str, float], ...]  # neighbouring links further apart than a link reaches
    wheels: tuple[Wheel, ...]
    loop: float | None  # around the wheels' wrap circles; None with fewer than two wheels
    clashes: tuple[Clash, ...]
    intruders: tuple[Intruder, ...]
    outside: tuple[Outside, ...] = ()

    @property
    def slack(self) -> float | None:
        return None if self.loop is None else self.links * self.pitch - self.loop


def tracks(parts: Sequence[tuple[str, Solid]]) -> list[Track]:
    """Every track among `parts`, given as (submodel instance path, placed part).

    A wheel of a track is a round part (geometry.GEARS, axis along its local Z) whose axis is parallel to the
    link hinges, whose centre is inside the hinge loop within WHEEL_CENTRING of the links' middle plane, and
    whose rim reaches the links. Any other part with a vertex inside a link's own box is an intruder; a part
    whose faces cross a link without a vertex inside it is missed. With two or more tracks, a part that reaches
    past the face of a track's links away from the middle of the tracks is outside it.
    """
    groups: dict[str, list[Solid]] = {}
    for instance, p in parts:
        if p.part in TREAD_PITCH:
            groups.setdefault(instance, []).append(p)
    centres = [_centre(links) for links in groups.values()]
    middle = tuple(sum(c[i] for c in centres) / len(centres) for i in range(3)) if len(centres) > 1 else None
    return [_track(instance.rstrip("/") or "main", links, [p for _, p in parts], middle)
            for instance, links in groups.items()]


def _centre(links: list[Solid]) -> Vec:
    return tuple(sum(link.pos[i] for link in links) / len(links) for i in range(3))  # type: ignore[return-value]


def _track(name: str, links: list[Solid], parts: list[Solid], middle: Vec | None) -> Track:
    """`middle` is the mean of the tracks' centres, None for a single track."""
    normal = _unit(_column(links[0], 0))
    centre = _centre(links)
    u, v = _basis(normal)

    def flat(q: Vec) -> Flat:
        d = _sub(q, centre)
        return _dot(d, u), _dot(d, v)

    hinges = sorted(((flat(link.pos), link) for link in links), key=lambda h: math.atan2(h[0][1], h[0][0]))
    loop_points = [h for h, _ in hinges]
    pitch = TREAD_PITCH[links[0].part]
    steps = [math.dist(loop_points[i], loop_points[(i + 1) % len(hinges)]) for i in range(len(hinges))]
    gaps = tuple((hinges[i][1].label, hinges[(i + 1) % len(hinges)][1].label, d)
                 for i, d in enumerate(steps) if d > OPEN * pitch)
    lo, hi = links[0].shapes.box(links[0].name)

    found: list[tuple[Flat, float, Solid]] = []
    for p in parts:
        if p.part not in GEARS or not p.shaped or abs(_dot(_unit(_column(p, 2)), normal)) < 0.999:
            continue
        if abs(_dot(_sub(p.pos, centre), normal)) > WHEEL_CENTRING:
            continue
        c, rim = flat(p.pos), _rim(p)
        if _inside(c, loop_points) and _distance(c, loop_points) <= rim + hi[1] + TOUCH:
            found.append((c, rim, p))
    units: list[list[tuple[Flat, float, Solid]]] = []
    for item in found:
        unit = next((unit for unit in units if math.dist(unit[0][0], item[0]) < 1), None)
        if unit:
            unit.append(item)
        else:
            units.append([item])

    circles = []
    for unit in units:
        c, rim = unit[0][0], max(r for _, r, _ in unit)
        table = [WRAP_RADIUS[p.part] for _, _, p in unit if p.part in WRAP_RADIUS]
        near = [d for h in loop_points if (d := math.dist(c, h)) <= rim + 20]
        if table:
            circles.append((c, rim, max(table), "table"))
        elif near:
            circles.append((c, rim, min(near), "links"))
        else:
            circles.append((c, rim, rim, "rim"))
    outline = _hull([(c[0] + w * math.cos(a), c[1] + w * math.sin(a), k) for k, (c, _, w, _) in enumerate(circles)
                     for a in (2 * math.pi * s / SAMPLES for s in range(SAMPLES))])
    touched = {k for _, _, k in outline}
    loop = sum(math.dist(outline[i - 1][:2], outline[i][:2]) for i in range(len(outline))) if len(units) > 1 else None
    wheels = tuple(Wheel(tuple(p.label for _, _, p in unit), unit[0][2].pos, rim, wrap, source, k in touched)
                   for k, (unit, (_, rim, wrap, source)) in enumerate(zip(units, circles)))

    spans = [_span([q for _, _, p in unit for q in p.points], centre, normal) for unit in units]
    clashes = []
    for i in range(len(units)):
        for j in range(i + 1, len(units)):
            if min(spans[i][1], spans[j][1]) <= max(spans[i][0], spans[j][0]):
                continue
            gap = math.dist(circles[i][0], circles[j][0]) - circles[i][1] - circles[j][1]
            if gap < CLOSE:
                clashes.append(Clash(wheels[i].labels[0], wheels[j].labels[0], gap))

    own = {id(p) for p in links} | {id(p) for unit in units for _, _, p in unit}
    side = 0.0 if middle is None else _dot(_sub(centre, middle), normal)
    outside: tuple[Outside, ...] = ()
    if abs(side) > 1:
        out = math.copysign(1.0, side) * np.array(normal)
        face = float(np.array(centre) @ out) + max(-lo[0], hi[0])
        outside = tuple(Outside(p.label, past) for p in parts if p.part not in TREAD_PITCH and p.shaped
                        and (past := float((p.points_array @ out).max()) - face) > PAST)
    return Track(name, centre, len(links), pitch, sum(steps) / len(steps), gaps, wheels, loop, tuple(clashes),
                 tuple(_intruders([p for p in parts if id(p) not in own], links, lo, hi)), outside)


def _intruders(parts: list[Solid], links: list[Solid], lo: list[float], hi: list[float]) -> list[Intruder]:
    tol = 0.5
    reach = math.dist(lo, hi)
    box_lo = [min(link.box[0][i] for link in links) for i in range(3)]
    box_hi = [max(link.box[1][i] for link in links) for i in range(3)]
    pos = np.array([link.pos for link in links], dtype=float)
    rot = np.array([link.rot for link in links], dtype=float)
    out = []
    for p in parts:
        if not p.shaped or any(p.box[1][i] < box_lo[i] or p.box[0][i] > box_hi[i] for i in range(3)):
            continue
        pts = p.points_array
        pts = pts[((pts >= box_lo) & (pts <= box_hi)).all(axis=1)]
        deep: list[float] = []
        for some in np.array_split(pts, len(pts) * len(links) // 500_000 + 1):  # points x links at a time
            d = some[:, None, :] - pos
            near = np.abs(d[..., 0]) + np.abs(d[..., 1]) + np.abs(d[..., 2]) <= 2 * reach
            inside = np.full(near.shape, np.inf)  # how far inside each link's box, in the link's own frame
            for c in range(3):
                local = d[..., 0] * rot[:, 0, c] + d[..., 1] * rot[:, 1, c] + d[..., 2] * rot[:, 2, c]
                inside = np.minimum(inside, np.minimum(local - lo[c], hi[c] - local))
            depth = np.where(near, inside, 0.0).max(axis=1, initial=0.0)
            deep += depth[depth > tol].tolist()
        if deep:
            out.append(Intruder(p.label, len(deep), max(deep)))
    return out


_RIMS: dict[str, float] = {}


def _rim(p: Solid) -> float:
    """Outer radius around the local Z axis."""
    if p.name not in _RIMS:
        _RIMS[p.name] = max(math.hypot(x, y) for x, y, _ in p.shapes.points(p.name))
    return _RIMS[p.name]


def _span(points: list[Vec], centre: Vec, normal: Vec) -> tuple[float, float]:
    along = [_dot(_sub(q, centre), normal) for q in points]
    return min(along), max(along)


def _inside(c: Flat, poly: list[Flat]) -> bool:
    inside = False
    for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]):
        if (y0 > c[1]) != (y1 > c[1]) and c[0] < x0 + (c[1] - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
    return inside


def _distance(c: Flat, poly: list[Flat]) -> float:
    best = math.inf
    for a, b in zip(poly, poly[1:] + poly[:1]):
        ab = (b[0] - a[0], b[1] - a[1])
        n = ab[0] ** 2 + ab[1] ** 2
        t = 0.0 if n == 0 else max(0.0, min(1.0, ((c[0] - a[0]) * ab[0] + (c[1] - a[1]) * ab[1]) / n))
        best = min(best, math.dist(c, (a[0] + t * ab[0], a[1] + t * ab[1])))
    return best


def _hull(points: list[tuple[float, float, int]]) -> list[tuple[float, float, int]]:
    """Convex outline, counter-clockwise; each point keeps its tag."""
    points = sorted(points)
    if len(points) < 3:
        return points

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list = []
    upper: list = []
    for p in points:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(points):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _column(p: Solid, c: int) -> Vec:
    return p.rot[0][c], p.rot[1][c], p.rot[2][c]


def _basis(n: Vec) -> tuple[Vec, Vec]:
    """Two unit vectors that span the plane across n; for n along X they are Y and Z."""
    i = min(range(3), key=lambda k: abs(n[k]))
    e = tuple(1.0 if k == i else 0.0 for k in range(3))
    u = _unit(_sub(e, tuple(_dot(e, n) * x for x in n)))
    return u, (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])


def _unit(a: Vec) -> Vec:
    n = math.sqrt(_dot(a, a))
    return a[0] / n, a[1] / n, a[2] / n


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a: Vec, b: Vec) -> Vec:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]
