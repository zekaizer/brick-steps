"""Where a part goes so that one of its joints lies on another's line: joints from hole primitives, turns from the
ldraw-spike rotation tables.

A joint is a hole (read from the part's hole primitives) or the shaft of a pin or axle (its local X). Coordinates
are those of the frame the joint is given in: the part's own frame from `joints`, a submodel's after `Joint.moved`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from lego_creator.geometry import AXLES, BUSHES, CONNECTORS, Matrix, Shapes, Vec, apply

# Hole primitives (geometry.HOLES) that take an axle; `npeghol*` is the surface between holes, not a hole.
AXLE_HOLES = ("axlehol", "axl2hol", "axl3hol")
# Axle pins: one end a pin, the other an axle.
MIXED = frozenset({"3749", "43093", "11214", "18651"})
MODULE = 20  # depth assumed for a hole drawn with a face ring at one end only
GRID = 10  # half a module: where a part's origin usually sits along a joint's axis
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
    "beam along X, holes along Z, turned over": ((0, 0, -1), (1, 0, 0), (0, -1, 0)),
    "upside down, a quarter turn": ((0, 0, 1), (0, -1, 0), (1, 0, 0)),
    "frame on edge": ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
    "T or L beam on edge": ((0, -1, 0), (0, 0, -1), (1, 0, 0)),
    "curved panel as a leading edge": ((0, 0, -1), (-1, 0, 0), (0, 1, 0)),
    "beam 4 down 3 back": ((0, -1, 0), (0.6, 0, 0.8), (-0.8, 0, 0.6)),
    "beam 3 down 4 forward": ((0, -1, 0), (-0.8, 0, 0.6), (-0.6, 0, -0.8)),
    "L beam down, arm forward": ((0, -1, 0), (0, 0, 1), (-1, 0, 0)),
}


class Refusal(ValueError):
    """A placement that the joint data rules out; the message says why."""


@dataclass(frozen=True)
class Joint:
    part: str
    index: int
    centre: Vec  # the along-axis reference: mid-span, or half a module in from the opening of a hole open at one end
    axis: int  # 0, 1 or 2: the frame axis the joint runs along
    kind: str | None  # "pin", "axle" or "mixed" (axle pin); None for a bare point
    shaft: bool  # a pin or axle itself rather than a hole
    span: tuple[float, float]  # along the axis
    faces: tuple[bool, bool]  # whether the low / high end of the span is an opening; False: it ends inside the part
    assumed: bool = False  # drawn as a face ring only: its depth is taken as one module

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
            text += f" (open at {num(end)} only{f', depth {MODULE} assumed' if self.assumed else ''})"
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
    lines: dict[tuple, list[tuple[float, float, bool, bool, str]]] = {}
    for base, rot, at in shapes.hole_marks(name):
        if base.startswith("npeghol"):
            continue
        column = [rot[r][1] for r in range(3)]
        axis = max(range(3), key=lambda r: abs(column[r]))
        if any(abs(column[r]) > 1e-6 for r in range(3) if r != axis):
            continue  # a hole at an angle to the part's axes
        y0, y1, open0, open1 = _primitive_ends(shapes, base)
        a, b = at[axis] + column[axis] * y0, at[axis] + column[axis] * y1
        if abs(b - a) < 4:  # a ring by itself opens at its low end: its local +Y points into the hole
            open0, open1 = True, False
        seg = (a, b, open0, open1) if a <= b else (b, a, open1, open0)
        key = (axis, *(round(at[r], 1) for r in range(3) if r != axis))
        lines.setdefault(key, []).append((*seg, "axle" if base.startswith(AXLE_HOLES) else "pin"))
    found = []
    for (axis, pj, pk), segs in lines.items():
        groups: list[list[tuple[float, float, bool, bool, str]]] = []
        for seg in sorted(segs):
            if groups and seg[0] - max(s[1] for s in groups[-1]) <= JOIN_GAP:
                groups[-1].append(seg)
            else:
                groups.append([seg])
        for group in groups:
            first, last = min(group), max(group, key=lambda s: s[1])
            lo, hi, faces, assumed = first[0], last[1], (first[2], last[3]), False
            if hi - lo < 4:  # a face ring only: the hole runs a module into the part from it
                assumed = True
                if faces[0]:
                    hi, faces = lo + MODULE, (True, False)
                else:
                    lo, faces = hi - MODULE, (False, True)
            kind = "axle" if any(s[4] == "axle" for s in group) else "pin"
            centre = [pj, pk]
            # Open at one end: the reference is where the middle of a module seated flush at the opening sits.
            seat = lo + MODULE / 2 if faces == (True, False) else hi - MODULE / 2 if faces == (False, True) else None
            centre.insert(axis, (lo + hi) / 2 if seat is None else seat)
            found.append(((axis, tuple(centre)), kind, (lo, hi), faces, assumed))
    found.sort(key=lambda f: f[0])
    return tuple(Joint(part, i, _clean(c), axis, kind, False, (_clean1(lo), _clean1(hi)), faces, assumed)
                 for i, ((axis, c), kind, (lo, hi), faces, assumed) in enumerate(found))


def _primitive_ends(shapes: Shapes, base: str) -> tuple[float, float, bool, bool]:
    """(low, high, low end open, high end open) of a hole primitive along its local Y.

    An end is open where the primitive draws an entrance ring (peghole) inside it; a primitive without rings is
    open at both ends.
    """
    pts = shapes.points(base)
    y0, y1 = (min(p[1] for p in pts), max(p[1] for p in pts)) if pts else (0.0, 0.0)
    rings = [at[1] for b, _, at in shapes.hole_marks(base) if b.startswith("peghole")]
    if not rings:
        return y0, y1, True, True
    return y0, y1, any(abs(r - y0) <= 2.5 for r in rings), any(abs(r - y1) <= 2.5 for r in rings)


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
        c = placed.centre[a]
        rel = (placed.span[0] - c, placed.span[1] - c)  # the joint's span around its reference
        if flush:
            ours, theirs = (0, 1) if flush > 0 else (1, 0)
            if not (placed.faces[ours] and target.faces[theirs]):
                which = joint if not placed.faces[ours] else target
                skipped.append(f"{name}: the touching end of joint {which.index} of {which.part or 'the target'} "
                               f"is inside the part{f' (depth {MODULE} assumed)' if which.assumed else ''}")
                continue
            mid = target.span[1] - rel[0] if flush > 0 else target.span[0] - rel[1]
        elif face:
            mid = target.span[1] if face > 0 else target.span[0]
        else:
            mid = target.centre[a] + along
        goal = list(target.centre)
        goal[a] = mid
        position = _clean([goal[r] - placed.centre[r] for r in range(3)])
        out.append(Placement(name, rot, position, (_clean1(mid + rel[0]), _clean1(mid + rel[1]))))
    if not out and rotation is not None:
        raise Refusal(skipped[0])
    if not out and not skipped:
        raise Refusal(f"no table rotation turns local {'XYZ'[joint.axis]} of {joint.part} onto {'XYZ'[a]}")
    return out, skipped


def off_grid(p: Placement, axis: int) -> str | None:
    """Why the placement's position along `axis` is off the 10 LDU grid, if it is."""
    v = p.position[axis]
    off = abs(v - round(v / GRID) * GRID)
    if off < 1e-6:
        return None
    return f"{p.rotation}: {'XYZ'[axis]} {num(v)} is {num(off)} LDU off the {GRID} LDU grid along the joint's axis"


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
