"""How the parts of a model are joined, how they can turn against each other, and how gears pass a motor's turn on.

Joints are found from hole geometry (`Shapes.holes`): a pin or axle whose line runs through a part's holes and
whose length reaches into that part's faces there. Parts turn as rigid groups: an axle in an axle hole, a tyre on
its rim, or two parts held on two or more different lines move together. Between two groups left on one line, the
joint is a hinge. Friction, flex, fingers and how firmly a part is pressed on are not known here.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from .geometry import (
    AXLES,
    CONNECTORS,
    FLEXIBLE,
    GEARS,
    IDENTITY,
    PIN_LIKE,
    PIN_SEGMENTS,
    TOOTHED,
    Matrix,
    Shapes,
    Solid,
    Vec,
    apply,
    compose,
)
from .ldraw import parse
from .motion import parse_turns
from .ports import DEVICES, parse_ports

PIN_FREE, PIN_FRICTION = "pin-free-rotating", "pin-friction"
AXLE_LOCKED, AXLE_ROUND, PIN_IN_AXLE = "axle-locked", "axle-in-round-hole", "pin-in-axle-hole"
FIT, TURNTABLE, MOTOR, STUD = "fit", "turntable", "motor-output", "stud"
LOCKED = frozenset({AXLE_LOCKED, FIT})
AXLE_HOLES = ("axlehol", "axl2hole", "axl3hol")
HUBS = frozenset({"45601", "45601c01"})
# Parts that sit on one another at the same origin: (part on, part under) -> joint and the local axis it turns about.
FITS = {("61254", "56903"): (FIT, 2), ("2815", "4185a"): (FIT, 2), ("18938", "18939"): (TURNTABLE, 1)}
# A motor's output turns about its local Y: the axle hole on that line and the pin holes around it on the boss
# (local y -50) turn with it; the boss face is at -Y.
OUTPUT_RADIUS, BOSS_BELOW = 21.0, -30.0
TOUCH = 2.0  # a pin or axle that reaches no further than this into a part only touches it
ON_LINE = 1.0  # how far a hole may be from a pin's line
MESH_TOLERANCE = 1.0  # LDU between gear centres and the book distance
Omega = tuple[Fraction, Vec]  # turns per motor turn, signed, about a unit direction


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _norm(a: Vec) -> float:
    return math.sqrt(_dot(a, a))


def _unit(a: Vec) -> Vec:
    n = _norm(a)
    return (a[0] / n, a[1] / n, a[2] / n)


def _column(m: Matrix, c: int) -> Vec:
    return (m[0][c], m[1][c], m[2][c])


@dataclass(frozen=True)
class Line:
    point: Vec
    direction: Vec  # unit

    def parallel(self, other: Line) -> bool:
        return _norm(_cross(self.direction, other.direction)) < 1e-3

    def distance(self, p: Vec) -> float:
        return _norm(_cross(_sub(p, self.point), self.direction))

    def same(self, other: Line) -> bool:
        return self.parallel(other) and self.distance(other.point) <= ON_LINE

    def __str__(self) -> str:
        d = self.direction
        i = max(range(3), key=lambda c: abs(d[c]))
        if abs(abs(d[i]) - 1) > 1e-6:
            return f"along ({d[0]:.2f} {d[1]:.2f} {d[2]:.2f}) through ({' '.join(f'{c:.0f}' for c in self.point)})"
        rest = " ".join(f"{'xyz'[c]} {self.point[c]:.0f}" for c in range(3) if c != i)
        return f"{'XYZ'[i]} at {rest}"


@dataclass(frozen=True)
class Turn:
    """A `0 !LC TURN` submodel instance in model coordinates."""

    instance: int
    axis: Line
    role: str


@dataclass
class Model:
    parts: dict[str, Solid]  # label -> placed part; labels as ldraw_measure.py prints them
    within: dict[str, tuple[int, ...]]  # label -> the submodel instances it sits in, outermost first
    instances: list[tuple[str, Matrix, Vec, str]]  # submodel, rotation, position, label prefix
    turns: list[Turn] = field(default_factory=list)
    ports: dict[str, str] = field(default_factory=dict)  # motor label -> port letter


@dataclass(frozen=True)
class Joint:
    """`a` goes into or onto `b` (a pin into a beam, a tyre on a rim), or `b` is the output of motor `a`."""

    a: str
    b: str
    kind: str
    line: Line | None  # what it turns about; None when it cannot turn
    length: float  # how far a pin or axle reaches into `b`


@dataclass
class Structure:
    joints: list[Joint]
    group: dict[str, int]  # node (part label, or "LABEL:output" for a motor's output) -> rigid group
    members: dict[int, list[str]]
    connector_only: set[int]  # groups of pins, axles and bushes alone, which join others rather than being joined
    hinges: dict[tuple[int, int], list[tuple[Line, tuple[Joint, ...]]]]  # two groups -> the joints between them
    skipped: list[tuple[str, str]]  # label, why it is not in the graph


def output(label: str) -> str:
    return f"{label}:output"


def is_motor(part: str) -> bool:
    return DEVICES.get(part, "").endswith("_motor")


def load(text: str, shapes: Shapes) -> Model:
    doc = parse(text)
    model = Model({}, {}, [])

    def walk(name: str, rot: Matrix, pos: Vec, path: str, chain: tuple[int, ...]) -> None:
        if len(chain) > 32:
            raise ValueError(f"submodels nested more than 32 deep at {path}")
        for k, ref in enumerate(doc.models[name].refs):
            m = ref.matrix
            world = compose(rot, ((m[0], m[1], m[2]), (m[3], m[4], m[5]), (m[6], m[7], m[8])))
            at = apply(rot, pos, ref.pos)
            if ref.name in doc.models:
                model.instances.append((ref.name, world, at, f"{path}{ref.name}#{k}/"))
                walk(ref.name, world, at, f"{path}{ref.name}#{k}/", chain + (len(model.instances) - 1,))
            else:
                part = ref.name.removesuffix(".dat")
                label = f"{path}{part}#{k}"
                model.parts[label] = Solid(label, part, ref.name, world, at, shapes)
                model.within[label] = chain

    walk(doc.main.name, IDENTITY, (0.0, 0.0, 0.0), "", ())
    turns, _ = parse_turns(doc)
    for t in turns:
        for n, (name, rot, pos, _) in enumerate(model.instances):
            if name == t.submodel:
                axis = Line(apply(rot, pos, t.pivot), _unit(apply(rot, (0, 0, 0), t.axis)))
                model.turns.append(Turn(n, axis, t.role))
    assignments, _ = parse_ports(doc)
    prefixes = {doc.main.name: [""]}
    for name, _, _, prefix in model.instances:
        prefixes.setdefault(name, []).append(prefix)
    for name in {a.submodel for a in assignments}:
        refs = [(k, r.name.removesuffix(".dat")) for k, r in enumerate(doc.models[name].refs)]
        seen: dict[str, int] = defaultdict(int)
        for a in (a for a in assignments if a.submodel == name):
            matches = [k for k, part in refs if part == a.part]
            n = seen[a.part]
            seen[a.part] += 1
            if n < len(matches):
                for prefix in prefixes.get(name, []):
                    model.ports[f"{prefix}{a.part}#{matches[n]}"] = a.port
    return model


@dataclass(frozen=True)
class _Hole:
    node: str
    part: str
    j: float
    k: float
    t: float
    axle: bool


def _holes(model: Model, skip: set[str]) -> dict[tuple[int, int, int], list[_Hole]]:
    """Holes of every part that takes pins, by axis and rounded position across it."""
    out: dict[tuple[int, int, int], list[_Hole]] = defaultdict(list)
    for label, p in model.parts.items():
        if p.part in PIN_LIKE or label in skip:
            continue
        motor = is_motor(p.part)
        for (pos, letter), prims in p.shapes.holes(p.name):
            c = "XYZ".index(letter)
            i = p.axis(c)
            if i is None:
                continue
            w = apply(p.rot, p.pos, pos)
            j, k = [x for x in range(3) if x != i]
            radius = math.hypot(pos[0], pos[2])
            on_output = motor and c == 1 and radius < OUTPUT_RADIUS and (radius < 1 or pos[1] <= BOSS_BELOW)
            hole = _Hole(output(label) if on_output else label, label, w[j], w[k], w[i],
                         any(n.startswith(AXLE_HOLES) for n in prims))
            out[(i, round(w[j]), round(w[k]))].append(hole)
    return out


def _segments(p: Solid, i: int) -> list[tuple[float, float, str]]:
    """Pin and axle lengths of a pin or axle along frame axis i."""
    if p.part in AXLES:
        lo, hi = p.shapes.box(p.name)
        local = ((lo[0], hi[0], "axle"),)
    else:
        local = PIN_SEGMENTS[p.part]
    out = []
    for x0, x1, kind in local:
        a, b = p.pos[i] + p.rot[i][0] * x0, p.pos[i] + p.rot[i][0] * x1
        out.append((min(a, b), max(a, b), kind))
    return out


def find_joints(model: Model) -> tuple[list[Joint], list[tuple[str, str]]]:
    """Every joint in the model, and the parts left out with the reason."""
    skipped: list[tuple[str, str]] = []
    for label, p in model.parts.items():
        if p.part in FLEXIBLE:
            skipped.append((label, "flexible"))
        elif not p.shaped:
            skipped.append((label, "unknown part"))
        elif p.part in PIN_LIKE and p.axis(0) is None:
            skipped.append((label, "pin or axle not along a model axis"))
    skip = {label for label, _ in skipped}
    holes = _holes(model, skip)
    joints: list[Joint] = []
    for label, p in model.parts.items():
        if label in skip:
            continue
        if is_motor(p.part):
            joints.append(Joint(label, output(label), MOTOR, Line(p.pos, _column(p.rot, 1)), 0.0))
        if p.part not in PIN_LIKE:
            continue
        i = p.axis(0)
        j, k = [x for x in range(3) if x != i]
        pj, pk = p.pos[j], p.pos[k]
        found: dict[str, list[_Hole]] = defaultdict(list)
        for dj in (-1, 0, 1):
            for dk in (-1, 0, 1):
                for h in holes.get((i, round(pj) + dj, round(pk) + dk), ()):
                    if abs(h.j - pj) <= ON_LINE and abs(h.k - pk) <= ON_LINE:
                        found[h.node].append(h)
        segments = _segments(p, i)
        direction = tuple(1.0 if c == i else 0.0 for c in range(3))
        for node, hs in found.items():
            host = model.parts[hs[0].part]
            spans = [(lo, hi) for lo, hi in host.material(i, pj, pk, 8)
                     if any(lo - 1.5 <= h.t <= hi + 1.5 for h in hs)]
            reach = {kind: 0.0 for _, _, kind in segments}
            for s0, s1, kind in segments:
                reach[kind] += sum(max(0.0, min(s1, hi) - max(s0, lo)) for lo, hi in spans)
            length = sum(reach.values())
            if length <= TOUCH:
                continue
            kind = max(reach, key=reach.__getitem__)
            axle_hole = any(h.axle for h in hs if any(lo - 1.5 <= h.t <= hi + 1.5 for lo, hi in spans))
            if kind == "axle":
                kind = AXLE_LOCKED if axle_hole else AXLE_ROUND
            else:
                kind = PIN_IN_AXLE if axle_hole else (PIN_FRICTION if kind == "friction" else PIN_FREE)
            joints.append(Joint(label, node, kind, Line(p.pos, direction), length))  # type: ignore[arg-type]
    by_part: dict[str, list[str]] = defaultdict(list)
    for label, p in model.parts.items():
        if label not in skip:
            by_part[p.part].append(label)
    for (on, under), (kind, c) in FITS.items():
        for a in by_part.get(on, ()):
            pa = model.parts[a]
            for b in by_part.get(under, ()):
                pb = model.parts[b]
                axis = _column(pa.rot, c)
                if _norm(_sub(pa.pos, pb.pos)) <= ON_LINE and _norm(_cross(axis, _column(pb.rot, c))) < 1e-3:
                    joints.append(Joint(a, b, kind, None if kind in LOCKED else Line(pa.pos, axis), 0.0))
    joints += _stud_joints(model, skip)
    joined = {jt.a for jt in joints} | {jt.b for jt in joints}
    for label, p in model.parts.items():
        if (label not in skip and label not in joined and p.part not in CONNECTORS
                and not p.shapes.holes(p.name) and not p.shapes.studs(p.name)):
            skipped.append((label, "no holes or studs in the part"))
    return joints, skipped


def _stud_joints(model: Model, skip: set[str]) -> list[Joint]:
    """A part on a stud (a half pin's stud end too): its face meets the stud's base and its box covers the stud."""
    boxes = {label: p.box for label, p in model.parts.items() if label not in skip and p.part not in CONNECTORS}
    out = []
    for label, p in model.parts.items():
        if label in skip:
            continue
        for base, up in p.shapes.studs(p.name):
            u = apply(p.rot, (0, 0, 0), up)
            i = max(range(3), key=lambda c: abs(u[c]))
            if abs(abs(u[i]) - 1) > 1e-3:
                continue
            at = apply(p.rot, p.pos, base)
            j, k = [x for x in range(3) if x != i]
            for other, (lo, hi) in boxes.items():
                face = hi[i] if u[i] < 0 else lo[i]
                if (other != label and abs(face - at[i]) <= 1 and lo[j] + 2 <= at[j] <= hi[j] - 2
                        and lo[k] + 2 <= at[k] <= hi[k] - 2):
                    out.append(Joint(label, other, STUD, Line(at, u), 4.0))
    return out


class _Groups:
    def __init__(self) -> None:
        self.up: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.up.setdefault(x, x)
        while self.up[x] != x:
            self.up[x] = self.up[self.up[x]]
            x = self.up[x]
        return x

    def union(self, a: str, b: str) -> None:
        self.up[self.find(a)] = self.find(b)


def structure(model: Model) -> Structure:
    """Rigid groups and the hinges left between them.

    Groups held on two or more different lines are merged until none are. A group of pins, axles and bushes alone
    joins the groups it goes into: they are taken as joined directly, on its line.
    """
    joints, skipped = find_joints(model)
    skip = {label for label, _ in skipped}
    nodes = [label for label in model.parts if label not in skip]
    nodes += [output(label) for label in nodes if is_motor(model.parts[label].part)]
    groups = _Groups()
    for n in nodes:
        groups.find(n)
    for jt in joints:
        if jt.kind in LOCKED:
            groups.union(jt.a, jt.b)
    turning = [jt for jt in joints if jt.kind not in LOCKED]

    def connector(node: str) -> bool:
        return node in model.parts and model.parts[node].part in CONNECTORS

    while True:
        members: dict[str, list[str]] = defaultdict(list)
        for n in nodes:
            members[groups.find(n)].append(n)
        only = {g for g, ms in members.items() if all(connector(m) for m in ms)}
        direct: dict[tuple[str, str], list[tuple[Line, tuple[Joint, ...]]]] = defaultdict(list)
        through: dict[str, dict[str, list[Joint]]] = defaultdict(lambda: defaultdict(list))
        for jt in turning:
            ga, gb = groups.find(jt.a), groups.find(jt.b)
            if ga == gb:
                continue
            if ga in only or gb in only:
                c, other = (ga, gb) if ga in only else (gb, ga)
                if other not in only:
                    through[c][other].append(jt)
                continue
            direct[(min(ga, gb), max(ga, gb))].append((jt.line, (jt,)))  # type: ignore[arg-type]
        for c, sides in through.items():
            names = sorted(sides)
            for x, a in enumerate(names):
                for b in names[x + 1:]:
                    for ja in sides[a]:
                        for jb in sides[b]:
                            if ja.line is not None and jb.line is not None and ja.line.same(jb.line):
                                direct[(a, b)].append((ja.line, (ja, jb)))
        merged = False
        for (a, b), items in direct.items():
            lines: list[Line] = []
            for line, _ in items:
                if not any(line.same(other) for other in lines):
                    lines.append(line)
            if len(lines) > 1 and groups.find(a) != groups.find(b):
                groups.union(a, b)
                merged = True
        if not merged:
            merged = _close_triangles(direct, groups)
        if not merged:
            break
    ids = {g: n for n, g in enumerate(members)}
    return Structure(joints, {m: ids[groups.find(m)] for m in nodes},
                     {ids[g]: ms for g, ms in members.items()}, {ids[g] for g in only},
                     {(ids[a], ids[b]): items for (a, b), items in direct.items()}, skipped)


def _close_triangles(direct: dict[tuple[str, str], list[tuple[Line, tuple[Joint, ...]]]], groups: _Groups) -> bool:
    """Merge three groups hinged to one another in a triangle: on three different lines nothing can turn; when
    two of the lines are one, the two groups joined on the third line cannot turn against each other."""
    line: dict[str, dict[str, Line]] = defaultdict(dict)
    for (a, b), items in direct.items():
        line[a][b] = line[b][a] = items[0][0]
    for a in sorted(line):
        for b in sorted(line[a]):
            for c in sorted(line[a]):
                if not (b < c and c in line[b]):
                    continue
                ab, bc, ac = line[a][b], line[b][c], line[a][c]
                if ab.same(bc) and bc.same(ac):
                    continue
                if not (ab.same(bc) or bc.same(ac) or ab.same(ac)):
                    groups.union(a, b)
                    groups.union(b, c)
                elif ab.same(bc):
                    groups.union(a, c)
                elif bc.same(ac):
                    groups.union(a, b)
                else:
                    groups.union(b, c)
                return True
    return False


def _body(model: Model, members: list[str]) -> list[str]:
    return [m for m in members if m in model.parts and model.parts[m].part not in CONNECTORS] or members


def _describe(model: Model, members: list[str], most: int = 3) -> str:
    body = _body(model, members)
    text = " ".join(body[:most])
    return text + (f" and {len(body) - most} more" if len(body) > most else "")


def _via(items: list[tuple[Line, tuple[Joint, ...]]]) -> str:
    out = []
    for _, js in items:
        for jt in js:
            text = f"{jt.a} ({jt.kind}) in {jt.b}"
            if text not in out:
                out.append(text)
    return ", ".join(out)


def _main(model: Model, s: Structure) -> int:
    hub = next((g for m, g in s.group.items() if m in model.parts and model.parts[m].part in HUBS), None)
    if hub is not None:
        return hub
    return max(s.members, key=lambda g: (g not in s.connector_only, len(s.members[g])))


def _turns_with(model: Model, s: Structure, g: int) -> bool:
    """Group g holds a gear, a wheel or a motor's output: it turns on purpose."""
    return any(m not in model.parts or model.parts[m].part in GEARS or model.parts[m].part in TOOTHED
               for m in s.members[g])


def _declared(model: Model, s: Structure, a: int, b: int, line: Line) -> bool:
    """A `0 !LC TURN` on this line has one side's parts all in its submodel and none of the other's."""
    sides = [[m for m in _body(model, s.members[g]) if m in model.parts] for g in (a, b)]
    for turn in model.turns:
        if not (turn.axis.parallel(line) and line.distance(turn.axis.point) <= 2):
            continue
        inside = [[turn.instance in model.within[m] for m in side] for side in sides]
        for x in (0, 1):
            if inside[x] and all(inside[x]) and not any(inside[1 - x]):
                return True
    return False


def _frame(model: Model, s: Structure) -> set[int]:
    """Groups that stand still: the hub's (or the largest) and each motor housing's."""
    return {_main(model, s)} | {s.group[m] for m, p in model.parts.items() if m in s.group and is_motor(p.part)}


def joint_report(model: Model) -> list[tuple[str, ...]]:
    """("floating", parts) for groups joined to nothing that leads to the hub (or the largest group);
    ("hinge", side, side, line, joints) for two groups left free to turn about one line, unless a `0 !LC TURN`
    declares it or one side holds a gear, wheel or motor output and turns in the frame (the hub's group or a motor
    housing's); ("single-joint", group, joint) for a group held by one
    joint alone; ("pin-in-axle-hole", pin, part); ("not-checked", reason, labels); then ("summary", text)."""
    s = structure(model)
    out: list[tuple[str, ...]] = []
    main = _main(model, s)
    links: dict[int, set[int]] = defaultdict(set)
    for a, b in s.hinges:
        links[a].add(b)
        links[b].add(a)
    joined_through = {s.group[jt.a] for jt in s.joints} | {s.group[jt.b] for jt in s.joints}
    seen: set[int] = set()
    for start in [main] + sorted(s.members):
        if start in seen or (start in s.connector_only and start in joined_through):
            continue
        component, todo = {start}, [start]
        while todo:
            for n in links[todo.pop()] - component:
                component.add(n)
                todo.append(n)
        seen |= component
        if main not in component:
            out.append(("floating", _describe(model, [m for g in sorted(component) for m in s.members[g]], 8)))
    declared = shafts = 0
    frame = _frame(model, s)
    for (a, b), items in sorted(s.hinges.items()):
        line = items[0][0]
        if _declared(model, s, a, b, line):
            declared += 1
        elif (_turns_with(model, s, a) and b in frame) or (_turns_with(model, s, b) and a in frame):
            shafts += 1
        else:
            out.append(("hinge", _describe(model, s.members[a]), _describe(model, s.members[b]), str(line),
                        _via(items)))
    for g in sorted(s.members):
        if g == main or g in s.connector_only:
            continue
        items = [item for (a, b), its in s.hinges.items() if g in (a, b) for item in its]
        if len(items) == 1 and all(jt.kind not in (MOTOR, TURNTABLE) for jt in items[0][1]):
            out.append(("single-joint", _describe(model, s.members[g]), _via(items)))
    for jt in s.joints:
        if jt.kind == PIN_IN_AXLE:
            out.append((PIN_IN_AXLE, jt.a, jt.b))
    reasons: dict[str, list[str]] = defaultdict(list)
    for label, why in s.skipped:
        reasons[why].append(label)
    for why, labels in reasons.items():
        out.append(("not-checked", why, f"{len(labels)} part(s): " + " ".join(labels[:4])
                    + (" ..." if len(labels) > 4 else "")))
    bodies = len(s.members) - len(s.connector_only)
    summary = (f"{bodies} rigid group(s), {declared} hinge(s) declared by 0 !LC TURN, "
               f"{shafts} turning on purpose (gears, wheels, motor outputs)")
    out.append(("summary", summary))
    return out


@dataclass(frozen=True)
class Gear:
    label: str
    teeth: int
    kind: str
    centre: Vec
    axis: Vec  # unit
    half: float  # half the width of the teeth along the axis


@dataclass(frozen=True)
class Train:
    """A shaft, or a `0 !LC TURN` sub-assembly, driven by a motor: `ratio` turns for each turn of the motor, `omega`
    how it turns (right-handed, in model axes) when the motor turns once about its output's outward direction.
    `wheels` are the shaft's gears and wheels, or the sub-assembly's label."""

    port: str
    motor: str
    output: Vec  # outward from the motor's output face
    members: frozenset[str]
    wheels: tuple[str, ...]
    ratio: Fraction
    omega: Vec
    sense: str  # "same" or "opposite" as the motor when the axes are parallel, else "crossed"


@dataclass
class GearReport:
    meshes: list[tuple[str, str, str, float]] = field(default_factory=list)  # a, b, parallel|crossed, error
    idle: list[str] = field(default_factory=list)
    jammed: list[tuple[str, ...]] = field(default_factory=list)
    loose: list[tuple[str, str, str]] = field(default_factory=list)
    trains: list[Train] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)


