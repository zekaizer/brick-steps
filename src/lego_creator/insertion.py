"""How each reference of a submodel arrives in the 3D step view: the side of its place it starts on, how far it
travels and in which wave of its step it moves.

Worked out per submodel in the submodel's own axes, with only that submodel's earlier references in place; a
sub-assembly reference moves as one unit. A pin or axle goes in along its own axis from the side it sticks out
on, and whatever goes onto pins or axles slides along them from their free tips (joint). Tread links and bands
go on from above whatever they join (flexible). Anything else takes the first clear side, from above first (free), and drops from
above when every side is blocked (fallback). `0 !LC INSERT FROM <side>` right above a reference overrides the
guess. Paths are checked with rays against earlier parts, so a direction is a guess to review, not proof.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from .geometry import (
    FLEXIBLE,
    PIN_LIKE,
    RIDGES,
    STOP_AT_PLUS_X,
    Matrix,
    Shapes,
    Solid,
    Vec,
    apply,
    compose,
    first_blocker,
)
from .ldraw import Document, PartRef, Submodel, part_id
from .raster import sweep
from .report import Issue

MARGIN = 20.0  # LDU a part starts beyond the last thing it has to clear
MIN_TRAVEL = 40.0
PIN_RADIUS = 8.0  # faces with a vertex this close to a pin's line hold the pin; hole walls are at 6
FACE_SAMPLES = ((0.0, 0.0), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7))  # of a box face's half sizes

Rule = Literal["override", "joint", "flexible", "free", "fallback"]
Box = tuple[Vec, Vec]

PIN_LIP = 30.0  # square LDU; the split end of a pin meets the edge of its own hole over up to 22, a ridge over 78
RECESS = 4.0  # LDU a ridge may lie within the edge of a hole: the ridge is up to 4 long and a hole's recess 2 deep


@dataclass(frozen=True)
class Side:
    """A side of a reference's place, in its submodel's axes. The part starts there and moves in."""

    axis: int
    sign: int

    @property
    def vector(self) -> tuple[int, int, int]:
        v = [0, 0, 0]
        v[self.axis] = self.sign
        return (v[0], v[1], v[2])

    @property
    def name(self) -> str:
        return ("+" if self.sign > 0 else "-") + "XYZ"[self.axis]

    @staticmethod
    def parse(token: str) -> Side | None:
        """'+X' .. '-Z'; None for anything else."""
        if len(token) != 2 or token[0] not in "+-" or token[1] not in "XYZ":
            return None
        return Side("XYZ".index(token[1]), 1 if token[0] == "+" else -1)


FROM_ABOVE = Side(1, -1)  # LDraw -Y is up
FROM_BELOW = Side(1, 1)
# Free parts try these after FROM_ABOVE, sorted by how far they point away from what is built; ties keep this order.
HORIZONTAL = (Side(2, -1), Side(0, -1), Side(0, 1), Side(2, 1))


@dataclass(frozen=True)
class Insertion:
    """How one reference arrives, in its submodel's axes."""

    side: Side
    travel: float  # LDU from where the part starts to its place
    wave: int  # 0 moves first; a part moves one wave after the latest new part of its step it goes into or onto
    order: int  # position in its step's sequence, 0-based
    rule: Rule
    partners: tuple[int, ...]  # reference indices of the parts it goes into or onto
    blocked_by: int | None  # reference index of an earlier part in its path; None when the path is clear
    box: Box  # where it ends up
    note: str = ""  # a tie-break, or what is in the way of the side it did not take


def insertions(doc: Document, shapes: Shapes) -> dict[str, tuple[Insertion, ...]]:
    """One Insertion per reference of every submodel, index i for sub.refs[i]. A malformed `0 !LC INSERT` is
    ignored here; check_insertions() reports it."""
    out: dict[str, tuple[Insertion, ...]] = {}
    for sub in doc.models.values():
        overrides = {i: o.side for i, o in _overrides(sub)[0].items()}
        build = _Build(doc, sub, shapes)
        planned: dict[int, Insertion] = {}
        for step in sorted({ref.step for ref in sub.refs}):
            planned |= build.plan_step(step, overrides)
        out[sub.name] = tuple(planned[i] for i in range(len(sub.refs)))
    return out


