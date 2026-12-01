"""Where a part goes so that one of its joints lies on another's line: joints from hole primitives, turns from the
ldraw-spike rotation tables.

A joint is a hole (read from the part's hole primitives) or the shaft of a pin or axle (its local X). Coordinates
are those of the frame the joint is given in: the part's own frame from `joints`, a submodel's after `Joint.moved`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from lego_creator.geometry import AXLES, BUSHES, CONNECTORS, IDENTITY, Matrix, Shapes, Vec, apply, compose, refs

# Hole primitives by what fits them. `npeghol*` is the surface between holes, not a hole.
PIN_HOLES = ("peghole", "beamhole", "connhole")
AXLE_HOLES = ("axlehol", "axl2hole", "axl3hole")
# Axle pins: one end a pin, the other an axle.
MIXED = frozenset({"3749", "43093", "11214", "18651"})
MODULE = 20  # depth assumed for a hole drawn with a face ring at one end only
JOIN_GAP = 18  # face rings this close on one line are the two ends of one hole

# Both tables of the ldraw-spike skill, in its order; tests/test_place.py keeps them equal.
ROTATIONS: dict[str, Matrix] = {
    "identity": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    "Ry+90": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
    "Ry-90": ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
    "Ry180": ((-1, 0, 0), (0, 1, 0), (0, 0, -1)),
    "Rx+90": ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
    "Rx-90": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    "Rx180": ((1, 0, 0), (0, -1, 0), (0, 0, -1)),
    "Rz+90": ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
    "Rz-90": ((0, 1, 0), (-1, 0, 0), (0, 0, 1)),
    "upright beam": ((0, 1, 0), (0, 0, -1), (-1, 0, 0)),
    "beam along X, holes along Z": ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
    "frame on edge": ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
    "T or L beam on edge": ((0, -1, 0), (0, 0, -1), (1, 0, 0)),
    "curved panel as a leading edge": ((0, 0, -1), (-1, 0, 0), (0, 1, 0)),
}


class Refusal(ValueError):
    """A placement that the joint data rules out; the message says why."""


@dataclass(frozen=True)
class Joint:
    part: str
    index: int
    centre: Vec
    axis: int  # 0, 1 or 2: the frame axis the joint runs along
    kind: str | None  # "pin", "axle" or "mixed" (axle pin); None for a bare point
    shaft: bool  # a pin or axle itself rather than a hole
    span: tuple[float, float]  # along the axis
    faces: tuple[bool, bool]  # whether the low / high end of the span is a real face; False: depth assumed

    def moved(self, rot: Matrix, pos: Vec) -> Joint:
        """The joint in the frame where its part is placed with `rot` at `pos`."""
        column = [rot[r][self.axis] for r in range(3)]
        axis = next((r for r in range(3) if abs(abs(column[r]) - 1) < 1e-6), None)
        if axis is None:
            raise Refusal(f"joint {self.index} of {self.part} is not along an axis of its frame")
        centre = _clean(apply(rot, pos, self.centre))
        sign = 1 if column[axis] > 0 else -1
        lo, hi = (centre[axis] + sign * (end - self.centre[self.axis]) for end in self.span)
        faces = self.faces if sign > 0 else self.faces[::-1]
        return replace(self, centre=centre, axis=axis, span=(min(lo, hi), max(lo, hi)), faces=faces)

    def describe(self) -> str:
        what = f"{self.kind} {'shaft' if self.shaft else 'hole'}" if self.kind else "point"
        a = "XYZ"[self.axis]
        text = f"{what} along {a} at ({', '.join(num(v) for v in self.centre)}), {a} {num(self.span[0])}..{num(self.span[1])}"
        if not all(self.faces):
            end = self.span[0] if self.faces[0] else self.span[1]
            text += f" (one face at {num(end)}, depth {MODULE} assumed)"
        return text


@dataclass(frozen=True)
class Placement:
    rotation: str
    matrix: Matrix
    position: Vec
    span: tuple[float, float]  # the placed joint's span along the target's axis


def joints(shapes: Shapes, name: str) -> tuple[Joint, ...]:
    """The part's joints in its own frame: the shaft of a pin or axle, else its axis-aligned holes in the order of
    `ldraw_measure.py holes` (axis, then position). Index is the position in that order."""
    part = name.lower().removesuffix(".dat")
    if part in AXLES or (part in CONNECTORS and part not in BUSHES):
        lo, hi = shapes.box(name)
        kind = "mixed" if part in MIXED else "axle" if part in AXLES else "pin"
        mid, half = (lo[0] + hi[0]) / 2, (hi[0] - lo[0]) / 2
        if part in AXLES:
            half = round(half / 10) * 10  # axle ends are chamfered half an LDU short of the axle's length
        return (Joint(part, 0, (mid, 0.0, 0.0), 0, kind, True, (mid - half, mid + half), (True, True)),)
    lines: dict[tuple, list[tuple[float, float, int, str]]] = {}
    for base, rot, at in _hole_primitives(shapes, name, IDENTITY, (0.0, 0.0, 0.0)):
        column = [rot[r][1] for r in range(3)]
        axis = max(range(3), key=lambda r: abs(column[r]))
        if abs(column[axis]) < 1e-6 or any(abs(column[r]) > 1e-6 for r in range(3) if r != axis):
            continue  # a hole at an angle to the part's axes
        pts = shapes.points(base + ".dat")
        depth = (min(p[1] for p in pts), max(p[1] for p in pts)) if pts else (0.0, 0.0)
        ends = sorted(at[axis] + column[axis] * y for y in depth)
        key = (axis, *(round(at[r], 1) for r in range(3) if r != axis))
        kind = "axle" if base.startswith(AXLE_HOLES) else "pin"
        lines.setdefault(key, []).append((ends[0], ends[1], 1 if column[axis] > 0 else -1, kind))
    found = []
    for (axis, pj, pk), segs in lines.items():
        groups: list[list[tuple[float, float, int, str]]] = []
        for seg in sorted(segs):
            if groups and seg[0] - max(s[1] for s in groups[-1]) <= JOIN_GAP:
                groups[-1].append(seg)
            else:
                groups.append([seg])
        for group in groups:
            lo, hi = min(s[0] for s in group), max(s[1] for s in group)
            faces = (True, True)
            if hi - lo < 4:  # one face ring: the hole runs a module into the part from it
                if group[0][2] > 0:
                    hi, faces = lo + MODULE, (True, False)
                else:
                    lo, faces = hi - MODULE, (False, True)
            kind = "axle" if any(s[3] == "axle" for s in group) else "pin"
            centre = [pj, pk]
            centre.insert(axis, (lo + hi) / 2)
            found.append(((axis, tuple(centre)), kind, (lo, hi), faces))
    found.sort(key=lambda f: f[0])
    return tuple(Joint(part, i, _clean(c), axis, kind, False, (_clean1(lo), _clean1(hi)), faces)
                 for i, ((axis, c), kind, (lo, hi), faces) in enumerate(found))


def _hole_primitives(shapes: Shapes, name: str, m: Matrix, t: Vec):
    """(primitive base name, matrix, position) of every hole primitive in the part, in its own frame."""
    path = shapes.find(name)
    if path is None:
        return
    for pos, n, child in refs(path.read_text(encoding="utf-8", errors="replace")):
        world, at = compose(m, n), apply(m, t, pos)
        base = child.replace("\\", "/").lower().rsplit("/", 1)[-1].removesuffix(".dat")
        if base.startswith(PIN_HOLES + AXLE_HOLES):
            yield base, world, at
        elif not base.startswith("npeghol"):
            yield from _hole_primitives(shapes, child, world, at)


def join_note(new: Joint, target: Joint) -> str | None:
    """Raises Refusal when the two joints cannot share a line; otherwise a note on how they join, if any."""
    if target.kind is None:
        return None
    if new.shaft and target.shaft:
        return _refuse(f"{new.part} and {target.part} are both pins or axles: a shaft goes into a hole")
    if new.shaft or target.shaft:
        shaft, hole = (new, target) if new.shaft else (target, new)
        if shaft.kind == "pin" and hole.kind == "axle":
            return _refuse(f"joint {hole.index} of {hole.part} is an axle hole: a pin does not fit, it needs an axle")
        if shaft.kind == "axle" and hole.kind == "pin":
            return f"{shaft.part} turns freely in the round hole of {hole.part}"
        if shaft.kind == "mixed":
            return f"only the axle end of {shaft.part} fits an axle hole, only its pin end holds in a pin hole"
        return None
    if new.kind != target.kind:
        return "an axle hole and a round hole: only an axle goes through both"
    return None


def _refuse(reason: str) -> str:
    raise Refusal(reason)


def place(joint: Joint, target: Joint, *, along: float = 0.0, flush: int = 0, face: int = 0,
          rotation: str | None = None) -> tuple[list[Placement], list[str]]:
    """Placements of `joint`'s part that put the joint on `target`'s line, one per table rotation that turns the
    joint's axis onto the target's, and why the other aligning rotations were left out.

    Along the line the joint's centre goes `along` past the target's centre; with `face` +1/-1 it goes to the
    target's high/low end instead, and with `flush` +1/-1 the joint's span starts where the target's ends, on that
    side. A flush end must be a real face on both joints. `rotation` keeps only that table entry.
    """
    if rotation is not None and rotation not in ROTATIONS:
        raise Refusal(f"no rotation {rotation!r} in the ldraw-spike tables: {', '.join(ROTATIONS)}")
    a = target.axis
    out, skipped = [], []
    for name, rot in ROTATIONS.items():
        if rotation is not None and name != rotation:
            continue
        column = [rot[r][joint.axis] for r in range(3)]
        if abs(column[a]) != 1:
            if rotation is not None:
                raise Refusal(f"{name} turns local {'XYZ'[joint.axis]} of {joint.part} onto "
                              f"{'XYZ'[[abs(c) for c in column].index(1)]}, not {'XYZ'[a]}")
            continue
        placed = joint.moved(rot, (0.0, 0.0, 0.0))  # spans relative to the part's origin
        half = (placed.span[1] - placed.span[0]) / 2
        if flush:
            ours, theirs = (0, 1) if flush > 0 else (1, 0)
            if not (placed.faces[ours] and target.faces[theirs]):
                which = joint if not placed.faces[ours] else target
                skipped.append(f"{name}: the touching end of joint {which.index} of {which.part or 'the target'} "
                               f"is inside the part (depth assumed)")
                continue
            mid = target.span[1] + half if flush > 0 else target.span[0] - half
        elif face:
            mid = target.span[1] if face > 0 else target.span[0]
        else:
            mid = target.centre[a] + along
        goal = list(target.centre)
        goal[a] = mid
        position = _clean([goal[r] - placed.centre[r] for r in range(3)])
        out.append(Placement(name, rot, position, (_clean1(mid - half), _clean1(mid + half))))
    if not out and rotation is not None:
        raise Refusal(skipped[0])
    if not out and not skipped:
        raise Refusal(f"no table rotation turns local {'XYZ'[joint.axis]} of {joint.part} onto {'XYZ'[a]}")
    return out, skipped


def num(v: float) -> str:
    r = round(v, 3)
    if r == int(r):
        return str(int(r))
    return f"{r:.3f}".rstrip("0")


def type1(color: str, p: Placement, name: str) -> str:
    values = [*p.position, *(v for row in p.matrix for v in row)]
    return f"1 {color} {' '.join(num(v) for v in values)} {name}"


def _clean1(v: float) -> float:
    r = round(v, 6)
    return 0.0 if r == 0 else r


def _clean(v) -> Vec:
    return _clean1(v[0]), _clean1(v[1]), _clean1(v[2])
