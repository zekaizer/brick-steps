"""Room a model leaves under itself and in front of the hub's buttons and sockets, read from real part triangles
in model coordinates (-Y is up).

The floor is the lowest point of the parts in `0 !LC GROUND` submodels (wheels, tracks). A clearance query
gives, for every other part with geometry over an x/z region, the lowest point of that geometry there.
Each hub feature in ACCESS needs a room, a prism in the hub's frame that every other part must stay out of.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

import numpy as np

from .cables import HUB_PARTS, HUB_PORT_POINTS
from .geometry import IDENTITY, Matrix, Shapes, Solid, Tri, Vec, apply, compose
from .ldraw import Document, PartRef, part_id
from .motion import parse_turns

Span = tuple[float, float]


@dataclass(eq=False)
class Placed(Solid):
    ground: str | None  # label of the `0 !LC GROUND` submodel instance the part is in
    turns: tuple[str, ...] = ()  # labels of the `0 !LC TURN` submodel instances it is in, outermost first


@dataclass(frozen=True)
class Turning:
    """One placement of a `0 !LC TURN` submodel, its axis and pivot in model coordinates as drawn."""

    label: str
    role: str
    axis: Vec
    pivot: Vec
    start: float
    end: float


@dataclass(frozen=True)
class Region:
    """A range of x and z in model coordinates; the region reaches from the floor to the sky."""

    x: Span
    z: Span


EDGE = 1e-6
EVERYWHERE = Region((-math.inf, math.inf), (-math.inf, math.inf))


def _walk(doc: Document) -> Iterator[tuple[str, PartRef, Matrix, Vec, str | None, tuple[str, ...]]]:
    """(label, reference, rotation, position, GROUND instance, TURN instances) of every reference under the main
    model, in model coordinates; a submodel's label is its instance's."""
    grounds = {s.name for s in doc.models.values() if any(m.tokens == ("!LC", "GROUND") for m in s.metas)}
    turning = {s.name for s in doc.models.values() if any(m.tokens[:2] == ("!LC", "TURN") for m in s.metas)}

    def walk(name: str, rot: Matrix, pos: Vec, path: str, ground: str | None, turns: tuple[str, ...]):
        for k, ref in enumerate(doc.models[name].refs):
            m = (tuple(ref.matrix[0:3]), tuple(ref.matrix[3:6]), tuple(ref.matrix[6:9]))
            r, p = compose(rot, m), apply(rot, pos, ref.pos)
            if ref.name in doc.models:
                label = f"{path}{ref.name}#{k}"
                yield label, ref, r, p, ground, turns
                yield from walk(ref.name, r, p, label + "/", ground or (label if ref.name in grounds else None),
                                turns + (label,) * (ref.name in turning))
            else:
                yield f"{path}{part_id(ref.name)}#{k}", ref, r, p, ground, turns

    main = doc.main.name
    yield from walk(main, IDENTITY, (0.0, 0.0, 0.0), "", main if main in grounds else None, ())


def placed(doc: Document, shapes: Shapes) -> list[Placed]:
    """Every part of the main model in model coordinates. Labels match `ldraw_measure.py`'s: `sub.ldr#3/32316#0`
    is the part on the first type 1 line of `sub.ldr`, placed by the fourth type 1 line of the main model."""
    return [Placed(label, part_id(ref.name), ref.name, r, p, shapes, ground, turns)
            for label, ref, r, p, ground, turns in _walk(doc) if ref.name not in doc.models]


def turnings(doc: Document) -> list[Turning]:
    """Every placement of a submodel declared with `0 !LC TURN`, outer ones before the ones inside them."""
    declared = {t.submodel: t for t in reversed(parse_turns(doc)[0])}
    out = []
    for label, ref, r, p, _, _ in _walk(doc):
        if (t := declared.get(ref.name)) is not None:
            out.append(Turning(label, t.role, apply(r, (0.0, 0.0, 0.0), t.axis), apply(r, p, t.pivot), t.start, t.end))
    return out


def floor(parts: Iterable[Placed]) -> float | None:
    """y of the lowest point of the grounded parts; None without any."""
    return max((p.box[1][1] for p in parts if p.ground and p.shaped), default=None)


def _instances(parts: Iterable[Placed]) -> dict[str, tuple[list[float], list[float]]]:
    """Box of each GROUND submodel instance."""
    boxes: dict[str, tuple[list[float], list[float]]] = {}
    for p in parts:
        if p.ground is None or not p.shaped:
            continue
        lo, hi = p.box
        if p.ground in boxes:
            blo, bhi = boxes[p.ground]
            lo, hi = [min(a, b) for a, b in zip(lo, blo)], [max(a, b) for a, b in zip(hi, bhi)]
        boxes[p.ground] = (lo, hi)
    return boxes


def between_ground(parts: list[Placed]) -> Region:
    """The region between the inner faces of the GROUND submodels left (x < 0) and right (x > 0) of the model's
    centre line, over the z range both sides cover. Raises ValueError unless both sides have one."""
    left, right = [], []
    for lo, hi in _instances(parts).values():
        centre = (lo[0] + hi[0]) / 2
        if centre < 0:
            left.append((lo, hi))
        elif centre > 0:
            right.append((lo, hi))
    if not left or not right:
        raise ValueError("'between' needs 0 !LC GROUND submodels on both sides of x 0")
    x = (max(hi[0] for _, hi in left), min(lo[0] for lo, _ in right))
    z = (max(min(lo[2] for lo, _ in left), min(lo[2] for lo, _ in right)),
         min(max(hi[2] for _, hi in left), max(hi[2] for _, hi in right)))
    return Region(x, z)


def _clip(poly: list[Vec], i: int, bound: float, sign: int) -> list[Vec]:
    """The part of a convex polygon where sign * (v[i] - bound) >= 0 (Sutherland-Hodgman, one plane)."""
    out: list[Vec] = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        da, db = sign * (a[i] - bound), sign * (b[i] - bound)
        if da >= 0:
            out.append(a)
        if (da < 0) != (db < 0):
            t = da / (da - db)
            out.append(tuple(a[k] + t * (b[k] - a[k]) for k in range(3)))  # type: ignore[arg-type]
    return out


def _lowest_in(tri: Tri, region: Region) -> float | None:
    """The region is open: a face lying on its boundary, such as the inner face of a wall that bounds it, is out."""
    xs, zs = [v[0] for v in tri], [v[2] for v in tri]
    (x0, x1), (z0, z1) = (region.x[0] + EDGE, region.x[1] - EDGE), (region.z[0] + EDGE, region.z[1] - EDGE)
    if max(xs) < x0 or min(xs) > x1 or max(zs) < z0 or min(zs) > z1:
        return None
    poly = list(tri)
    for i, bound, sign in ((0, x0, 1), (0, x1, -1), (2, z0, 1), (2, z1, -1)):
        if poly and not all(sign * (v[i] - bound) >= 0 for v in poly):
            poly = _clip(poly, i, bound, sign)
    return max((v[1] for v in poly), default=None)


def lowest(part: Solid, region: Region) -> float | None:
    """y of the lowest point of the part's triangles within the region; None when none reaches into it."""
    lo, hi = part.box
    if not part.shaped or hi[0] < region.x[0] or lo[0] > region.x[1] or hi[2] < region.z[0] or lo[2] > region.z[1]:
        return None
    tris = part.triangles_array
    xs, zs = tris[:, :, 0], tris[:, :, 2]
    (x0, x1), (z0, z1) = (region.x[0] + EDGE, region.x[1] - EDGE), (region.z[0] + EDGE, region.z[1] - EDGE)
    reaches = ~((xs.max(axis=1) < x0) | (xs.min(axis=1) > x1) | (zs.max(axis=1) < z0) | (zs.min(axis=1) > z1))
    whole = reaches & ((xs >= x0) & (xs <= x1) & (zs >= z0) & (zs <= z1)).all(axis=1)  # nothing to clip off
    ys = [float(tris[whole][:, :, 1].max())] if whole.any() else []
    ys += [y for tri in tris[reaches & ~whole].tolist()
           if (y := _lowest_in(tuple(map(tuple, tri)), region)) is not None]
    return max(ys, default=None)