def gears(model: Model) -> list[Gear]:
    out = []
    for label, p in model.parts.items():
        spec = TOOTHED.get(p.part)
        if spec is None:
            continue
        lo, hi = spec.band or (p.shapes.box(p.name)[0][spec.axis], p.shapes.box(p.name)[1][spec.axis])
        local = [0.0, 0.0, 0.0]
        local[spec.axis] = (lo + hi) / 2
        out.append(Gear(label, spec.teeth, spec.kind, apply(p.rot, p.pos, tuple(local)),  # type: ignore[arg-type]
                        _unit(_column(p.rot, spec.axis)), (hi - lo) / 2))
    return out


def _pitch(teeth: int) -> float:
    return 1.25 * teeth


def _pair(a: Gear, b: Gear) -> tuple[str, str, float, Vec, Vec] | None:
    """(mesh|jammed|loose, parallel|crossed, error, direction a turns about, direction b turns about) when the two
    gears' teeth come together, else None. Turning +1 about its direction, a turns b -T_a/T_b about b's."""
    d = _sub(b.centre, a.centre)
    if _norm(_cross(a.axis, b.axis)) < 1e-3:
        axial = _dot(d, a.axis)
        if abs(axial) >= a.half + b.half - 1:
            return None
        radial = _norm(_sub(d, tuple(axial * c for c in a.axis)))  # type: ignore[arg-type]
        error = radial - _pitch(a.teeth + b.teeth)
        if abs(error) <= MESH_TOLERANCE:
            return "mesh", "parallel", error, a.axis, a.axis
        if radial < _pitch(a.teeth + b.teeth) + 5:  # the tips (one module each) reach each other
            return ("jammed" if error < 0 else "loose"), "parallel", error, a.axis, a.axis
        return None
    if abs(_dot(a.axis, b.axis)) > 1e-3 or "turntable" in (a.kind, b.kind):
        return None
    # Crossing axes: the closest points of the two lines must meet; each centre sits 1.25 T_other + 5 from there.
    n = _cross(a.axis, b.axis)
    if abs(_dot(d, n)) / _norm(n) > MESH_TOLERANCE:
        return None
    # a.centre + s a.axis = b.centre + t b.axis, with the axes at right angles
    s = _dot(d, a.axis)
    cross = tuple(a.centre[c] + s * a.axis[c] for c in range(3))
    ta, tb = _sub(a.centre, cross), _sub(b.centre, cross)  # type: ignore[arg-type]
    ea, eb = _norm(ta) - (_pitch(b.teeth) + 5), _norm(tb) - (_pitch(a.teeth) + 5)
    if _norm(ta) < 1 or _norm(tb) < 1:
        return None
    error = ea if abs(ea) >= abs(eb) else eb
    if max(abs(ea), abs(eb)) <= MESH_TOLERANCE:
        return "mesh", "crossed", error, _unit(ta), _unit(tb)
    if ea <= 5 and eb <= 5:
        return ("jammed" if min(ea, eb) < -MESH_TOLERANCE else "loose"), "crossed", error, _unit(ta), _unit(tb)
    return None


