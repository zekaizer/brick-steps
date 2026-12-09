"""Rigid bodies joined by the joints `joints.find_joints` finds, and the motions they leave free (ADR 0008).

Parts locked to each other (an axle in an axle hole, a tyre on its rim) are one body; a motor's output is a node of
its own. A body moves by a small twist: its turn and the velocity of its reference point, lengths in studs so that
both share a scale. A pin or axle in a round hole, a pin in an axle hole, a motor output, a turntable and a stud
leave their two bodies turning about the joint's line, with sliding along it held. A joint that crosses the boundary
of a `0 !LC SLIDE` submodel along its axis may slide, and an axle locked in an axle hole there stays two bodies that
slide but do not turn. The hub's body stands still; bodies joined to it through no joint are left out.

Play: an axle or a pin without friction in a round hole has a clearance c across its line at both ends of the span
it is engaged over; every other joint is tight, and declared turns and slides are held where drawn. A wheel's lever
is the largest move of its centre across its axle, in multiples of c, with one such joint at c and the others at
`SNUG` c.

Only this module imports numpy and scipy, and `check` imports it only when a check needs it, so `lc validate` and
`lc site` never load them.
"""

from __future__ import annotations

import math
import os

# One BLAS thread: these matrices are small, and BLAS threads waiting for cores that other processes hold made one
# null space take from 3 s to 37 s in the ADR 0008 prototype. Set before numpy loads OpenBLAS.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

from collections import defaultdict  # noqa: E402
from collections.abc import Iterator  # noqa: E402
from dataclasses import dataclass  # noqa: E402

import numpy as np  # noqa: E402
from scipy.optimize import linprog  # noqa: E402
from scipy.sparse import csr_array  # noqa: E402
from scipy.sparse import vstack as stack  # noqa: E402

from .geometry import AXLES, CONNECTORS, GEARS, TOOTHED  # noqa: E402
from .joints import AXLE_ROUND, HUBS, LOCKED, PIN_FREE, Joint, Line, Model, is_motor, output  # noqa: E402

UNIT = 20.0  # LDU per stud
SHAFT = CONNECTORS | AXLES | frozenset({"59443"})  # parts that turn with their axle: pins, axles, bushes, joiners
WHEELS = GEARS | frozenset(TOOTHED)
RANK = 1e-9  # singular values of the joints' rows below this share of the largest are zero
EXACT = 1e-7  # a motion the rows change by less than this share of it satisfies them
ROUNDING = 1e-6  # in an orthonormal basis of motions, a share below this is rounding
CLEARANCE = frozenset({AXLE_ROUND, PIN_FREE})  # the joints with play; a friction pin is taken as tight
# Fitted on the four versions the maintainer rejected (ADR 0008): every other joint keeps this share of c, and a
# lever of this many c or more is a finding.
SNUG = 0.1
LEVER = 2.5


@dataclass
class Body:
    """Parts locked to each other, and a motor's output."""

    nodes: list[str]  # part labels in model order, then "LABEL:output"
    label: str  # how a finding names it: its first node that is not a shaft part
    ref: np.ndarray  # the point its velocity is given at, studs: the mean of its parts' positions
    radius: float  # half the diagonal of its parts' box, studs
    turns: bool  # holds a wheel or gear, or is a motor's output
    shaft: bool  # pins, axles, bushes and axle joiners alone


@dataclass(frozen=True)
class Link:
    """A joint between two bodies."""

    a: int
    b: int
    joint: Joint  # its kind, line, and for a pin or axle in a round hole the span engaged
    slides: bool  # it crosses a declared slide's boundary along that slide's axis, so it may slide along its line

    @property
    def point(self) -> np.ndarray:
        return np.array(self.joint.line.point) / UNIT

    @property
    def direction(self) -> np.ndarray:
        return np.array(self.joint.line.direction)


@dataclass(frozen=True)
class Motion:
    """A `0 !LC TURN` or `0 !LC SLIDE` on one placed instance of its submodel."""

    kind: str  # "turn" or "slide"
    label: str  # the instance, as part labels start: "lid.ldr#1"
    role: str
    line: Line  # what it turns about or slides along, LDU
    parts: frozenset[str]  # labels of the parts inside it