def check_insertions(doc: Document, shapes: Shapes) -> list[Issue]:
    """`0 !LC INSERT` lines. Errors: malformed, dangling (no reference follows in its step), a second one for the
    same reference. Warnings: the path from the given side runs into an earlier part (rays, so a place to look,
    like turn-interference), or the 3D view brings the part in from that side anyway.

    Plans only the steps that hold an override.
    """
    issues: list[Issue] = []
    for sub in doc.models.values():
        overrides, problems = _overrides(sub)
        issues += problems
        if not overrides:
            continue
        build = _Build(doc, sub, shapes)
        sides = {i: o.side for i, o in overrides.items()}
        for step in sorted({sub.refs[i].step for i in overrides}):
            planned = build.plan_step(step, sides)
            inferred = build.plan_step(step, {})
            for i, o in overrides.items():
                ref = sub.refs[i]
                if ref.step != step:
                    continue
                a = planned[i]
                if a.blocked_by is not None:
                    why = a.note or f"runs into {build.label(a.blocked_by)} within {a.travel:.0f} LDU"
                    issues.append(Issue("warning", "insert-blocked",
                                        f"{sub.name} line {ref.line} ({part_id(ref.name)}): from {o.side.name} {why}"))
                if inferred[i].side == o.side:
                    issues.append(Issue("warning", "insert-unneeded", f"{sub.name} line {o.line}: the 3D view already "
                                                                      f"brings {part_id(ref.name)} (line {ref.line}) "
                                                                      f"in from {o.side.name}"))
    return issues


def moves(arrivals: Sequence[Insertion]) -> list[dict]:
    """What the 3D view needs for the new references of one step, in the same order.

    `from` is the side as a unit vector, `travel` and `wave` are ints.
    """
    return [{"from": list(a.side.vector), "travel": round(a.travel), "wave": a.wave} for a in arrivals]


@dataclass(frozen=True)
class _Override:
    side: Side
    line: int  # of the 0 !LC INSERT line


def _overrides(sub: Submodel) -> tuple[dict[int, _Override], list[Issue]]:
    """Reference index -> override for every well-formed `0 !LC INSERT FROM <side>`, and the problems.

    The line belongs to the next reference of its step; comments and other metas may stand between.
    """
    found: dict[int, _Override] = {}
    issues: list[Issue] = []
    usage = "expected '0 !LC INSERT FROM <+X|-X|+Y|-Y|+Z|-Z>'"
    for meta in sub.metas:
        tokens = meta.tokens
        if tokens[:2] != ("!LC", "INSERT"):
            continue
        side = Side.parse(tokens[3]) if len(tokens) == 4 and tokens[2] == "FROM" else None
        if side is None:
            issues.append(Issue("error", "insert-malformed",
                                f"{sub.name} line {meta.line}: {usage}, got '0 {' '.join(tokens)}'"))
        elif meta.next_ref >= len(sub.refs) or sub.refs[meta.next_ref].step != meta.step:
            issues.append(Issue("error", "insert-dangling",
                                f"{sub.name} line {meta.line}: no reference follows in the same step"))
        elif meta.next_ref in found:
            issues.append(Issue("error", "insert-twice", f"{sub.name} line {meta.line}: a second 0 !LC INSERT "
                                                         f"for the reference on line {sub.refs[meta.next_ref].line}"))
        else:
            found[meta.next_ref] = _Override(side, meta.line)
    return found, issues


def _others(i: int) -> tuple[int, int]:
    j, k = [x for x in range(3) if x != i]
    return j, k


