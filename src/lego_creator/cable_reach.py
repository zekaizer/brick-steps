"""Whether each device's cable reaches its hub port (`0 !LC PORT` lines), from the placed model.

The cable runs from where it leaves the device (cables.CABLE_EXIT, else the part's origin) to the hub's
socket for the port (cables.HUB_PORT_POINTS). The path is the shortest way that stays outside the hub's
bounding box; every other part is ignored, so it is a lower bound for the cable a real build needs. The plug
is counted as cable, which makes the margin a little smaller than it is.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass

from .cables import CABLE_EXIT, HUB_PARTS, HUB_PORT_POINTS
from .geometry import Solid, apply
from .ldraw import parse
from .motion import parse_turns
from .ports import DEVICES, parse_ports

Vec = tuple[float, float, float]
LDU_PER_MM = 2.5

# Wire length in mm by device kind (ports.DEVICES), from LEGO Education's SPIKE Prime technical specification
# sheets; sources in the ldraw-spike skill (spike-parts.md). None: no published length.
CABLE_MM: dict[str, float | None] = {
    "large_motor": 250, "medium_motor": 250, "color_sensor": 250, "distance_sensor": 250, "force_sensor": 250,
    "lms_esp32": None,
}


@dataclass(frozen=True)
class Reach:
    port: str
    part: str
    role: str
    kind: str | None  # None when the part is not a hub device
    device: str | None  # label of the placed device; None when the model has fewer of it than PORT lines
    exit_known: bool  # False: the cable is taken to leave from the part's origin
    straight: float | None  # LDU from the cable exit to the socket
    path: float | None  # LDU around the hub's box
    length: float | None  # LDU of cable; None when unknown
    turns: tuple[str, ...] = ()  # submodels between the hub and the device that declare 0 !LC TURN

    @property
    def margin(self) -> float | None:
        return None if self.length is None or self.path is None else self.length - self.path


@dataclass(frozen=True)
class Cables:
    hub: str | None  # label of the hub the sockets belong to; None when the model has none
    reaches: tuple[Reach, ...]


def cable_reach(text: str, parts: Sequence[tuple[str, Solid]]) -> Cables:
    """Every PORT line of the .mpd `text`, with `parts` its placed parts as (submodel instance path, part).

    The n-th PORT line naming a part belongs to the n-th placement of that part in the same submodel, in each
    place the submodel is used. The first hub in the model holds the sockets.
    """
    doc = parse(text)
    main = doc.main.name
    assignments, _ = parse_ports(doc)
    turning = {t.submodel for t in parse_turns(doc)[0]}
    hub = next(((instance, p) for instance, p in parts if p.part in HUB_PARTS), None)
    hub_chain = _chain(hub[0], main) if hub else ()
    placed: dict[str, list[Solid]] = {}
    for instance, p in parts:
        placed.setdefault(instance, []).append(p)
    instances: dict[str, list[str]] = {}
    for instance in placed:
        instances.setdefault(_chain(instance, main)[-1], []).append(instance)

    reaches = []
    used: dict[tuple[str, str], int] = {}
    for a in assignments:
        k = used.get((a.submodel, a.part), 0)
        used[(a.submodel, a.part)] = k + 1
        kind = DEVICES.get(a.part)
        mm = CABLE_MM.get(kind) if kind else None
        length = None if mm is None else mm * LDU_PER_MM
        for instance in instances.get(a.submodel) or [None]:
            devices = [p for p in placed.get(instance, []) if p.part == a.part] if instance is not None else []
            if k >= len(devices):
                reaches.append(Reach(a.port, a.part, a.role, kind, None, a.part in CABLE_EXIT, None, None, length))
                continue
            device = devices[k]
            exit = apply(device.rot, device.pos, CABLE_EXIT.get(a.part, (0, 0, 0)))
            turns = tuple(n for n in _chain(instance, main) if n in turning and n not in hub_chain)
            straight = path = None
            if hub and a.port in HUB_PORT_POINTS:
                h = hub[1]
                straight = math.dist(exit, apply(h.rot, h.pos, HUB_PORT_POINTS[a.port]))
                lo, hi = h.shapes.box(h.name)
                path = _around(_local(h, exit), HUB_PORT_POINTS[a.port], lo, hi)
            reaches.append(Reach(a.port, a.part, a.role, kind, device.label, a.part in CABLE_EXIT, straight, path,
                                 length, turns))
    return Cables(hub[1].label if hub else None, tuple(reaches))


def _chain(instance: str, main: str) -> tuple[str, ...]:
    """Submodel names from the main model down to the one an instance path such as `a.ldr#3/b.ldr#0/` places."""
    return (main, *(step.rsplit("#", 1)[0] for step in instance.split("/") if step))


def _local(p: Solid, q: Vec) -> Vec:
    d = [q[r] - p.pos[r] for r in range(3)]
    return tuple(sum(p.rot[r][c] * d[r] for r in range(3)) for c in range(3))  # type: ignore[return-value]


EDGE_SAMPLES = 20  # points along each edge of the box, besides the ends' nearest points
GRAZE = 1.0  # a path may cut this far into the box, so that a socket on its face can start one


def _around(a: Vec, b: Vec, lo: Sequence[float], hi: Sequence[float]) -> float:
    """Shortest path from a to b outside the box lo..hi, through points on the box's edges."""
    if not _blocked(a, b, lo, hi):
        return math.dist(a, b)
    nodes = [a, b]
    for i in range(3):
        j, k = [x for x in range(3) if x != i]
        for cj in (lo[j], hi[j]):
            for ck in (lo[k], hi[k]):
                along = [lo[i] + (hi[i] - lo[i]) * s / EDGE_SAMPLES for s in range(EDGE_SAMPLES + 1)]
                along += [min(max(e[i], lo[i]), hi[i]) for e in (a, b)]
                for t in along:
                    q = [0.0, 0.0, 0.0]
                    q[i], q[j], q[k] = t, cj, ck
                    nodes.append(tuple(q))
    best = [math.inf] * len(nodes)
    best[0] = 0.0
    done = [False] * len(nodes)
    queue = [(0.0, 0)]
    while queue:
        d, n = heapq.heappop(queue)
        if done[n]:
            continue
        if n == 1:
            return d
        done[n] = True
        for m in range(len(nodes)):
            if done[m]:
                continue
            step = d + math.dist(nodes[n], nodes[m])
            if step < best[m] and not _blocked(nodes[n], nodes[m], lo, hi):
                best[m] = step
                heapq.heappush(queue, (step, m))
    return math.inf


def _blocked(p: Vec, q: Vec, lo: Sequence[float], hi: Sequence[float]) -> bool:
    """The segment p..q runs through the box lo..hi shrunk by GRAZE."""
    t0, t1 = 0.0, 1.0
    for i in range(3):
        d, a, b = q[i] - p[i], lo[i] + GRAZE, hi[i] - GRAZE
        if abs(d) < 1e-9:
            if not a < p[i] < b:
                return False
            continue
        ta, tb = sorted(((a - p[i]) / d, (b - p[i]) / d))
        t0, t1 = max(t0, ta), min(t1, tb)
        if t0 >= t1:
            return False
    return True