def clearance(parts: Iterable[Placed], region: Region) -> list[tuple[Placed, float]]:
    """(part, lowest y) of every ungrounded part with geometry in the region, lowest first."""
    found = [(p, y) for p in parts if p.ground is None and (y := lowest(p, region)) is not None]
    return sorted(found, key=lambda py: -py[1])


def ground_heights(parts: Iterable[Placed], at: float) -> dict[str, float]:
    """How far above the floor at y `at` the lowest point of each GROUND submodel instance stands."""
    return {label: at - hi[1] for label, (_, hi) in _instances(parts).items()}


@dataclass(frozen=True)
class Feature:
    """Room one hub feature needs: a prism standing out of the hub's face, in the hub's own frame."""

    name: str
    centre: Vec  # on the hub's face
    out: Vec  # unit, out of the face
    across: Vec  # unit, along the face
    # (angle of a side's outward normal from `across` towards `out` x `across`, its distance from the centre)
    sides: tuple[tuple[float, float], ...]
    reach: float  # how far out of the face the room goes
    port: str | None = None

    def outline(self, grow: float | None = None) -> list[tuple[float, float]]:
        """Corners on the face, in (across, out x across); with `grow`, of the sides moved out by it from the
        centre instead of their own distances."""
        lines = [(math.cos(math.radians(a)), math.sin(math.radians(a)), d if grow is None else grow)
                 for a, d in self.sides]
        corners = []
        for (a1, b1, d1), (a2, b2, d2) in zip(lines, lines[1:] + lines[:1]):
            det = a1 * b2 - a2 * b1
            corners.append(((d1 * b2 - d2 * b1) / det, (a1 * d2 - a2 * d1) / det))
        return corners