def _title(p: Solid) -> str:
    path = p.shapes.find(p.name)
    if path is None:
        return ""
    with Path(path).open(encoding="utf-8", errors="replace") as f:
        return f.readline().removeprefix("0").strip()


def _sense(omega: Omega, out: Vec) -> str:
    s, u = omega
    if _norm(_cross(u, out)) > 1e-3:
        return "crossed"
    return "same" if s * Fraction(round(_dot(u, out))) > 0 else "opposite"


def gear_report(model: Model) -> GearReport:
    """Meshes, gears meshing nothing, jammed and loose pairs, and each motor's train to every shaft it turns."""
    s = structure(model)
    report = GearReport()
    gs = [g for g in gears(model) if g.label in s.group]
    for label, p in model.parts.items():
        if p.part not in TOOTHED and _title(p).startswith("Technic Gear"):
            report.unknown.append(label)
    links: dict[int, list[tuple[Gear, Gear, Vec, Vec]]] = defaultdict(list)
    meshing = set()
    for x, a in enumerate(gs):
        for b in gs[x + 1:]:
            found = _pair(a, b)
            if found is None:
                continue
            state, kind, error, ua, ub = found
            if state == "mesh":
                report.meshes.append((a.label, b.label, kind, error))
                meshing |= {a.label, b.label}
                links[s.group[a.label]].append((a, b, ua, ub))
                links[s.group[b.label]].append((b, a, ub, ua))
            elif state == "jammed":
                report.jammed.append(("too-close", a.label, b.label, f"{kind}, {error:+.1f} LDU from the book"))
            else:
                report.loose.append((a.label, b.label, f"{kind}, {error:+.1f} LDU from the book"))
    report.idle = [g.label for g in gs if g.label not in meshing]
    fixed = {s.group[m] for m, p in model.parts.items() if m in s.group and (is_motor(p.part) or p.part in HUBS)}

    def carrier(a: Gear, b: Gear, frame: list[str]) -> int | None:
        """The `0 !LC TURN` (index in model.turns) that gear a walks around held gear b: it carries a and the motors
        in `frame`, holds none of b's group, and turns about b's axis. The innermost when several do."""
        held = Line(b.centre, b.axis)
        outside = [m for m in _body(model, s.members[s.group[b.label]]) if m in model.parts]
        found = [n for n, t in enumerate(model.turns) if t.axis.same(held)
                 and all(t.instance in model.within[m] for m in (a.label, *frame))
                 and not any(t.instance in model.within[m] for m in outside)]
        return max(found, key=lambda n: model.within[a.label].index(model.turns[n].instance), default=None)

    def agrees(known: Omega, turned: Omega) -> bool:
        s0, u0 = known
        return abs(abs(_dot(u0, turned[1])) - 1) <= 1e-3 and s0 * Fraction(round(_dot(u0, turned[1]))) == turned[0]

    def spread(start: int, omega: Omega, conflicts: list[tuple[str, ...]]) -> tuple[dict[int, Omega], dict[int, Omega]]:
        """How each group, and each `0 !LC TURN` sub-assembly by index in model.turns, turns when `start` turns as
        `omega` against the motors whose outputs are in it, following meshes; contradictions into `conflicts`.

        Turning a gear that meshes a held gear turns the sub-assembly that carries it the other way about the held
        gear's axis, as far as the held gear would have turned in it."""
        frame = [m.removesuffix(":output") for m in s.members[start] if m not in model.parts]
        turns, carried = {start: omega}, {}
        todo = [start]
        while todo:
            g = todo.pop()
            sg, ug = turns[g]
            for a, b, ua, ub in links[g]:
                along = _dot(ug, ua)
                if abs(abs(along) - 1) > 1e-3:
                    conflicts.append(("off-axis", a.label, b.label, f"{a.label} does not turn about its own axis"))
                    continue
                turned = (-sg * Fraction(round(along)) * Fraction(a.teeth, b.teeth), ub)
                h = s.group[b.label]
                if h in fixed:
                    n = carrier(a, b, frame)
                    if n is None:
                        conflicts.append(("held", a.label, b.label, f"{b.label} is held by the frame"))
                    elif n not in carried:
                        carried[n] = (-turned[0], ub)
                    elif not agrees(carried[n], (-turned[0], ub)):
                        conflicts.append(("cycle", a.label, b.label, "gears around a loop turn this pair both ways"))
                elif h not in turns:
                    turns[h] = turned
                    todo.append(h)
                elif not agrees(turns[h], turned):
                    conflicts.append(("cycle", a.label, b.label, "gears around a loop turn this pair both ways"))
        return turns, carried

    conflicts: list[tuple[str, ...]] = []
    seen: set[int] = set()
    # Motors' shafts first: a gear meeting a held gear is judged against the motors that turn it.
    for g in sorted(gs, key=lambda g: all(m in model.parts for m in s.members[s.group[g.label]])):
        group = s.group[g.label]
        if group not in seen and group not in fixed and links[group]:
            seen |= set(spread(group, (Fraction(1), g.axis), conflicts)[0])
    for c in conflicts:
        if not any({c[1], c[2]} == {j[1], j[2]} for j in report.jammed):
            report.jammed.append(c)
    for label, p in model.parts.items():
        if label not in s.group or not is_motor(p.part):
            continue
        out = _unit(apply(p.rot, (0, 0, 0), (0, -1, 0)))
        start = s.group[output(label)]
        if start == s.group[label]:
            report.jammed.append(("held", label, output(label), "the motor's output is held by its own housing"))
            continue
        turns, carried = spread(start, (Fraction(1), out), [])
        driven = []
        for g, omega in turns.items():
            wheels = tuple(m for m in s.members[g] if m in model.parts and (model.parts[m].part in GEARS
                                                                          or model.parts[m].part in TOOTHED))
            if g == start or wheels:
                driven.append((frozenset(s.members[g]), wheels, omega))
        for n, omega in carried.items():
            t = model.turns[n]
            inside = frozenset(m for m in model.parts if t.instance in model.within[m])
            driven.append((inside, (model.instances[t.instance][3].removesuffix("/"),), omega))
        for members, wheels, omega in driven:
            vec = tuple(float(omega[0]) * c for c in omega[1])
            report.trains.append(Train(model.ports.get(label, "?"), label, out, members, wheels, abs(omega[0]),
                                       vec, _sense(omega, out)))  # type: ignore[arg-type]
    return report