@dataclass
class Bodies:
    """The bodies joined through any joints to the frame (the hub's body; with no hub the first of the largest)."""

    model: Model
    bodies: list[Body]
    links: list[Link]
    fixed: int
    declared: list[Motion]


@dataclass(frozen=True)
class Row:
    """A relative motion of bodies a and b that a joint holds: the velocity along unit `e` of point `at` (studs),
    or the turn about `e` when `at` is None."""

    a: int
    b: int
    e: np.ndarray
    at: np.ndarray | None = None


@dataclass(frozen=True)
class Free:
    """Free motions of one group of bodies joined to each other."""

    bodies: tuple[str, ...]  # labels of up to three bodies that move most, most first; shafts only if all are
    count: int  # independent motions
    turns: bool  # the leading motion turns about `line`; else it slides along it
    line: Line  # LDU


@dataclass
class Mechanisms:
    free: list[Free]
    declared: list[tuple[Motion, bool]]  # each declared motion that moves a body, and whether the joints block it
    bodies: int
    spinning: int  # wheels, gears, motor outputs and shafts that turn on their own line


@dataclass(frozen=True)
class Lever:
    """How far a wheel's centre moves across its axle, against the hub, in multiples of the clearance c."""

    wheel: str  # the wheel, gear or sprocket's label
    lever: float  # with `joint` at c and every other joint with play at SNUG c; inf when the wheel is free to move
    joint: Joint | None  # None when no clearance moves the centre, or nothing holds it
    across: tuple[float, float, float]  # the direction that gives `lever`; the opposite one gives the same
    total: float  # with every joint with play at c


@dataclass(frozen=True)
class OneWay:
    """The bearings on one side of a wheel that together hold its axle along one line across it only."""

    wheel: str
    side: tuple[float, float, float]  # unit, along the axle from the wheel's centre to that side
    bearings: tuple[str, ...]  # the part of each bearing that the wheel's body turns in or on
    along: tuple[float, float, float]  # the one direction across the axle they hold
    free: tuple[float, float, float]  # the direction across the axle their holes move in without the wheel's body


@dataclass
class Bearings:
    one_way: list[OneWay]
    wheels: int
    bearings: int  # joints with play between a wheel's body and another body that holds it some way across


def _part(node: str) -> str:
    return node.removesuffix(":output")


def bodies(model: Model, found: list[Joint], skipped: list[tuple[str, str]]) -> Bodies:
    """The bodies of `model` from its joints and the parts `find_joints` left out."""
    skip = {label for label, _ in skipped}
    nodes = [label for label in model.parts if label not in skip]
    nodes += [output(label) for label in nodes if is_motor(model.parts[label].part)]
    slides = [(s.axis, {label for label in model.parts if s.instance in model.within[label]}) for s in model.slides]

    def sliding(jt: Joint) -> bool:
        return jt.line is not None and any(
            axis.parallel(jt.line) and (_part(jt.a) in inside) != (_part(jt.b) in inside) for axis, inside in slides)

    up = {n: n for n in nodes}

    def find(x: str) -> str:
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x

    for jt in found:
        if jt.kind in LOCKED and not sliding(jt):
            up[find(jt.a)] = find(jt.b)
    groups: dict[str, list[str]] = defaultdict(list)
    for n in nodes:
        groups[find(n)].append(n)
    members = list(groups.values())
    if not members:
        return Bodies(model, [], [], 0, [])
    of = {n: k for k, ms in enumerate(members) for n in ms}
    links = [Link(of[jt.a], of[jt.b], jt, sliding(jt)) for jt in found if of[jt.a] != of[jt.b]]

    def shaft(ms: list[str]) -> bool:
        return all(n in model.parts and model.parts[n].part in SHAFT for n in ms)

    hub = next((of[n] for n in nodes if n in model.parts and model.parts[n].part in HUBS), None)
    fixed = hub if hub is not None else max(range(len(members)), key=lambda k: (not shaft(members[k]), len(members[k])))
    near: dict[int, set[int]] = defaultdict(set)
    for link in links:
        near[link.a].add(link.b)
        near[link.b].add(link.a)
    joined, todo = {fixed}, [fixed]
    while todo:
        for k in near[todo.pop()] - joined:
            joined.add(k)
            todo.append(k)
    keep = sorted(joined)
    index = {k: n for n, k in enumerate(keep)}
    out = []
    for k in keep:
        ms = members[k]
        solids = [model.parts[_part(n)] for n in ms]
        lo = np.min([p.box[0] for p in solids], axis=0)
        hi = np.max([p.box[1] for p in solids], axis=0)
        label = next((n for n in ms if not (n in model.parts and model.parts[n].part in SHAFT)), ms[0])
        out.append(Body(ms, label, np.mean([p.pos for p in solids], axis=0) / UNIT,
                        max(float(np.linalg.norm(hi - lo)) / 2 / UNIT, 0.5),
                        any(n not in model.parts or model.parts[n].part in WHEELS for n in ms), shaft(ms)))
    kept = [Link(index[lk.a], index[lk.b], lk.joint, lk.slides) for lk in links if lk.a in index and lk.b in index]
    declared = [Motion(kind, model.instances[d.instance][3].removesuffix("/"), d.role, d.axis,
                       frozenset(label for label in model.parts if d.instance in model.within[label]))
                for kind, ds in (("turn", model.turns), ("slide", model.slides)) for d in ds]
    return Bodies(model, out, kept, index[fixed], declared)