def _rect(half_across: float, half_side: float) -> tuple[tuple[float, float], ...]:
    return ((0, half_across), (90, half_side), (180, half_across), (270, half_side))


def _round(radius: float) -> tuple[tuple[float, float], ...]:
    """A circle as the 12-gon around it, so the room is never smaller than the circle."""
    return tuple((a, radius) for a in range(0, 360, 30))


UP, X, Z = (0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
FINGER = 40  # room above a button for a fingertip to come down on it
PLUG = 50  # room out of a socket for a plug and its cable to bend away
# Hub 45601c01 (and 45601): bottom centre origin, top face at y -80, USB at +Z. Buttons and the USB connector are
# measured from the hub's subparts (u9395 centre button ring, u9397 arrow buttons, u9394 Bluetooth button ring,
# u9401 micro-USB connector); plug sizes are estimates around the measured openings (socket 31 x 16, USB 19 x 7).
# Left and right are seen from above with the centre button away from you, the model's front.
ACCESS: tuple[Feature, ...] = (
    Feature("centre button", (0, -80, -80), UP, X, _round(19.2), FINGER),
    Feature("left button", (-32.9, -80, -80), UP, X, _rect(15.9, 8.8), FINGER),
    Feature("right button", (32.9, -80, -80), UP, X, _rect(15.9, 8.8), FINGER),
    Feature("Bluetooth button", (40, -80, 80), UP, X, _round(12.5), FINGER),
    Feature("USB port", (0, -70, 110), Z, X, _rect(14, 9), PLUG),
    *(Feature(f"port {port}", at, (math.copysign(1.0, at[0]), 0.0, 0.0), Z, _rect(20, 12), PLUG, port)
      for port, at in HUB_PORT_POINTS.items()),
)


@dataclass(frozen=True)
class Access:
    hub: str
    feature: Feature
    blocked: list[tuple[str, float]]  # (part, how far its deepest face is inside the room) deepest first
    near: list[tuple[str, float]]  # parts within NEAR outside it, and how far the room could grow before each


TOUCH = 0.5  # parts reaching less than this into a room only touch it
NEAR = 40  # how far from a room a part is still named as the nearest


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


class _Room:
    """A feature's prism placed with its hub. `gap` measures a triangle against it by how far the prism could
    grow (its sides moved out and its ends moved apart, all by the same amount) before it meets the triangle:
    negative when they overlap. Separating axes: the prism's faces, the triangle's normal and their edges'
    cross products, so the result is exact for the prism."""

    def __init__(self, f: Feature, rot: Matrix, pos: Vec) -> None:
        out, u = apply(rot, (0, 0, 0), f.out), apply(rot, (0, 0, 0), f.across)
        v = _cross(out, u)
        base = apply(rot, pos, f.centre)

        def world(a: float, b: float, t: float, at: Vec = (0.0, 0.0, 0.0)) -> Vec:
            return tuple(at[i] + a * u[i] + b * v[i] + t * out[i] for i in range(3))  # type: ignore[return-value]

        self.corners = [world(a, b, t, base) for a, b in f.outline() for t in (0, f.reach)]
        self.unit = [world(a, b, t) for a, b in f.outline(1.0) for t in (-1, 1)]
        normals = {a % 180: world(math.cos(math.radians(a)), math.sin(math.radians(a)), 0) for a, _ in f.sides}
        self.edges = [out] + [_cross(out, n) for n in normals.values()]
        self.faces = [self._axis(a) for a in [out, *normals.values()]]
        self.box = ([min(c[i] for c in self.corners) for i in range(3)],
                    [max(c[i] for c in self.corners) for i in range(3)])

    def _axis(self, a: Vec) -> tuple[Vec, float, float, float]:
        ps = [_dot(a, c) for c in self.corners]
        return a, min(ps), max(ps), max(abs(_dot(a, k)) for k in self.unit)

    def near(self, lo: list[float], hi: list[float], reach: float) -> bool:
        return all(lo[i] <= self.box[1][i] + reach and hi[i] >= self.box[0][i] - reach for i in range(3))

    def gap(self, tri: Tri, enough: float) -> float:
        """How far the room could grow before it meets the triangle; any value from `enough` up when it is
        that far or farther."""
        best = -math.inf
        e = [_sub(tri[1], tri[0]), _sub(tri[2], tri[1]), _sub(tri[0], tri[2])]
        crossed = (self._axis(a) for a in [_cross(e[0], e[1])] + [_cross(d, t) for d in self.edges for t in e])
        for a, lo, hi, unit in itertools.chain(self.faces, crossed):
            if unit < 1e-9:
                continue
            ps = [_dot(a, w) for w in tri]
            best = max(best, (min(ps) - hi) / unit, (lo - max(ps)) / unit)
            if best >= enough:
                break
        return best


def access(parts: list[Placed], used_ports: set[str]) -> list[Access]:
    """Every feature of every hub with the parts in its room; port sockets only for ports in `used_ports`."""
    out = []
    for hub in (p for p in parts if p.part in HUB_PARTS):
        for f in ACCESS:
            if f.port is not None and f.port not in used_ports:
                continue
            room = _Room(f, hub.rot, hub.pos)
            gaps: dict[str, float] = {}
            for p in parts:
                if p is hub or not p.shaped or not room.near(*p.box, NEAR * 1.1):
                    continue
                lo, hi = p.triangle_bounds
                close = ((lo <= np.add(room.box[1], NEAR * 1.1)) & (hi >= np.subtract(room.box[0], NEAR * 1.1))).all(axis=1)
                for tri in p.triangles_array[close].tolist():  # the triangles room.near accepts, in order
                    g = room.gap(tuple(map(tuple, tri)), min(gaps.get(p.label, NEAR), NEAR))
                    if g < gaps.get(p.label, math.inf):
                        gaps[p.label] = g
            blocked = sorted(((label, -g) for label, g in gaps.items() if g < -TOUCH), key=lambda lg: -lg[1])
            near = sorted(((label, max(g, 0.0)) for label, g in gaps.items() if -TOUCH <= g < NEAR),
                          key=lambda lg: lg[1])
            out.append(Access(hub.label, f, blocked, near))
    return out
