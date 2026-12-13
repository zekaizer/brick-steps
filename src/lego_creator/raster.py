"""Placed parts sampled along a direction: where the parallel lines of a square grid cross their faces.

`hidden` finds the new parts of a step that other parts cover in both views a builder first sees it in. A view is
in perspective: its camera's projection is applied to the faces first, which leaves them flat and turns the lines of
sight into parallel lines. `sweep` looks along a movement of parts for the faces of others in their way.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .clearance import placed
from .geometry import Shapes, Solid
from .instructions import plan
from .ldraw import Document, part_id

# From the model to the camera, in LDraw axes: LeoCAD's home viewpoint (`--camera-angles 19.47 45` gives the same
# picture) and VIEW_DIR of site_assets/viewer3d.js.
PICTURE_VIEW = (1.0, -0.5, -1.0)
VIEWER_VIEW = (-1.0, -0.85, -1.0)
HALF_FOV = math.tan(math.radians(30 / 2))  # both cameras see 30 degrees from top to bottom
PICTURE_ASPECT = 4 / 3  # of export.STEP_SIZE
VIEW_CELL = 3.0  # LDU between lines of sight in the middle of the model; a half bush covers about 20 of them
FLUSH = 0.5  # LDU behind the front face at which a face still shows: two faces drawn in one place
SHOWN = 0.05  # of the lines of sight to a part reach it; at 2 percent nothing of it can be made out in a step picture
SHOWN_LINES = 4  # at least
GRID_OFFSET = (0.317, 0.183)  # of a cell: keeps the lines off the edges of parts, which lie on round coordinates
SWEEP_CELL = 1.0  # LDU between the lines along a movement
TOUCH = 0.5  # LDU by which parts drawn in contact may overlap
BRUSH = 10.0  # square LDU
LINE = 1e5  # LDU, longer than any model


@dataclass(frozen=True)
class Crossings:
    """One entry per line and face it crosses."""

    line: np.ndarray  # (n, 2): the line's place in the grid, which is the same for every call with one direction
    depth: np.ndarray  # (n,): along the direction
    face: np.ndarray  # (n,): index of the triangle


def crossings(triangles: np.ndarray, direction: Sequence[float], cell: float) -> Crossings:
    """Where the lines along `direction`, `cell` apart, cross the triangles, shape (m, 3, 3). A triangle that the
    lines run along is not crossed."""
    d = np.array(direction, dtype=float)
    d /= np.linalg.norm(d)
    u = np.cross(d, np.eye(3)[np.argmin(np.abs(d))])
    u /= np.linalg.norm(u)
    flat = triangles @ np.stack([u, np.cross(d, u)], axis=1) / cell - GRID_OFFSET
    a, b, c = flat[:, 0], flat[:, 1], flat[:, 2]
    lo = np.ceil(np.minimum(np.minimum(a, b), c)).astype(int)
    size = np.maximum(np.floor(np.maximum(np.maximum(a, b), c)).astype(int) - lo + 1, 0)
    ab, ac = b - a, c - a
    det = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    # Every line within a triangle's bounds, then those inside the triangle.
    count = np.where(np.abs(det) > 1e-9, size[:, 0] * size[:, 1], 0)
    face = np.repeat(np.arange(len(triangles)), count)
    nth = np.arange(len(face)) - np.repeat(np.cumsum(count) - count, count)
    line = lo[face] + np.stack(np.divmod(nth, size[face, 1]), axis=1)
    px, py = (line - a[face]).T
    s = (px * ac[face, 1] - py * ac[face, 0]) / det[face]
    t = (ab[face, 0] * py - ab[face, 1] * px) / det[face]
    inside = (s >= 0) & (t >= 0) & (s + t <= 1)
    face, line, s, t = face[inside], line[inside], s[inside], t[inside]
    at = triangles[face] @ d
    return Crossings(line, at[:, 0] + s * (at[:, 1] - at[:, 0]) + t * (at[:, 2] - at[:, 0]), face)


@dataclass(frozen=True)
class Hidden:
    """A kind of part, new in a step, of which no copy shows in any start view."""

    submodel: str
    step: int  # 1-based
    part: str  # part id, or the sub-assembly's name
    copies: int


def hidden(doc: Document, shapes: Shapes) -> list[Hidden]:
    """In build order. A part is covered by those of its own step and of earlier ones; one without geometry is
    left out."""
    out = []
    for section in plan(doc):
        refs = doc.models[section.submodel].refs
        # The section as the main model: the first level of a label is then the index of its reference.
        alone = Document({section.submodel: doc.models[section.submodel], **doc.models})
        parts = [p for p in placed(alone, shapes) if p.shaped]
        if not parts:
            continue
        triangles = np.concatenate([p.triangles_array for p in parts])
        owner = np.repeat([int(p.label.split("/")[0].rpartition("#")[2]) for p in parts],
                          [len(p.triangles_array) for p in parts])
        step = np.array([ref.step for ref in refs])
        lo, hi = np.min([p.box[0] for p in parts], axis=0), np.max([p.box[1] for p in parts], axis=0)
        middle = (lo + hi) / 2
        triangles -= middle
        shown = (_shown(_seen(triangles, PICTURE_VIEW, _picture_distance(parts, middle)), owner, step)
                 | _shown(_seen(triangles, VIEWER_VIEW, _viewer_distance(np.linalg.norm(hi - lo) / 2)), owner, step))
        kinds: dict[tuple[int, str], list[bool]] = {}
        for i in np.unique(owner):
            kinds.setdefault((refs[i].step, part_id(refs[i].name)), []).append(bool(shown[i]))
        out += [Hidden(section.submodel, s + 1, part, len(copies)) for (s, part), copies in kinds.items()
                if not any(copies)]
    return out


def _picture_distance(parts: Sequence[Solid], middle: np.ndarray) -> float:
    """How far LeoCAD's camera is from the middle of the finished section: as near as keeps every corner of every
    part's own box in the picture. In step pictures of three models the silhouette worked out so overlaps
    LeoCAD's by 94 to 99 percent."""
    which = np.array(list(np.ndindex(2, 2, 2)))
    corners = np.concatenate([np.array(p.shapes.box(p.name))[which, range(3)] @ np.array(p.rot).T + p.pos
                              for p in parts])
    right, up, back = ((corners - middle) @ _camera(PICTURE_VIEW).T).T
    return (np.maximum(np.abs(right) / PICTURE_ASPECT, np.abs(up)) / HALF_FOV + back).max()


