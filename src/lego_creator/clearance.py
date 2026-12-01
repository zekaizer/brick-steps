"""Room a model leaves under itself, read from real part triangles in model coordinates (-Y is up).

The floor is the lowest point of the parts in `0 !LC GROUND` submodels (wheels, tracks). A clearance query
gives, for every other part with geometry over an x/z region, the lowest point of that geometry there.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from .geometry import IDENTITY, Matrix, Shapes, Solid, Tri, Vec, apply, compose
from .ldraw import Document, part_id

Span = tuple[float, float]


@dataclass(eq=False)
class Placed(Solid):
    ground: str | None  # label of the `0 !LC GROUND` submodel instance the part is in


@dataclass(frozen=True)
class Region:
    """A range of x and z in model coordinates; the region reaches from the floor to the sky."""

    x: Span
    z: Span


EDGE = 1e-6
EVERYWHERE = Region((-math.inf, math.inf), (-math.inf, math.inf))


def placed(doc: Document, shapes: Shapes) -> list[Placed]:
    """Every part of the main model in model coordinates. Labels match `ldraw_measure.py`'s: `sub.ldr#3/32316#0`
    is the part on the first type 1 line of `sub.ldr`, placed by the fourth type 1 line of the main model."""
    grounds = {s.name for s in doc.models.values() if any(m.tokens == ("!LC", "GROUND") for m in s.metas)}
    out: list[Placed] = []

    def walk(name: str, rot: Matrix, pos: Vec, path: str, ground: str | None) -> None:
        for k, ref in enumerate(doc.models[name].refs):
            m = (tuple(ref.matrix[0:3]), tuple(ref.matrix[3:6]), tuple(ref.matrix[6:9]))
            r, p = compose(rot, m), apply(rot, pos, ref.pos)
            if ref.name in doc.models:
                label = f"{path}{ref.name}#{k}"
                walk(ref.name, r, p, label + "/", ground or (label if ref.name in grounds else None))
            else:
                pid = part_id(ref.name)
                out.append(Placed(f"{path}{pid}#{k}", pid, ref.name, r, p, shapes, ground))

    main = doc.main.name
    walk(main, IDENTITY, (0.0, 0.0, 0.0), "", main if main in grounds else None)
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
    return max((y for tri in part.triangles if (y := _lowest_in(tri, region)) is not None), default=None)


def clearance(parts: Iterable[Placed], region: Region) -> list[tuple[Placed, float]]:
    """(part, lowest y) of every ungrounded part with geometry in the region, lowest first."""
    found = [(p, y) for p in parts if p.ground is None and (y := lowest(p, region)) is not None]
    return sorted(found, key=lambda py: -py[1])


def ground_heights(parts: Iterable[Placed], at: float) -> dict[str, float]:
    """How far above the floor at y `at` the lowest point of each GROUND submodel instance stands."""
    return {label: at - hi[1] for label, (_, hi) in _instances(parts).items()}