def _centre(box: Box) -> Vec:
    lo, hi = box
    return ((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2)


def _rows(m: tuple[float, ...]) -> Matrix:
    return ((m[0], m[1], m[2]), (m[3], m[4], m[5]), (m[6], m[7], m[8]))


def _hull(boxes: Sequence[tuple[Sequence[float], Sequence[float]]]) -> Box:
    return ((min(b[0][0] for b in boxes), min(b[0][1] for b in boxes), min(b[0][2] for b in boxes)),
            (max(b[1][0] for b in boxes), max(b[1][1] for b in boxes), max(b[1][2] for b in boxes)))


def _clip(spans: Sequence[tuple[float, float]], lo: float, hi: float) -> list[tuple[float, float]]:
    return [(max(a, lo), min(b, hi)) for a, b in spans if min(b, hi) - max(a, lo) > 1]


def _near(box: tuple[Sequence[float], Sequence[float]], i: int, pj: float, pk: float, s0: float, s1: float) -> bool:
    """The box reaches the line along axis i through (pj, pk) within PIN_RADIUS, between s0 and s1."""
    lo, hi = box
    j, k = _others(i)
    return (lo[j] - PIN_RADIUS <= pj <= hi[j] + PIN_RADIUS and lo[k] - PIN_RADIUS <= pk <= hi[k] + PIN_RADIUS
            and hi[i] >= s0 and lo[i] <= s1)


@dataclass(eq=False)
class _Unit:
    """One reference as a rigid body: a part, or a whole sub-assembly in this submodel's axes."""

    index: int
    ref: PartRef
    solids: tuple[Solid, ...]

    @cached_property
    def box(self) -> Box:
        boxes = [s.box for s in self.solids if s.shaped]
        return _hull(boxes) if boxes else (self.ref.pos, self.ref.pos)

    @cached_property
    def pin_lines(self) -> list[tuple[int, float, float, float, float]]:
        """Of each of its pins and axles along an axis: the axis, where the line is across it, and its ends."""
        out = []
        for s in self.solids:
            if s.shaped and s.part in PIN_LIKE and (i := s.axis(0)) is not None:
                j, k = _others(i)
                out.append((i, s.pos[j], s.pos[k], *s.ends(i)))
        return out

    def extent(self, i: int) -> float:
        return self.box[1][i] - self.box[0][i]

    @property
    def is_pin(self) -> bool:
        return len(self.solids) == 1 and self.solids[0].part in PIN_LIKE

    @property
    def is_flexible(self) -> bool:
        return len(self.solids) == 1 and self.solids[0].part in FLEXIBLE


@dataclass(frozen=True)
class _Joint:
    """A pin or axle running through material, between the unit being placed (own) and a placed unit."""

    solid: int  # position of the own solid in its unit
    own: Solid
    other: Solid
    partner: int  # reference index of the placed unit
    axis: int
    line: tuple[float, float]  # the pin's line: its other two coordinates, ascending axis order
    own_span: tuple[float, float]
    partner_span: tuple[float, float]
    hole: tuple[float, float]  # what the pin goes through, within the pin's ends
    own_pin: bool  # the own solid is the pin; otherwise it slides onto the partner's pin


@dataclass(frozen=True)
class _Guess:
    unit: int
    side: Side
    rule: Rule
    travel: float
    partners: tuple[int, ...]
    blocked_by: int | None
    note: str = ""
    squeeze: "_Guess | None" = None  # of a blocked unit that has room to clear its pins, but not to start further out


def _flatten(doc: Document, ref: PartRef, index: int, shapes: Shapes) -> tuple[Solid, ...]:
    if ref.name not in doc.models:
        pid = part_id(ref.name)
        return (Solid(f"{pid}#{index}", pid, ref.name, _rows(ref.matrix), ref.pos, shapes),)
    out: list[Solid] = []

    def walk(name: str, rot: Matrix, pos: Vec, prefix: str) -> None:
        for k, r in enumerate(doc.models[name].refs):
            m, p = compose(rot, _rows(r.matrix)), apply(rot, pos, r.pos)
            if r.name in doc.models:
                walk(r.name, m, p, f"{prefix}{r.name}#{k}/")
            else:
                pid = part_id(r.name)
                out.append(Solid(f"{prefix}{pid}#{k}", pid, r.name, m, p, shapes))

    walk(ref.name, _rows(ref.matrix), ref.pos, f"{ref.name}#{index}/")
    return tuple(out)


def _pair_joints(a: _Unit, b: _Unit) -> list[_Joint]:
    """Joints of unit a with unit b, either one holding the pin. They do not depend on what else is placed."""
    out: list[_Joint] = []
    # A joint needs a pin of one unit near a part of the other, so near the box around all of its parts.
    if not any(_near(b.box, *line) for line in a.pin_lines) and not any(_near(a.box, *line) for line in b.pin_lines):
        return out
    for n, s in enumerate(a.solids):
        if not s.shaped:
            continue
        if s.part in PIN_LIKE:
            i = s.axis(0)
            if i is None:
                continue
            j, k = _others(i)
            s0, s1 = s.ends(i)
            for q in b.solids:
                if q.part in PIN_LIKE or not _near(q.box, i, s.pos[j], s.pos[k], s0, s1):
                    continue
                if covered := _clip(q.material(i, s.pos[j], s.pos[k], PIN_RADIUS), s0, s1):
                    hole = (min(c[0] for c in covered), max(c[1] for c in covered))
                    out.append(_Joint(n, s, q, b.index, i, (s.pos[j], s.pos[k]), (s0, s1), hole, hole, True))
        else:
            for q in b.solids:
                if q.part not in PIN_LIKE or not q.shaped or (i := q.axis(0)) is None:
                    continue
                j, k = _others(i)
                q0, q1 = q.ends(i)
                if not _near(s.box, i, q.pos[j], q.pos[k], q0, q1):
                    continue
                if covered := _clip(s.material(i, q.pos[j], q.pos[k], PIN_RADIUS), q0, q1):
                    hole = (min(c[0] for c in covered), max(c[1] for c in covered))
                    out.append(_Joint(n, s, q, b.index, i, (q.pos[j], q.pos[k]), (s.box[0][i], s.box[1][i]),
                                      (q0, q1), hole, False))
    return out


class _Build:
    """One submodel's references as units. Earlier means an earlier step of this submodel, or earlier in the
    sequence planned for the same step; parts of other submodels never count."""

    def __init__(self, doc: Document, sub: Submodel, shapes: Shapes) -> None:
        self.units = [_Unit(i, ref, _flatten(doc, ref, i, shapes)) for i, ref in enumerate(sub.refs)]
        self._owner = {id(s): u.index for u in self.units for s in u.solids}
        self._pairs: dict[tuple[int, int], list[_Joint]] = {}

    def label(self, index: int) -> str:
        ref = self.units[index].ref
        return f"{part_id(ref.name)} (line {ref.line})"

    def plan_step(self, step: int, overrides: Mapping[int, Side]) -> dict[int, Insertion]:
        """The step's references with sides, waves and travel. Depends on earlier steps as a set of parts only,
        so a step can be planned alone."""
        placed = [u for u in self.units if u.ref.step < step]
        fresh = [u for u in self.units if u.ref.step == step]
        order = self._repair(self._sequence(fresh, placed, overrides), placed, overrides)
        tight = {g.unit for g in order if g.squeeze is not None}  # keep their travel, whatever the rest of the wave has
        order = [g.squeeze or g for g in order]
        wave: dict[int, int] = {}
        for n, g in enumerate(order):
            # Not before a part whose way in it would close: with it when they slide on as a train, else after it.
            shut_in = (wave[u.unit] + (u.side != g.side) for u in order[:n] if self._shuts_in(g, u))
            wave[g.unit] = max((*(wave[p] + 1 for p in g.partners if p in wave), *shut_in), default=0)
        # One wave coming from one side travels as far as its furthest part, so a train slides on together.
        longest: dict[tuple[int, Side], float] = {}
        for g in order:
            key = (wave[g.unit], g.side)
            longest[key] = max(longest.get(key, 0.0), g.travel)
        return {g.unit: Insertion(g.side, g.travel if g.unit in tight else longest[(wave[g.unit], g.side)],
                                  wave[g.unit], n, g.rule, g.partners, g.blocked_by, self.units[g.unit].box, g.note)
                for n, g in enumerate(order)}

    def _sequence(self, fresh: Sequence[_Unit], placed: Sequence[_Unit],
                  overrides: Mapping[int, Side]) -> list[_Guess]:
        """Each round puts in the unit that ranks first against what is in place by then."""
        placed = list(placed)
        remaining = list(fresh)
        order: list[_Guess] = []
        while remaining:
            guesses = {u.index: self._guess(u, placed, overrides.get(u.index)) for u in remaining}
            pick = min(remaining, key=lambda u: _rank(u, guesses[u.index]))
            order.append(guesses[pick.index])
            placed.append(pick)
            remaining.remove(pick)
        return order

    def _replay(self, sequence: Sequence[int], placed: Sequence[_Unit],
                overrides: Mapping[int, Side]) -> list[_Guess]:
        placed = list(placed)
        out = []
        for index in sequence:
            out.append(self._guess(self.units[index], placed, overrides.get(index)))
            placed.append(self.units[index])
        return out

    def _repair(self, order: list[_Guess], placed: Sequence[_Unit], overrides: Mapping[int, Side]) -> list[_Guess]:
        """Moves a blocked unit to the nearest earlier place in the step that leaves fewer units blocked: a bush shut
        in between two parts goes on before the axle that runs through it."""
        for _ in range(len(order)):
            stuck = [g for g in order if g.blocked_by is not None]
            sequence = [g.unit for g in order]
            for g in stuck:
                for to in reversed(range(sequence.index(g.unit))):
                    trial = [u for u in sequence if u != g.unit]
                    trial.insert(to, g.unit)
                    replayed = self._replay(trial, placed, overrides)
                    if sum(r.blocked_by is not None for r in replayed) < len(stuck):
                        break
                else:
                    continue
                order = replayed
                break
            else:
                return order
        return order

    def _shuts_in(self, later: _Guess, earlier: _Guess) -> bool:
        unit, other = self.units[earlier.unit], self.units[later.unit]
        if earlier.blocked_by is not None or unit.is_flexible:
            return False
        lo, hi = list(unit.box[0]), list(unit.box[1])
        i, d = earlier.side.axis, earlier.side.sign
        lo[i], hi[i] = (lo[i], hi[i] + earlier.travel) if d > 0 else (lo[i] - earlier.travel, hi[i])
        if not all(other.box[0][a] < hi[a] and other.box[1][a] > lo[a] for a in range(3)):
            return False
        joints = [jt for jt in self._joints(unit, [other]) if jt.axis == i]
        return _in_the_way(unit, other.solids, earlier.side, earlier.travel, joints, set()) is not None

    def _joints(self, unit: _Unit, placed: Sequence[_Unit]) -> list[_Joint]:
        out: list[_Joint] = []
        for p in placed:
            key = (unit.index, p.index)
            if key not in self._pairs:
                self._pairs[key] = _pair_joints(unit, p)
            out += self._pairs[key]
        out.sort(key=lambda jt: jt.solid)
        return out

    def _guess(self, unit: _Unit, placed: Sequence[_Unit], override: Side | None) -> _Guess:
        solids = [s for p in placed for s in p.solids]
        joints = self._joints(unit, placed)
        pins = [s for s in solids if s.part in PIN_LIKE]
        skip = set()
        for jt in joints:
            if not jt.own_pin:
                j, k = _others(jt.axis)
                skip |= {p.label for p in pins if p.axis(0) == jt.axis and abs(p.pos[j] - jt.line[0]) < 1
                         and abs(p.pos[k] - jt.line[1]) < 1}
        built = _centre(_hull([p.box for p in placed]) if placed else unit.box)

        if override is not None:
            on_axis = [jt for jt in joints if jt.axis == override.axis]
            across = [jt for jt in joints if jt.axis != override.axis]
            partners = tuple(sorted({jt.partner for jt in on_axis}))
            travel = _joint_travel(on_axis) if on_axis else max(MIN_TRAVEL, unit.extent(override.axis) + MARGIN)
            if across:
                return _Guess(unit.index, override, "override", travel, partners, across[0].partner,
                              f"held along {'XYZ'[across[0].axis]} by {self.label(across[0].partner)}")
            hit = _in_the_way(unit, solids, override, travel, joints, skip)
            return _Guess(unit.index, override, "override", travel, partners, self._owner_of(hit))

        # Before joints: a band stretched over pins is not pushed along them, and nothing stops it.
        if unit.is_flexible:
            return _Guess(unit.index, FROM_ABOVE, "flexible", max(MIN_TRAVEL, unit.extent(1) + MARGIN), (), None)

        if joints:
            counted: set[tuple[int, int]] = set()
            axes: Counter[int] = Counter()
            for jt in joints:
                key = (jt.solid, -1 if jt.own_pin else id(jt.other))
                if key not in counted:
                    counted.add(key)
                    axes[jt.axis] += 1
            i = axes.most_common(1)[0][0]
            on_axis = [jt for jt in joints if jt.axis == i]
            own = (min(jt.own_span[0] for jt in on_axis), max(jt.own_span[1] for jt in on_axis))
            held = (min(jt.partner_span[0] for jt in on_axis), max(jt.partner_span[1] for jt in on_axis))
            # A pin is pushed from the side it sticks out on; a part going onto pins sits at their free tips.
            beyond = (own[0] + own[1]) / 2 - (held[0] + held[1]) / 2
            note = ""
            if abs(beyond) <= 1:
                beyond = _centre(unit.box)[i] - built[i]
                note = "tie: away from what is built" if abs(beyond) > 1 else f"tie: from -{'XYZ'[i]}"
            first = Side(i, 1 if beyond > 1 else -1)
            only = unit.solids[0] if unit.is_pin and unit.solids[0].part in STOP_AT_PLUS_X else None
            if only is not None:  # its stop passes no round hole, so it comes in from the stop's side or not at all
                first, note = Side(i, 1 if only.rot[i][0] > 0 else -1), "its stop stays outside"
            partners = tuple(sorted({jt.partner for jt in on_axis}))
            travel = _joint_travel(on_axis)
            hit = _in_the_way(unit, solids, first, travel, joints, skip)
            if hit is None:
                return _Guess(unit.index, first, "joint", travel, partners, None, note)
            second = Side(i, -first.sign)
            if only is None and _in_the_way(unit, solids, second, travel, joints, skip) is None:
                return _Guess(unit.index, second, "joint", travel, partners, None,
                              f"{first.name} runs into {self.label(self._owner[id(hit)])}")
            squeeze = None
            for side in (first,) if only is not None else (first, second):
                clear = _clearing_travel(on_axis, side.sign)
                if _in_the_way(unit, solids, side, clear, joints, skip) is None and _clears(unit, solids, side, clear):
                    squeeze = _Guess(unit.index, side, "joint", clear, partners, None,
                                     f"little room: {self.label(self._owner[id(hit)])}")
                    break
            return _Guess(unit.index, first, "joint", travel, partners, self._owner_of(hit), note, squeeze)

        centre = _centre(unit.box)
        outward = sorted(HORIZONTAL, key=lambda s: -(centre[s.axis] - built[s.axis]) * s.sign)
        above: Solid | None = None
        for side in (FROM_ABOVE, *outward, FROM_BELOW):
            travel = max(MIN_TRAVEL, unit.extent(side.axis) + MARGIN)
            hit = _in_the_way(unit, solids, side, travel, (), set())
            if hit is None:
                note = "" if above is None else f"from above runs into {self.label(self._owner[id(above)])}"
                return _Guess(unit.index, side, "free", travel, (), None, note)
            above = above or hit
        return _Guess(unit.index, FROM_ABOVE, "fallback", max(MIN_TRAVEL, unit.extent(1) + MARGIN), (),
                      self._owner_of(above), "every side is blocked")

    def _owner_of(self, solid: Solid | None) -> int | None:
        return None if solid is None else self._owner[id(solid)]


def _joint_travel(joints: Sequence[_Joint]) -> float:
    lo = min(min(jt.own_span[0], jt.partner_span[0]) for jt in joints)
    hi = max(max(jt.own_span[1], jt.partner_span[1]) for jt in joints)
    return max(MIN_TRAVEL, hi - lo + MARGIN)


def _clearing_travel(joints: Sequence[_Joint], d: int) -> float:
    """How far the own unit has to leave in direction d until no pin is in its hole any more."""
    own = [jt.own_span if jt.own_pin else jt.hole for jt in joints]
    held = [jt.hole if jt.own_pin else jt.partner_span for jt in joints]
    return max(h[1] - o[0] if d > 0 else o[1] - h[0] for o, h in zip(own, held))


def _clears(unit: _Unit, solids: Sequence[Solid], side: Side, travel: float) -> bool:
    """Whether no face stands in the way for `travel`, measured over the whole part. Slower than the rays."""
    i = side.axis
    lo, hi = list(unit.box[0]), list(unit.box[1])
    lo[i], hi[i] = (lo[i], hi[i] + travel) if side.sign > 0 else (lo[i] - travel, hi[i])
    near = [s for s in solids if s.shaped and all(s.box[0][a] < hi[a] and s.box[1][a] > lo[a] for a in range(3))]
    return not any(c.area > PIN_LIP and c.travel < travel - 1
                   for c in sweep([s for s in unit.solids if s.shaped], near, i, side.sign))


def _rank(unit: _Unit, g: _Guess) -> tuple[int, float, int]:
    """Pins into what holds them first, then what goes onto them, then clear drops from the bottom up."""
    clear = g.blocked_by is None
    if clear and g.partners:
        rank = 0 if unit.is_pin else 1
    elif clear and g.side == FROM_ABOVE and g.rule != "joint":
        rank = 2
    elif not unit.is_pin and g.rule != "joint":
        rank = 3
    elif not unit.is_pin:
        rank = 4
    else:
        rank = 5
    return (rank, -unit.box[1][1] if rank == 2 else 0.0, unit.index)


def _ridge_meets_a_hole(jt: _Joint, d: int) -> bool:
    """Whether the hole of this joint and the pin's ridge would pass each other when the own unit leaves in
    direction d along the pin."""
    pin = jt.own if jt.own_pin else jt.other
    if pin.part not in RIDGES:
        return False
    at = [pin.pos[jt.axis] + pin.rot[jt.axis][0] * x for x in RIDGES[pin.part]]
    # The unit's pin leaves past the far end of the hole; a hole that leaves goes past the pin's far end.
    return jt.hole[1] > min(at) + RECESS if (d > 0) == jt.own_pin else jt.hole[0] < max(at) - RECESS


def _threaded(solids: Sequence[Solid], jt: _Joint, d: int, travel: float) -> Solid | None:
    """First placed solid around the line of the pin or axle that the own unit slides on, as a bush is: a ray along
    that line passes through its hole."""
    i = jt.axis
    lo, hi = (jt.hole[1], jt.hole[1] + travel) if d > 0 else (jt.hole[0] - travel, jt.hole[0])
    return next((s for s in solids if s.shaped and s.part not in PIN_LIKE and _near(s.box, i, *jt.line, lo, hi)
                 and _clip(s.material(i, *jt.line, PIN_RADIUS), lo, hi)), None)


def _in_the_way(unit: _Unit, solids: Sequence[Solid], side: Side, travel: float, joints: Sequence[_Joint],
                skip: set[str]) -> Solid | None:
    """First placed solid in the way when the unit leaves its place towards `side` for `travel` LDU.

    A joint along another axis holds the unit. A pin's ridge goes through no hole, be it the unit's pin or the one it
    slides on. Rays run along the side's axis only: from the ends of its own pins, along the pins it slides on (those
    pins skipped), and from five points of the box face of each of its other parts.
    """
    i, d = side.axis, side.sign
    for jt in joints:
        if jt.axis != i:
            return jt.other
        if _ridge_meets_a_hole(jt, d):
            return jt.other
        if jt.own_pin:
            start = jt.own_span[1] if d > 0 else jt.own_span[0]
            hit = first_blocker(solids, i, *jt.line, start, d, reach=travel)
        else:
            start = jt.own.box[1][i] if d > 0 else jt.own.box[0][i]
            hit = (first_blocker(solids, i, *jt.line, start, d, reach=travel, skip=skip)
                   or _threaded(solids, jt, d, travel))
        if hit is not None:
            return hit
    j, k = _others(i)
    for s in unit.solids:
        if s.part in PIN_LIKE or not s.shaped:
            continue
        lo, hi = s.box
        start = hi[i] if d > 0 else lo[i]
        cj, ck = (lo[j] + hi[j]) / 2, (lo[k] + hi[k]) / 2
        hj, hk = (hi[j] - lo[j]) / 2, (hi[k] - lo[k]) / 2
        for a, b in FACE_SAMPLES:
            hit = first_blocker(solids, i, cj + a * hj, ck + b * hk, start, d, reach=travel, skip=skip)
            if hit is not None:
                return hit
    return None