def _viewer_distance(radius: float) -> float:
    """How far viewer3d.js starts from the middle of the ball around the finished section's box."""
    return radius / math.sin(math.atan(HALF_FOV)) * 1.05


def _camera(view: Sequence[float]) -> np.ndarray:
    """Unit vectors to the right, up and towards the camera, as rows."""
    back = np.array(view) / np.linalg.norm(view)
    right = np.cross(back, (0, 1, 0))
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(back, right), back])


def _seen(triangles: np.ndarray, view: Sequence[float], distance: float) -> np.ndarray:
    """Faces around the origin in the perspective of a camera `distance` from it: right, up, and towards the
    camera, each in LDU at the origin."""
    right, up, back = np.moveaxis(triangles @ _camera(view).T, -1, 0)
    scale = distance / (distance - back)
    return np.stack([right * scale, up * scale, distance * scale], axis=-1)


def _shown(triangles: np.ndarray, owner: np.ndarray, step: np.ndarray) -> np.ndarray:
    """Per reference, whether it shows when its step is done. The camera is towards +Z; `owner` is each triangle's
    reference."""
    found = crossings(triangles, (0, 0, 1), VIEW_CELL)
    column, row = (found.line - found.line.min(axis=0)).T
    line = column * (row.max() + 1) + row
    ref = owner[found.face]
    order = np.argsort(step[ref], kind="stable")
    front = np.full(line.max() + 1, -np.inf)
    seen = np.zeros(len(line), dtype=bool)
    for new in np.split(order, np.flatnonzero(np.diff(step[ref][order])) + 1):
        np.maximum.at(front, line[new], found.depth[new])
        seen[new] = found.depth[new] >= front[line[new]] - FLUSH

    def lines(faces: np.ndarray | slice) -> np.ndarray:
        """How many different lines of sight cross each reference's faces."""
        return np.bincount(np.unique(ref[faces] * len(front) + line[faces]) // len(front), minlength=len(step))

    return lines(seen) >= np.maximum(SHOWN_LINES, SHOWN * lines(slice(None)))


@dataclass(frozen=True)
class Contact:
    """A part that stands in the way of a movement."""

    label: str
    travel: float  # LDU until the moving parts meet it
    area: float  # square LDU of it that they meet there, seen along the movement


def sweep(moving: Sequence[Solid], others: Sequence[Solid], axis: int, sign: int) -> list[Contact]:
    """What the parts of `moving`, moved together along an axis, run into, nearest first. Faces along the movement
    stop nothing, so a pin or axle slides in its hole. Nor does less than BRUSH of a part: a round hole is drawn
    with flat sides, whose middles stand in the way of a round pin."""
    direction = np.zeros(3)
    direction[axis] = sign
    _, front, reach = _faces(moving, direction, ahead=True)
    part, line, depth = _faces(others, direction, ahead=False)
    if not len(front) or not len(line):
        return []
    # Both on one scale: the lines one after the other, each longer than any model.
    _, nth = np.unique(np.concatenate([front, line]), axis=0, return_inverse=True)
    start = nth.ravel() * LINE
    front, at = np.sort(start[:len(front)] + reach), start[len(front):] + depth
    travel = at - front[np.searchsorted(front, at + TOUCH) - 1]  # from the moving face that gets there first
    contacts = []
    for n in np.unique(part):
        far = np.sort(travel[(part == n) & (travel >= -TOUCH) & (travel < LINE / 2)])
        lines = math.ceil(BRUSH / SWEEP_CELL ** 2)
        if len(far) >= lines:
            first = max(0.0, float(far[lines - 1]))
            contacts.append(Contact(others[n].label, first, float(np.sum(far <= first + TOUCH)) * SWEEP_CELL ** 2))
    return sorted(contacts, key=lambda c: c.travel)


def _faces(solids: Sequence[Solid], direction: np.ndarray, *, ahead: bool) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(index of the solid, line, depth) of every crossing with a face on the solids' far side along `direction`
    (`ahead`) or on their near side.

    Part files do not say reliably which way a face looks, so the faces a line crosses in a part are taken in
    turn from the nearer outside: the first is where it goes in, the second where it comes out. Some parts have a
    face inside, as an axle with a stop where the stop sits: with an odd number of faces the middle one is left out,
    unless it is the only one.
    """
    if not solids:
        return np.empty(0, dtype=int), np.empty((0, 2), dtype=int), np.empty(0)
    found = crossings(np.concatenate([s.triangles_array for s in solids]), direction, SWEEP_CELL)
    owner = np.repeat(np.arange(len(solids)), [len(s.triangles_array) for s in solids])[found.face]
    order = np.lexsort((found.depth, found.line[:, 1], found.line[:, 0], owner))
    owner, line, depth = owner[order], found.line[order], found.depth[order]
    starts = np.flatnonzero(np.r_[True, (np.diff(owner) != 0) | (np.diff(line, axis=0) != 0).any(axis=1)][:len(owner)])
    count = np.diff(np.r_[starts, len(owner)])
    below = np.arange(len(owner)) - np.repeat(starts, count)
    above = np.repeat(count, count) - 1 - below
    near, far = (above, below) if ahead else (below, above)
    keep = np.where(near <= far, near % 2 == 0, far % 2 == 1) & ((near != far) | (near == 0))
    return owner[keep], line[keep], depth[keep]