def _across(d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    t = np.zeros(3)
    t[(int(np.argmax(np.abs(d))) + 1) % 3] = 1.0
    e1 = np.cross(d, t)
    e1 /= np.linalg.norm(e1)
    return e1, np.cross(d, e1)


def rows(link: Link) -> list[Row]:
    """What the link's joint holds: its two bodies stay together across its line and do not tilt against each other.
    Sliding along the line is held unless the link slides; turning about it is held for an axle locked in an axle
    hole that a slide parts."""
    a, b, p, d = link.a, link.b, link.point, link.direction
    e1, e2 = _across(d)
    out = [Row(a, b, e1, p), Row(a, b, e2, p), Row(a, b, e1), Row(a, b, e2)]
    if link.joint.kind in LOCKED:
        out.append(Row(a, b, d))
    if not link.slides:
        out.append(Row(a, b, d, p))
    return out


class Twists:
    """The columns of the twists of every body but the fixed one: its turn, then the velocity of its `ref`."""

    def __init__(self, bodies: list[Body], fixed: int) -> None:
        self.bodies = bodies
        self.column = {b: 6 * n for n, b in enumerate(b for b in range(len(bodies)) if b != fixed)}
        self.size = 6 * len(self.column)

    def _terms(self, r: Row) -> Iterator[tuple[int, np.ndarray]]:
        """The row's coefficients by body: its first column, then the coefficients from there on."""
        for body, sign in ((r.a, 1.0), (r.b, -1.0)):
            c = self.column.get(body)
            if c is None:
                continue
            if r.at is None:
                yield c, sign * r.e
            else:
                yield c, sign * np.concatenate([np.cross(r.at - self.bodies[body].ref, r.e), r.e])

    def matrix(self, rows: list[Row]) -> np.ndarray:
        """One row per Row: how far the twists break it."""
        m = np.zeros((len(rows), self.size))
        for k, r in enumerate(rows):
            for c, v in self._terms(r):
                m[k, c:c + len(v)] += v
        return m

    def sparse(self, rows: list[Row]) -> csr_array:
        """`matrix`, sparse."""
        k, cols, vals = [], [], []
        for n, r in enumerate(rows):
            for c, v in self._terms(r):
                k += [n] * len(v)
                cols += range(c, c + len(v))
                vals += list(v)
        return csr_array((vals, (k, cols)), shape=(len(rows), self.size))

    def move(self, v: np.ndarray, body: int, d: np.ndarray, through: np.ndarray | None) -> None:
        """Body's twist in `v`: turning about the line along unit d through `through` (studs), or sliding along d."""
        c = self.column[body]
        if through is None:
            v[c + 3:c + 6] = d
        else:
            v[c:c + 3] = d
            v[c + 3:c + 6] = np.cross(d, self.bodies[body].ref - through)


def _merged(s: Bodies) -> tuple[Bodies, list[tuple[list[int], Line]]]:
    """`s` without the shaft bodies whose joints all lie on one line and slide nowhere: each is replaced by links on
    that line from its first host to the others. The free motions are the same less the shaft's own spin, with six
    columns fewer for each. Also each such shaft's hosts, by their new index, and its line."""
    at: dict[int, list[Link]] = defaultdict(list)
    for link in s.links:
        at[link.a].append(link)
        at[link.b].append(link)
    drop: dict[int, tuple[list[int], Link]] = {}
    for b, body in enumerate(s.bodies):
        own = at[b]
        if not body.shaft or b == s.fixed or not own or any(lk.slides for lk in own):
            continue
        if not all(lk.joint.line.same(own[0].joint.line) for lk in own):
            continue
        hosts = list(dict.fromkeys(lk.b if lk.a == b else lk.a for lk in own))
        if not any(s.bodies[h].shaft for h in hosts):
            drop[b] = (hosts, own[0])
    keep = [b for b in range(len(s.bodies)) if b not in drop]
    index = {b: n for n, b in enumerate(keep)}
    links = [Link(index[lk.a], index[lk.b], lk.joint, lk.slides) for lk in s.links
             if lk.a in index and lk.b in index]
    shafts = []
    for hosts, link in drop.values():
        new = [index[h] for h in hosts]
        links += [Link(new[0], h, link.joint, False) for h in new[1:]]
        shafts.append((new, link.joint.line))
    return Bodies(s.model, [s.bodies[b] for b in keep], links, index[s.fixed], s.declared), shafts


def _orth(x: np.ndarray) -> np.ndarray:
    if x.shape[1] == 0:
        return x
    u, sv, _ = np.linalg.svd(x, full_matrices=False)
    return u[:, sv > ROUNDING * max(1.0, sv[0])]


def _null(a: np.ndarray) -> np.ndarray:
    if a.shape[1] == 0:
        return np.zeros((0, 0))
    _, sv, vt = np.linalg.svd(a, full_matrices=a.shape[0] < a.shape[1])
    return vt[int(np.sum(sv > RANK * sv[0])):].T


def mechanisms(s: Bodies) -> Mechanisms:
    """The motions the joints leave free, less the meant ones: a wheel, gear, motor output or shaft turning alone on
    one of its joint lines, and each declared turn and slide. A declared motion the joints do not allow is blocked."""
    if not s.bodies:
        return Mechanisms([], [], 0, 0)
    m, shafts = _merged(s)
    t = Twists(m.bodies, m.fixed)
    a = t.matrix([r for link in m.links for r in rows(link)])
    scale = float(np.linalg.norm(a, ord=np.inf)) or 1.0

    def exact(v: np.ndarray) -> bool:
        return float(np.linalg.norm(a @ v)) <= EXACT * scale * float(np.linalg.norm(v))

    meant = []
    at: dict[int, list[Line]] = defaultdict(list)
    for link in m.links:
        if link.joint.kind not in LOCKED:
            for b in (link.a, link.b):
                if not any(link.joint.line.same(other) for other in at[b]):
                    at[b].append(link.joint.line)
    for b, body in enumerate(m.bodies):
        if b == m.fixed or not (body.turns or body.shaft):
            continue
        for line in at[b]:
            v = np.zeros(t.size)
            t.move(v, b, np.array(line.direction), np.array(line.point) / UNIT)
            if exact(v):
                meant.append(v)
    spinning = len(meant)
    declared = []
    for motion in m.declared:
        v = _declared(m, t, a, motion)
        if v is None:
            continue
        moves = exact(v)
        declared.append((motion, not moves))
        if moves:
            meant.append(v)
    free = _null(a)
    if meant and free.shape[1]:
        q = _orth(np.column_stack([v / np.linalg.norm(v) for v in meant]))
        free = free - q @ (q.T @ free)
    return Mechanisms(_groups(m, t, _orth(free), shafts), declared, len(s.bodies), spinning)


def _declared(m: Bodies, t: Twists, a: np.ndarray, motion: Motion) -> np.ndarray | None:
    """The declared motion as twists: the bodies with a part other than a shaft part inside the instance move, the
    rest stays, and shaft bodies follow as the joints let them (least squares). With the frame inside, the rest moves
    the other way instead. None when no body moves."""
    def inside(body: Body) -> bool:
        return any(_part(n) in motion.parts and m.model.parts[_part(n)].part not in SHAFT for n in body.nodes)

    turn = motion.kind == "turn"
    d = np.array(motion.line.direction)
    through = np.array(motion.line.point) / UNIT if turn else None
    reverse = inside(m.bodies[m.fixed])
    v = np.zeros(t.size)
    follow: list[int] = []
    for b, body in enumerate(m.bodies):
        if b == m.fixed:
            continue
        if body.shaft:
            follow += range(t.column[b], t.column[b] + 6)
        elif inside(body) != reverse:
            t.move(v, b, -d if reverse else d, through)
    if not v.any():
        return None
    if follow:
        v[follow] = np.linalg.lstsq(a[:, follow], -(a @ v), rcond=None)[0]
    return v


def _groups(m: Bodies, t: Twists, free: np.ndarray, shafts: list[tuple[list[int], Line]]) -> list[Free]:
    """The free motions by group: bodies that move, joined through joints whose two sides both move, or through a
    merged shaft whose line moves."""
    if free.shape[1] == 0:
        return []
    blocks = {}
    for b, c in t.column.items():
        block = free[c:c + 6].copy()
        block[:3] *= m.bodies[b].radius
        blocks[b] = block
    moved = {b: float(np.linalg.norm(block, 2)) for b, block in blocks.items()}
    most = max(moved.values())
    moving = {b for b, x in moved.items() if x > ROUNDING * most}
    near: dict[int, set[int]] = defaultdict(set)
    for link in m.links:
        if link.a in moving and link.b in moving:
            near[link.a].add(link.b)
            near[link.b].add(link.a)
    for hosts, line in shafts:
        if _carried(t, free, hosts[0], line):
            for x in hosts:
                for y in hosts:
                    if x != y and x in moving and y in moving:
                        near[x].add(y)
    out, seen = [], set()
    for start in sorted(moving):
        if start in seen:
            continue
        group, todo = {start}, [start]
        while todo:
            for x in near[todo.pop()] - group:
                group.add(x)
                todo.append(x)
        seen |= group
        _, sv, vt = np.linalg.svd(np.vstack([blocks[b] for b in sorted(group)]), full_matrices=False)
        order = sorted(group, key=lambda b: (-round(moved[b] / most, 6), b))
        named = [b for b in order if not m.bodies[b].shaft] or order
        top = m.bodies[named[0]]
        c = t.column[named[0]]
        w, v = free[c:c + 3] @ vt[0], free[c + 3:c + 6] @ vt[0]
        turns = bool(np.linalg.norm(w) * top.radius > 1e-3 * np.linalg.norm(v))
        line = _line(top.ref + np.cross(w, v) / (w @ w), w) if turns else _line(top.ref, v)
        out.append(Free(tuple(m.bodies[b].label for b in named[:3]), int(np.sum(sv > ROUNDING * sv[0])), turns, line))
    return out


def _carried(t: Twists, free: np.ndarray, host: int, line: Line) -> bool:
    """Whether a merged shaft on `line` moves in `free` other than by turning on that line, as its host carries it."""
    if host not in t.column:
        return False
    p, d = np.array(line.point) / UNIT, np.array(line.direction)
    e1, e2 = _across(d)
    held = [Row(host, -1, e, p) for e in (e1, e2, d)] + [Row(host, -1, e) for e in (e1, e2)]
    return bool(np.linalg.norm(t.matrix(held) @ free) > ROUNDING)


def _line(point: np.ndarray, d: np.ndarray) -> Line:
    d = d / np.linalg.norm(d)
    if d[int(np.argmax(np.abs(d)))] < 0:
        d = -d
    return Line(tuple(float(x) + 0.0 for x in np.round(point * UNIT, 3)),  # type: ignore[arg-type]
                tuple(float(x) + 0.0 for x in np.round(d, 9)))  # type: ignore[arg-type]


def _wheels(s: Bodies) -> list[tuple[int, str, np.ndarray]]:
    """Every wheel, gear and sprocket whose body turns on joints of one direction, one per place: its body, its label
    and that direction."""
    directions: dict[int, set[tuple[float, ...]]] = defaultdict(set)
    for link in s.links:
        if link.joint.kind not in LOCKED:
            for b in (link.a, link.b):
                directions[b].add(tuple(np.round(np.abs(link.direction), 6)))
    wheels = []
    for b, body in enumerate(s.bodies):
        if b == s.fixed or len(directions[b]) != 1:
            continue
        at: dict[tuple[float, float, float], str] = {}
        for n in body.nodes:
            if n in s.model.parts and s.model.parts[n].part in WHEELS:
                at.setdefault(s.model.parts[n].pos, n)
        wheels += [(b, n, np.array(next(iter(directions[b])))) for n in at.values()]
    return wheels


def _drawn(link: Link) -> list[Row]:
    """`rows(link)`, with a slide held where it is drawn."""
    return rows(link) + ([Row(link.a, link.b, link.direction, link.point)] if link.slides else [])


def _held_turns(s: Bodies) -> list[Row]:
    """Each declared turn held where it is drawn: the links across its boundary do not turn."""
    held = []
    for motion in s.declared:
        if motion.kind == "turn":
            inside = {k for k, body in enumerate(s.bodies) if any(_part(n) in motion.parts for n in body.nodes)}
            held += [Row(lk.a, lk.b, lk.direction) for lk in s.links if (lk.a in inside) != (lk.b in inside)]
    return held


def play(s: Bodies) -> list[Lever]:
    """The lever of every wheel, gear and sprocket whose body turns on joints of one direction (ADR 0008)."""
    wheels = [(b, n, np.array(s.model.parts[n].pos) / UNIT, _across(d)) for b, n, d in _wheels(s)]
    if not wheels:
        return []
    t = Twists(s.bodies, s.fixed)
    held, loose, owner = [], [], []
    for n, link in enumerate(s.links):
        a, b, p, d = link.a, link.b, link.point, link.direction
        if link.joint.kind in CLEARANCE:
            held.append(Row(a, b, d, p))
            i = int(np.argmax(np.abs(d)))
            for end in link.joint.span:
                q = p.copy()
                q[i] = end / UNIT
                loose += [Row(a, b, e, q) for e in _across(d)]
                owner += [n, n]
        else:
            held += _drawn(link)
    held += _held_turns(s)
    a_eq, a_loose = t.sparse(held), t.sparse(loose)
    a_ub = stack([a_loose, -a_loose]) if loose else None
    of = np.array(owner, dtype=int)

    def most(g: np.ndarray, h: np.ndarray) -> tuple[float, np.ndarray]:
        """The largest g . z with each loose row within h of 0 (inf when unbounded), and each link's share of it
        from the dual: the shares sum to it."""
        r = linprog(-g, A_ub=a_ub, b_ub=None if a_ub is None else np.concatenate([h, h]), A_eq=a_eq,
                    b_eq=np.zeros(a_eq.shape[0]), bounds=(None, None), method="highs")
        if r.status == 3:
            return math.inf, np.zeros(len(s.links))
        if r.status != 0:
            raise RuntimeError(f"play: {r.message}")
        if a_ub is None:
            return -r.fun, np.zeros(len(s.links))
        dual = -r.ineqlin.marginals * np.concatenate([h, h])
        return -r.fun, np.bincount(np.concatenate([of, of]), weights=dual, minlength=len(s.links))

    out = []
    for b, wheel, centre, across in wheels:
        lever, joint, total, direction = 0.0, None, 0.0, across[0]
        for e in across:
            g = t.matrix([Row(b, -1, e, centre)])[0]
            v, share = most(g, np.ones(len(loose)))
            if math.isinf(v):
                lever, joint, total, direction = v, None, v, e
                break
            total = max(total, v)
            # By weak duality the dual of every joint at c bounds joint n at c and the others at SNUG c by
            # SNUG v + (1 - SNUG) share[n], so only a joint whose bound beats the best lever gets its own program.
            bound = {n: SNUG * v + (1 - SNUG) * share[n] for n in set(owner)}
            for n in sorted(bound, key=lambda n: (-bound[n], n)):
                if bound[n] <= lever + 1e-9 * max(1.0, v):
                    break
                x, _ = most(g, np.where(of == n, 1.0, SNUG))
                if x > lever + 1e-9:
                    lever, joint, direction = x, s.links[n].joint, e
        out.append(Lever(wheel, lever, joint, tuple(float(x) for x in direction), total))  # type: ignore[arg-type]
    return out


def bearings(s: Bodies) -> Bearings:
    """For every wheel, gear and sprocket that `play` measures, the sides of it whose bearings hold its axle along one
    line across it only. A bearing is a body joined to the wheel's body by a joint with play. Without the wheel's body,
    every other joint held as `mechanisms` holds it and declared turns and slides held where drawn, a bearing whose
    hole stays put holds the axle both ways, one whose hole moves along one line holds it square to that line, and
    one whose hole moves both ways is carried on the axle and holds nothing. A side with no bearing is left to `play`.
    """
    wheels = _wheels(s)
    if not wheels:
        return Bearings([], 0, 0)
    t = Twists(s.bodies, s.fixed)
    held = [r for link in s.links for r in _drawn(link)] + _held_turns(s)
    a_all, ends = t.sparse(held), np.array([(r.a, r.b) for r in held])
    holes: dict[int, list[tuple[str, float, np.ndarray]]] = {}  # wheel's body -> (part, middle along the axle, holds)
    out = []
    for b, wheel, d in wheels:
        i = int(np.argmax(np.abs(d)))
        e = np.array(_across(d))
        if b not in holes:
            a_eq = a_all[np.flatnonzero((ends != b).all(axis=1))]
            holes[b] = []
            for link in s.links:
                if link.joint.kind not in CLEARANCE or b not in (link.a, link.b):
                    continue
                o, part = (link.b, link.joint.b) if link.a == b else (link.a, link.joint.a)
                mid = sum(link.joint.span) / 2
                p = link.point.copy()
                p[i] = mid / UNIT
                way = np.eye(2) if o == s.fixed else _holds(a_eq, t.matrix([Row(o, -1, x, p) for x in e]))
                if way.shape[1]:
                    holes[b].append((part, mid, way))
        centre = s.model.parts[wheel].pos[i]
        for sign in (-1.0, 1.0):
            here = [(part, way) for part, mid, way in holes[b] if (mid - centre) * sign > 0]
            if not here:
                continue
            u, sv, _ = np.linalg.svd(np.hstack([way for _, way in here]))
            if np.sum(sv > ROUNDING) < 2:
                out.append(OneWay(wheel, tuple(float(x) + 0.0 for x in sign * d),  # type: ignore[arg-type]
                                  tuple(dict.fromkeys(part for part, _ in here)),
                                  _direction(u[:, 0] @ e), _direction(u[:, 1] @ e)))
    return Bearings(out, len(wheels), sum(len(h) for h in holes.values()))


def _holds(a_eq: csr_array, g: np.ndarray) -> np.ndarray:
    """The directions across the axle that a hole whose velocity is `g` (two rows across the axle) cannot move along
    while `a_eq` holds: both (the identity), the one square to the line it moves along, or none (two columns, one
    or none)."""
    def most(c: np.ndarray) -> np.ndarray:
        """The hole's velocity furthest along c, each of its two components within 1."""
        r = linprog(-(c @ g), A_ub=np.vstack([g, -g]), b_ub=np.ones(4), A_eq=a_eq, b_eq=np.zeros(a_eq.shape[0]),
                    bounds=(None, None), method="highs")
        if r.status != 0:
            raise RuntimeError(f"bearings: {r.message}")
        return g @ r.x

    v = most(np.array([1.0, 0.0]))
    if np.linalg.norm(v) <= ROUNDING:
        v = most(np.array([0.0, 1.0]))
    if np.linalg.norm(v) <= ROUNDING:
        return np.eye(2)
    n = np.array([-v[1], v[0]]) / np.linalg.norm(v)
    return np.zeros((2, 0)) if n @ most(n) > ROUNDING else n.reshape(2, 1)


def _direction(v: np.ndarray) -> tuple[float, float, float]:
    """`v` turned so that its largest component is positive, as `_line` turns a line's direction."""
    if v[int(np.argmax(np.abs(v)))] < 0:
        v = -v
    return tuple(float(x) + 0.0 for x in np.round(v, 9))  # type: ignore[return-value]
