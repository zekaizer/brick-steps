"""Measure LDraw parts and models before placing or reviewing them. Part geometry is lego_creator.geometry.

    uv run python scripts/ldraw_measure.py bbox PART...       bounding box of each part
    uv run python scripts/ldraw_measure.py holes PART         numbered holes (or the shaft of a pin or axle): kind, axis,
                                                              centre and span, the joints `place` takes
    uv run python scripts/ldraw_measure.py slice PART AXIS LO HI   bounding box of the geometry between LO and HI
    uv run python scripts/ldraw_measure.py profile PART [AXIS]     width along a wheel's axis (Z) ring by ring, and
                                                                   its hub, where a bush on the axle stops it
    uv run python scripts/ldraw_measure.py overlap SLUG       placed parts whose boxes intersect
    uv run python scripts/ldraw_measure.py pins SLUG          pins and axles that share a hole
    uv run python scripts/ldraw_measure.py axles SLUG         axles that stop at a face or can slide out of their bearings; gears that
                                                              can come off or have play
    uv run python scripts/ldraw_measure.py balance SLUG       rough centre of gravity against the floor contacts
    uv run python scripts/ldraw_measure.py clearance SLUG [between | X0 X1 Z0 Z1]   lowest point of each part
                                                              over the region, and its height above the floor
    uv run python scripts/ldraw_measure.py balance-motion SLUG   balance with each 0 !LC TURN sub-assembly turned
                                                              through its range, alone and all together
    uv run python scripts/ldraw_measure.py access SLUG        parts in the room the hub's buttons, USB port and used
                                                              port sockets need
    uv run python scripts/ldraw_measure.py steps SLUG [MAX]   parts per instruction step, steps above MAX (10)
    uv run python scripts/ldraw_measure.py line SLUG X Y Z AXIS   holes on that line as LABEL:J with their spans, pins on it
    uv run python scripts/ldraw_measure.py where SLUG LABEL...    model position and box of parts a report named
    uv run python scripts/ldraw_measure.py place SLUG PART [--hole I] (--to LABEL:J | --at X Y Z --axis A [--in SUB])
            [--along D | --flush +|- | --face +|-] [--rot NAME] [--color C]
                                                              type 1 lines that put joint I on joint J's line
    uv run python scripts/ldraw_measure.py assembly SLUG      parts with nothing to hold them yet, pins that
                                                              cannot be pushed in, parts that cannot slide on
    uv run python scripts/ldraw_measure.py joints SLUG        parts joined to nothing, hinges no 0 !LC TURN declares,
                                                              parts held by a single joint
    uv run python scripts/ldraw_measure.py gears SLUG         meshes, idle and jammed gears, each motor's trains
    uv run python scripts/ldraw_measure.py tracks SLUG        per tread loop: wheels, loop, links, slack, wheels
                                                              that run into each other, parts in the tread band
    uv run python scripts/ldraw_measure.py cables SLUG        per hub port: device, distance to the socket, path
                                                              around the hub, cable length, margin

Parts are looked up in ldraw/ and custom/. `overlap` compares axis-aligned boxes, so it reports
candidates to look at, not proven collisions. Use `slice` on the larger part to see whether its
geometry really reaches the other one. Pins, axles and bushes are skipped because they sit inside
other parts on purpose, and so are pairs that mesh (tread on sprocket). `pins` reports two pins or
axles on the same line whose lengths overlap, which means both are drawn in one hole.

SLUG may also be a path to an .mpd file. `axles`, `assembly` and `balance` read real geometry, but
they know nothing of friction, flex or fingers: they point at places to look at, as `overlap` does.
`assembly` follows the instruction steps: a part may rest only on parts of earlier or the same
step, and a pin or axle is pushed in along its own axis, so one of its ends needs a clear line out
past every part placed before it. `balance` weighs parts from a rough table and is an estimate.
`joints` and `gears` (lego_creator.joints) join parts through their holes and studs: they cannot
tell a tight pin from a loose one, or see a part held only by being pressed between others.
"""
from __future__ import annotations

import functools
import math
import sys
from dataclasses import dataclass
from pathlib import Path

from lego_creator import joints
from lego_creator import clearance
from lego_creator.cable_reach import LDU_PER_MM, cable_reach
from lego_creator.tracks import tracks
from lego_creator.geometry import (
    AXLES,
    BANDS,
    BUSHES,
    CONNECTORS,
    GEARS,
    IDENTITY,
    STOP_AT_PLUS_X,
    Matrix,
    Shapes,
    Solid,
    apply,
    box,
    compose,
    first_blocker,
    refs,
)
from lego_creator import placement
from lego_creator.placement import Joint, Refusal, join_note, off_grid, place, type1

ROOT = Path(__file__).resolve().parents[1]
ROOTS = (ROOT / "ldraw", ROOT / "custom")
SHAPES = Shapes(ROOTS)
find, points, triangles, hole_list = SHAPES.find, SHAPES.points, SHAPES.triangles, SHAPES.holes
# Rough weights in grams; any other part is weighed by its box, beams by their holes.
GRAMS = {"45601c01": 155, "54675": 55, "54675c01": 58, "54696p01": 38, "54696p01c01": 41, "37308c01": 15,
         "37316c01": 20, "37312c01": 15, "39794": 7, "39790": 10, "39369": 20, "64179": 4, "15458": 6, "11954": 6,
         "24119": 4, "41751": 8, "41749": 4, "41750": 4, "3738": 2.5, "39789": 3, "44375b": 4, "32498": 3,
         "46372": 2, "18938": 12, "18939": 8, "57518": 1.2, "57519": 4}
BEAM_HOLES = {"32523": 3, "32316": 5, "32524": 7, "40490": 9, "32525": 11, "41239": 13, "32278": 15}
# Pairs that mesh by design and always intersect as boxes.
MESHING = {frozenset(("57518", "57519")), frozenset(("57518",))}  # tread on sprocket, tread link on its neighbour


def fmt(lo: list[float], hi: list[float]) -> str:
    return " ".join(f"{a}[{lo[i]:.0f},{hi[i]:.0f}]" for i, a in enumerate("XYZ"))


def cmd_bbox(parts: list[str]) -> None:
    for part in parts:
        pts = points(part + ".dat")
        print(f"{part:14}", fmt(*box(pts)) if pts else "not found")


def cmd_slice(part: str, axis: str, lo: str, hi: str) -> None:
    i = "XYZ".index(axis.upper())
    pts = [p for p in points(part + ".dat") if float(lo) <= p[i] <= float(hi)]
    print(fmt(*box(pts)) if pts else "no geometry in that range")


HUB_RADIUS = 12  # a bush, half bush or axle joiner on the axle reaches this far from it


def _radial(part: str, axis: str) -> list[tuple[float, float]]:
    """(distance from the axis through the part's origin, position along it) of each point."""
    i = "XYZ".index(axis.upper())
    j, k = (n for n in range(3) if n != i)
    return [(math.hypot(p[j], p[k]), p[i]) for p in points(part)]


def hub_span(part: str, axis: str = "Z") -> tuple[int, int]:
    """Where along its axis a spacer on the axle meets the part. A wheel's box can be wider than this."""
    along = [a for r, a in _radial(part, axis) if r < HUB_RADIUS]
    return round(min(along)), round(max(along))


def profile(part: str, axis: str = "Z") -> list[tuple[int, int, int, int]]:
    """(r from, r to, lo, hi): the part's extent along its axis, ring by ring in 2 LDU steps, equal rings merged.

    Read from the part's vertices, so a ring with no vertex in it is left out.
    """
    pts = _radial(part, axis)
    rings: list[tuple[int, int, int, int]] = []
    for r0 in range(0, int(max(r for r, _ in pts)) + 2, 2):
        along = [a for r, a in pts if r0 <= r < r0 + 2]
        if not along:
            continue
        lo, hi = round(min(along)), round(max(along))
        if rings and rings[-1][1] == r0 and rings[-1][2:] == (lo, hi):
            rings[-1] = (rings[-1][0], r0 + 2, lo, hi)
        else:
            rings.append((r0, r0 + 2, lo, hi))
    return rings


def cmd_profile(part: str, axis: str = "Z") -> None:
    lo, hi = hub_span(part + ".dat", axis)
    print(f"hub (r < {HUB_RADIUS}, where a spacer on the axle meets it): {axis} {lo}..{hi}, {hi - lo} wide")
    for r0, r1, lo, hi in profile(part + ".dat", axis):
        print(f"r {r0:3}..{r1:<3} {axis} {lo}..{hi}  ({hi - lo} wide)")


def cmd_holes(part: str) -> None:
    for j in part_joints(part):
        print(f"{j.index:3}  {j.describe()}")


def model_text(target: str) -> str:
    """The .mpd text of a model slug, or of a file path ending in .mpd."""
    path = Path(target)
    if path.suffix == ".mpd" and path.is_file():
        return path.read_text(encoding="utf-8")
    return (ROOT / "models" / target / "model.mpd").read_text(encoding="utf-8")


def placed_parts(slug: str):
    """(path, part, matrix, position) of every part in the model, submodels flattened."""
    text = model_text(slug)
    blocks: dict[str, str] = {}
    name = None
    for line in text.splitlines():
        t = line.split(None, 2)
        if t[:2] == ["0", "FILE"]:
            name = t[2].strip().lower()
            blocks[name] = ""
        elif name:
            blocks[name] += line + "\n"

    def walk(sub: str, m: Matrix, t: tuple[float, float, float], path: str):
        for k, (pos, n, child) in enumerate(refs(blocks[sub])):
            world, at, key = compose(m, n), apply(m, t, pos), child.lower()
            if key in blocks:
                yield from walk(key, world, at, f"{path}{key}#{k}/")
            else:
                yield f"{path}{key.removesuffix('.dat')}#{k}", key, world, at

    yield from walk(next(iter(blocks)), IDENTITY, (0, 0, 0), "")


def cmd_overlap(slug: str, tolerance: float = 2.0) -> None:
    placed = []
    for label, key, world, at in placed_parts(slug):
        part = key.removesuffix(".dat")
        pts = points(key)
        if part in CONNECTORS or not pts:
            continue
        placed.append((label, None, part, box([apply(world, at, p) for p in pts])))
    hits = 0
    for i, (a, pa, ka, (alo, ahi)) in enumerate(placed):
        for b, pb, kb, (blo, bhi) in placed[i + 1:]:
            if frozenset((ka, kb)) in MESHING:
                continue
            depth = [min(ahi[k], bhi[k]) - max(alo[k], blo[k]) for k in range(3)]
            if min(depth) > tolerance:
                hits += 1
                print(f"{a}  x  {b}  overlap " + " ".join(f"{ax}{d:.0f}" for ax, d in zip("XYZ", depth)))
    print(f"{hits} candidate overlap(s) deeper than {tolerance:g} LDU among {len(placed)} parts")


def cmd_pins(slug: str, tolerance: float = 1.0) -> None:
    lines: dict[tuple, list] = {}
    for label, key, world, at in placed_parts(slug):
        part = key.removesuffix(".dat")
        pts = points(key)
        if part not in CONNECTORS or part in BUSHES or not pts:
            continue
        axis = [abs(world[i][0]) for i in range(3)]  # pins and axles are modelled along local X
        i = axis.index(max(axis))
        lo, hi = box(pts)
        ends = sorted(at[i] + world[i][0] * x for x in (lo[0], hi[0]))
        line = (i, *(round(at[k]) for k in range(3) if k != i))
        lines.setdefault(line, []).append((ends, label))
    hits = 0
    for (i, *rest), segs in lines.items():
        for j, ((a0, a1), a) in enumerate(segs):
            for (b0, b1), b in segs[j + 1:]:
                if min(a1, b1) - max(a0, b0) > tolerance:
                    hits += 1
                    print(f"{a}  x  {b}  along {'XYZ'[i]} at {tuple(rest)}: {max(a0, b0):.0f}..{min(a1, b1):.0f}")
    print(f"{hits} pin or axle pair(s) sharing a hole")


@dataclass(eq=False)
class Placed(Solid):
    levels: tuple[tuple[str, int], ...]  # (sub-assembly instance, step in it) from the main model down
    ground: bool


def _blocks(text: str) -> dict[str, list[str]]:
    blocks: dict[str, list[str]] = {}
    name = None
    for line in text.splitlines():
        t = line.split(None, 2)
        if t[:2] == ["0", "FILE"]:
            name = t[2].strip().lower()
            blocks[name] = []
        elif name:
            blocks[name].append(line)
    return blocks


def placements(text: str) -> list[Placed]:
    """Every part with its instruction step at each sub-assembly level, sub-assemblies flattened."""
    blocks = _blocks(text)
    grounds = {n for n, lines in blocks.items() if any(line.split()[:3] == ["0", "!LC", "GROUND"] for line in lines)}
    out: list[Placed] = []

    def walk(sub: str, m: Matrix, t: tuple[float, float, float], path: str, levels: tuple, ground: bool) -> None:
        step, k = 1, 0
        for line in blocks[sub]:
            tok = line.split(None, 14)
            if tok[:2] == ["0", "STEP"]:
                step += 1
            elif len(tok) == 15 and tok[0] == "1":
                v = [float(x) for x in tok[2:14]]
                n = (tuple(v[3:6]), tuple(v[6:9]), tuple(v[9:12]))
                child = tok[14].strip().lower()
                world, at, here = compose(m, n), apply(m, t, tuple(v[:3])), levels + ((path, step),)
                if child in blocks:
                    walk(child, world, at, f"{path}{child}#{k}/", here, ground or child in grounds)
                else:
                    part = child.removesuffix(".dat")
                    out.append(Placed(f"{path}{part}#{k}", part, child, world, at, SHAPES, here, ground))
                k += 1

    main = next(iter(blocks))
    walk(main, IDENTITY, (0, 0, 0), "", (), main in grounds)
    return out


def _before(q: Placed, p: Placed, same_step: bool) -> bool:
    """q is placed before p while p's sub-assembly is built (or in the same step when same_step)."""
    n = len(p.levels) - 1
    if len(q.levels) <= n or q.levels[:n] != p.levels[:n] or q.levels[n][0] != p.levels[n][0]:
        return False
    return q.levels[n][1] < p.levels[n][1] or (same_step and q.levels[n][1] == p.levels[n][1])


def _touch(a: tuple[list[float], list[float]], b: tuple[list[float], list[float]], gap: float = 1.0) -> bool:
    return all(a[0][i] - gap <= b[1][i] and b[0][i] - gap <= a[1][i] for i in range(3))


def _blocker(parts: list[Placed], i: int, pj: float, pk: float, start: float, d: int, skip=()) -> str | None:
    hit = first_blocker(parts, i, pj, pk, start, d, skip=skip)
    return hit.label if hit else None


def _pinned(g: Placed, i: int, axle: Placed, ps: list[Placed]) -> bool:
    """A pin or axle beside `axle` runs through the gear and on into another part, so the gear cannot slide."""
    j, k = [x for x in range(3) if x != i]
    lo, hi = g.box
    for q in ps:
        if q is axle or q.part not in CONNECTORS or q.part in BUSHES or q.axis(0) != i:
            continue
        if not (lo[j] < q.pos[j] < hi[j] and lo[k] < q.pos[k] < hi[k]):
            continue
        if (q.pos[j] - axle.pos[j]) ** 2 + (q.pos[k] - axle.pos[k]) ** 2 < 16:
            continue
        e0, e1 = q.ends(i)
        if e1 <= lo[i] or e0 >= hi[i]:
            continue
        for a, b in ((e0, lo[i]), (hi[i], e1)):
            if b - a < 4:
                continue
            point = [0.0] * 3
            point[i], point[j], point[k] = (a + b) / 2, q.pos[j], q.pos[k]
            if any(r is not g and r is not q and all(r.box[0][x] <= point[x] <= r.box[1][x] for x in range(3)) for r in ps):
                return True
    return False


def _axle_slide(text: str, ps: list[Placed]) -> list[tuple[str, ...]]:
    """("axle-free", axle, side, bearings) and ("axle-play", axle, side, bearings, detail) for an axle that turns
    in round holes: the axle and everything locked to it slide together, so they need a stop on each side that is
    not part of them."""
    s = joints.structure(joints.load(text, SHAPES))
    by_label = {p.label: p for p in ps}
    out: list[tuple[str, ...]] = []
    seen: set[int] = set()
    for a in ps:
        i = a.axis(0)
        if a.part not in AXLES or i is None or a.label not in s.group:
            continue
        g = s.group[a.label]
        bearings = sorted({jt.b for jt in s.joints if jt.a == a.label and jt.kind == joints.AXLE_ROUND
                           and s.group.get(jt.b) != g})
        if not bearings or g in seen:
            continue
        seen.add(g)
        j, k = [x for x in range(3) if x != i]
        pj, pk = a.pos[j], a.pos[k]
        members = {m for m in s.members[g] if m in by_label}
        # The axle's own ends meet what is on its line; a bush or gear meets what is around it too.
        ends: list[tuple[float, float]] = []
        rims: list[tuple[float, float]] = []
        for m in (by_label[m] for m in members):
            if m.part in AXLES and m.axis(0) == i:
                e0, e1 = m.ends(i)
                ends.append((e0, e1))
                if m.part in STOP_AT_PLUS_X:
                    rims.append((e1 - 2, e1) if m.rot[i][0] > 0 else (e0, e0 + 2))
            else:
                rims += m.material(i, pj, pk, 8)
        if not rims and not ends:
            continue
        others = [q for q in ps if q.label not in members and q.part not in BANDS
                  and q.box[0][j] - 12 <= pj <= q.box[1][j] + 12 and q.box[0][k] - 12 <= pk <= q.box[1][k] + 12]
        near = [(o0, o1, q.label) for q in others for o0, o1 in q.material(i, pj, pk, 8)]
        around = [(o0, o1, q.label) for q in others for o0, o1 in q.material(i, pj, pk, 12)]
        axis = "XYZ"[i]
        for sign in (-1, 1):
            gaps = []
            for faces, stops in ((ends, near), (rims, around)):
                for c0, c1 in faces:
                    face = c1 if sign > 0 else c0
                    gaps += [(o0 - face if sign > 0 else face - o1, label) for o0, o1, label in stops
                             if (o0 >= face - 0.5 if sign > 0 else o1 <= face + 0.5)]
            side = f"{'+' if sign > 0 else '-'}{axis}"
            if not gaps:
                out.append(("axle-free", a.label, side, " ".join(bearings)))
            elif (gap := min(gaps))[0] > 1.5:
                out.append(("axle-play", a.label, side, " ".join(bearings), f"{gap[0]:.0f} LDU to {gap[1]}"))
    return out


def axle_report(text: str) -> list[tuple[str, ...]]:
    """("touches-only", axle, part) when an axle end only meets a part's face; ("gear-free", gear, side, axle)
    when nothing on the axle stops the gear on that side, so it can come off; ("gear-play", gear, side, axle,
    detail) when the nearest stop on that side is more than 1.5 LDU away. Rubber bands are no stop, and a gear
    pinned to a neighbour through its own pin holes is held. An axle that turns in round holes is checked the
    same way with everything locked to it (`_axle_slide`)."""
    ps = placements(text)
    out: list[tuple[str, ...]] = _axle_slide(text, ps)
    for a in ps:
        i = a.axis(0)
        if a.part not in AXLES or i is None:
            continue
        j, k = [x for x in range(3) if x != i]
        pj, pk = a.pos[j], a.pos[k]
        s0, s1 = a.ends(i)
        near = []
        for q in ps:
            if q is a or (q.part in CONNECTORS and q.part not in BUSHES):
                continue
            lo, hi = q.box
            if lo[j] - 12 <= pj <= hi[j] + 12 and lo[k] - 12 <= pk <= hi[k] + 12 and hi[i] >= s0 - 2 and lo[i] <= s1 + 2:
                near.append(q)
        axis = "XYZ"[i]
        for q in near:
            if q.part in GEARS | BUSHES:
                continue
            for c0, c1 in q.material(i, pj, pk, 8):
                if -1 <= min(c1, s1) - max(c0, s0) <= 1:
                    out.append(("touches-only", a.label, f"{q.label} {axis} {c0:.0f}..{c1:.0f}, axle {s0:.0f}..{s1:.0f}"))
        stop = None
        if a.part in STOP_AT_PLUS_X:
            stop = s1 if a.rot[i][0] > 0 else s0
        for g in near:
            if g.part not in GEARS or _pinned(g, i, a, ps):
                continue
            others = [(o0, o1, o.label) for o in near if o is not g and o.part not in BANDS
                      for o0, o1 in o.material(i, pj, pk, 12)]
            for c0, c1 in g.material(i, pj, pk, 8):
                if min(c1, s1) - max(c0, s0) <= 1:
                    continue
                for face, sign in ((c0, -1), (c1, 1)):
                    if stop is not None and abs(stop - face) <= 4:
                        continue
                    gaps = [(max(o0 - face, 0) if sign > 0 else max(face - o1, 0), label) for o0, o1, label in others
                            if (o1 >= face + 0.5 if sign > 0 else o0 <= face - 0.5)]
                    side = f"{'+' if sign > 0 else '-'}{axis}"
                    if not gaps:
                        out.append(("gear-free", g.label, side, a.label))
                    elif (gap := min(gaps))[0] > 1.5:
                        out.append(("gear-play", g.label, side, a.label, f"{gap[0]:.0f} LDU to {gap[1]}"))
    return out


def _mass(p: Placed) -> float:
    if p.part in GRAMS:
        return GRAMS[p.part]
    if p.part in BEAM_HOLES:
        return 0.23 * BEAM_HOLES[p.part]
    lo, hi = box(points(p.name)) if points(p.name) else ([0.0] * 3, [0.0] * 3)
    return min(20.0, 1.5e-5 * (hi[0] - lo[0]) * (hi[1] - lo[1]) * (hi[2] - lo[2]))


def _hull(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def balance_report(text: str) -> dict:
    """Rough mass and centre of gravity (x, z) against the hull of the lowest points of `0 !LC GROUND` parts."""
    ps = placements(text)
    total = sum(_mass(p) for p in ps)
    cg = (sum(_mass(p) * p.pos[0] for p in ps) / total, sum(_mass(p) * p.pos[2] for p in ps) / total)
    ground = [p for p in ps if p.ground]
    floor = max((p.box[1][1] for p in ground), default=0.0)
    hull = _hull([(v[0], v[2]) for p in ground for v in p.points if v[1] >= floor - 2])
    margin = float("-inf")
    if len(hull) >= 3:
        margin = float("inf")
        for (x0, z0), (x1, z1) in zip(hull, hull[1:] + hull[:1]):
            length = ((x1 - x0) ** 2 + (z1 - z0) ** 2) ** 0.5
            margin = min(margin, ((x1 - x0) * (cg[1] - z0) - (z1 - z0) * (cg[0] - x0)) / length)
    return {"mass": total, "cg": cg, "floor": floor, "support": hull, "margin": margin, "inside": margin > 0}


def step_sizes(text: str) -> list[tuple[str, int, int]]:
    out = []
    for name, lines in _blocks(text).items():
        step, count = 1, 0
        for line in lines:
            tok = line.split()
            if tok[:2] == ["0", "STEP"]:
                if count:
                    out.append((name, step, count))
                step, count = step + 1, 0
            elif tok[:1] == ["1"]:
                count += 1
        if count:
            out.append((name, step, count))
    return out


def assembly_report(text: str) -> list[tuple[str, ...]]:
    """("floating", part, detail), ("pin-blocked", pin, detail) and ("no-slide", part, detail) by instruction step."""
    ps = placements(text)
    out: list[tuple[str, ...]] = []
    first: dict[str, int] = {}
    for p in ps:
        inst, step = p.levels[-1]
        first[inst] = min(first.get(inst, step), step)
    units: dict[str, list[Placed]] = {}
    for p in ps:
        for n in range(len(p.levels) - 1):
            units.setdefault(p.levels[n + 1][0], []).append(p)
    for p in ps:
        inst, step = p.levels[-1]
        if step == first[inst]:
            continue
        if not any(q is not p and _before(q, p, True) and _touch(q.box, p.box) for q in ps):
            out.append(("floating", p.label, f"step {step}: touches nothing placed by then"))
    for unit, members in units.items():
        ref = members[0]
        n = next(x for x in range(len(ref.levels)) if ref.levels[x + 1][0] == unit)
        parent, step = ref.levels[n]
        if step == first.get(parent, step):
            continue
        names = {m.label for m in members}
        others = [q for q in ps if q.label not in names and len(q.levels) > n and q.levels[:n] == ref.levels[:n]
                  and q.levels[n][0] == parent and q.levels[n][1] <= step]
        if not any(_touch(q.box, m.box) for q in others for m in members):
            out.append(("floating", unit.rstrip("/"), f"step {step}: the sub-assembly touches nothing placed by then"))
    for p in ps:
        i = p.axis(0)
        if p.part not in CONNECTORS or p.part in BUSHES or i is None:
            continue
        j, k = [x for x in range(3) if x != i]
        s0, s1 = p.ends(i)
        earlier = [q for q in ps if q is not p and _before(q, p, False)]
        hits = [_blocker(earlier, i, p.pos[j], p.pos[k], s1, 1), _blocker(earlier, i, p.pos[j], p.pos[k], s0, -1)]
        if all(hits):
            out.append(("pin-blocked", p.label, f"step {p.levels[-1][1]}: +{'XYZ'[i]} {hits[0]}, -{'XYZ'[i]} {hits[1]}"))
    for p in ps:
        if p.part in CONNECTORS:
            continue
        holes = {}
        for (pos, axis), _ in hole_list(p.name):
            w = apply(p.rot, p.pos, pos)
            i = "XYZ".index(axis)
            vec = [abs(p.rot[r][i]) for r in range(3)]
            wi = vec.index(max(vec))
            if vec[wi] > 0.999:
                holes.setdefault(wi, set()).add((round(w[0], 1), round(w[1], 1), round(w[2], 1)))
        for i, centres in holes.items():
            j, k = [x for x in range(3) if x != i]
            # Only pins already in place force the part to slide on; pins of the same step go in after it.
            pins = [q for q in ps if q.part in CONNECTORS and q.part not in BUSHES and q.axis(0) == i
                    and _before(q, p, False)
                    and any(abs(q.pos[j] - c[j]) < 1 and abs(q.pos[k] - c[k]) < 1 for c in centres)]
            if not pins:
                continue
            on_line = {q.label for q in ps if q.part in CONNECTORS and q.axis(0) == i
                       and any(abs(q.pos[j] - c[j]) < 1 and abs(q.pos[k] - c[k]) < 1 for c in centres)}
            earlier = [q for q in ps if q is not p and _before(q, p, False)]
            blocked = []
            for d in (1, -1):
                face = p.box[1][i] if d > 0 else p.box[0][i]
                hit = next((b for c in centres if (b := _blocker(earlier, i, c[j], c[k], face, d, on_line))), None)
                blocked.append(hit)
            if all(blocked):
                out.append(("no-slide", p.label, f"step {p.levels[-1][1]}: onto pins along {'XYZ'[i]}, "
                                                 f"+{'XYZ'[i]} {blocked[0]}, -{'XYZ'[i]} {blocked[1]}"))
    return out


def where_report(text: str, labels: list[str]) -> list[tuple[str, tuple, tuple, tuple]]:
    """(label, position, box low corner, box high corner) in model coordinates for each label a report printed."""
    by_label = {p.label: p for p in placements(text)}
    out = []
    for label in labels:
        if label not in by_label:
            raise SystemExit(f"no part labelled {label}")
        p = by_label[label]
        out.append((label, tuple(p.pos), *p.box))
    return out


def line_report(text: str, point: tuple[float, float, float], axis: str) -> dict:
    """Holes on the line through `point` along `axis`, as (LABEL:J, low, high) the way `place --to` names them,
    and the pins or axles already on it."""
    ps = placements(text)
    i = "XYZ".index(axis.upper())
    j, k = [x for x in range(3) if x != i]
    holes, connectors = [], []
    for p in ps:
        if p.part in CONNECTORS and p.part not in BUSHES:
            if p.axis(0) == i and abs(p.pos[j] - point[j]) < 1 and abs(p.pos[k] - point[k]) < 1:
                connectors.append((p.label, *p.ends(i)))
            continue
        for joint in _joints(p.name):
            if abs(abs(p.rot[i][joint.axis]) - 1) > 1e-6:
                continue  # not along this axis, or tilted off it (a tread link around a sprocket)
            w = joint.moved(p.rot, p.pos)
            if abs(w.centre[j] - point[j]) < 1 and abs(w.centre[k] - point[k]) < 1:
                holes.append((f"{p.label}:{joint.index}", *w.span))
    return {"holes": sorted(holes, key=lambda h: h[1]), "connectors": sorted(connectors, key=lambda c: c[1])}


@functools.cache
def _joints(name: str) -> tuple[Joint, ...]:
    return placement.joints(SHAPES, name)


def part_joints(part: str) -> tuple[Joint, ...]:
    return _joints(part + ".dat")


def _ref_in_frame(text: str, label: str) -> tuple[str, str, Matrix, tuple[float, float, float]]:
    """(submodel, file name, matrix, position) of the part a report labelled, in the submodel it sits in."""
    blocks = _blocks(text)
    *path, last = label.split("/")
    frame = path[-1].rsplit("#", 1)[0] if path else next(iter(blocks))
    part, _, k = last.rpartition("#")
    lines = [t for t in (line.split(None, 14) for line in blocks.get(frame, [])) if len(t) == 15 and t[0] == "1"]
    name = lines[int(k)][14].strip().lower() if k.isdigit() and int(k) < len(lines) else None
    if name in blocks and name == part:
        raise Refusal(f"{label} is a submodel, not a part: name a part inside it ({label}/<part>#<n>)")
    if name is None or name.removesuffix(".dat") != part:
        same = [p.label for p in placements(text) if p.part == part]
        found = f"{part} in this model: {', '.join(same)}" if same else f"No {part} in this model"
        raise SystemExit(f"no part labelled {label}. {found} (`where SLUG LABEL` shows where one sits)")
    v = [float(x) for x in lines[int(k)][2:14]]
    return frame, lines[int(k)][14].strip(), (tuple(v[3:6]), tuple(v[6:9]), tuple(v[9:12])), tuple(v[:3])


def _joint(part: str, index: int | None) -> Joint:
    found = part_joints(part)
    if index is None:
        if len(found) == 1:
            return found[0]
        raise Refusal(f"give --hole: {part} has {len(found)} joints (see `holes {part}`)")
    if not 0 <= index < len(found):
        raise Refusal(f"no joint {index} on {part}: it has {len(found)} (see `holes {part}`)")
    return found[index]


def place_report(text: str, part: str, *, hole: int | None = None, to: str | None = None,
                 at: tuple[float, float, float] | None = None, axis: str | None = None, frame: str | None = None,
                 along: float = 0.0, flush: int = 0, face: int = 0, rot: str | None = None, color: str = "16") -> dict:
    """Type 1 lines that put joint `hole` of `part` on joint J of the placed part `to` ("LABEL:J"), or on the line
    through `at` along `axis`, in the coordinates of the submodel the target sits in (`frame` for a point)."""
    joint = _joint(part, hole)
    world = None
    if to is not None:
        label, sep, j = to.rpartition(":")
        if not sep:
            label, j = to, ""
        frame, name, m, pos = _ref_in_frame(text, label)
        ref = _joint(name.lower().removesuffix(".dat"), int(j) if j.isdigit() else None)
        target = ref.moved(m, pos)
        p = next(p for p in placements(text) if p.label == label)
        world = ref.moved(p.rot, p.pos)
    else:
        i = "XYZ".index((axis or "").upper())
        target = Joint("", -1, at, i, None, False, (at[i], at[i]), (True, True))
        frame = frame or next(iter(_blocks(text)))
        if frame == next(iter(_blocks(text))):
            world = target
    note = join_note(joint, target)
    found, skipped = place(joint, target, along=along, flush=flush, face=face, rotation=rot)
    line = line_report(text, world.centre, "XYZ"[world.axis]) if world else None
    return {"joint": joint, "target": target, "frame": frame, "note": note, "skipped": skipped, "line": line,
            "warnings": [w for p in found if (w := off_grid(p, target.axis))],
            "placements": [(p, type1(color, p, part + ".dat")) for p in found]}


def cmd_place(args: list[str]) -> None:
    import argparse
    ap = argparse.ArgumentParser(prog="ldraw_measure.py place")
    ap.add_argument("slug")
    ap.add_argument("part")
    ap.add_argument("--hole", type=int)
    ap.add_argument("--to", help="LABEL:J, a placed part as reports label it and its joint")
    ap.add_argument("--at", nargs=3, type=float)
    ap.add_argument("--axis", choices="XYZ")
    ap.add_argument("--in", dest="frame", help="submodel the --at point is in (default the main model)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--along", type=float, default=0.0)
    g.add_argument("--flush", choices="+-")
    g.add_argument("--face", choices="+-")
    ap.add_argument("--rot")
    ap.add_argument("--color", default="16")
    a = ap.parse_args(args)
    if (a.to is None) == (a.at is None) or (a.at is not None and a.axis is None):
        ap.error("give --to LABEL:J, or --at X Y Z with --axis")
    sign = {"+": 1, "-": -1, None: 0}
    try:
        r = place_report(model_text(a.slug), a.part, hole=a.hole, to=a.to, at=tuple(a.at) if a.at else None,
                         axis=a.axis, frame=a.frame, along=a.along, flush=sign[a.flush], face=sign[a.face],
                         rot=a.rot, color=a.color)
    except Refusal as e:
        sys.exit(f"refused: {e}")
    for w in r["warnings"]:
        print(f"warning: {w}", file=sys.stderr)
    if a.rot:
        print(r["placements"][0][1])
        return
    print(f"target in {r['frame']}: {r['target'].describe()}")
    print(f"{a.part} joint {r['joint'].index}: {r['joint'].describe()}")
    if r["note"]:
        print(f"note: {r['note']}")
    for p, line in r["placements"]:
        print(f"{p.rotation:32} {line}")
    for s in r["skipped"]:
        print(f"skipped  {s}")
    if r["line"]:
        for label, lo, hi in r["line"]["holes"]:
            print(f"on line  hole {label}  {lo:.0f}..{hi:.0f}")
        for label, lo, hi in r["line"]["connectors"]:
            print(f"on line  pin  {label} {lo:.0f}..{hi:.0f}")


def cmd_axles(target: str) -> None:
    report = axle_report(model_text(target))
    for w in report:
        print("  ".join(w))
    print(f"{len(report)} axle finding(s)")


def cmd_balance(target: str) -> None:
    b = balance_report(model_text(target))
    print(f"mass about {b['mass']:.0f} g, centre of gravity x {b['cg'][0]:.0f} z {b['cg'][1]:.0f}, floor y {b['floor']:.0f}")
    print("floor contacts (x, z): " + " ".join(f"({x:.0f}, {z:.0f})" for x, z in b["support"]))
    state = "inside" if b["inside"] else "OUTSIDE"
    print(f"centre of gravity is {state} the contacts, {b['margin']:.0f} LDU from the nearest edge")


def cmd_steps(target: str, most: str = "10") -> None:
    sizes = step_sizes(model_text(target))
    big = [s for s in sizes if s[2] > int(most)]
    for name, step, count in big:
        print(f"{name} step {step}: {count} parts")
    print(f"{len(sizes)} steps, {len(big)} above {most} parts")


def cmd_line(target: str, x: str, y: str, z: str, axis: str) -> None:
    report = line_report(model_text(target), (float(x), float(y), float(z)), axis)
    for label, lo, hi in report["holes"]:
        print(f"hole  {label}  {axis.upper()} {lo:.0f}..{hi:.0f}")
    for label, lo, hi in report["connectors"]:
        print(f"pin   {label}  {axis.upper()} {lo:.0f}..{hi:.0f}")
    print(f"{len(report['holes'])} hole(s) on the line, {len(report['connectors'])} pin(s) or axle(s) on it")


def cmd_where(target: str, *labels: str) -> None:
    for label, at, lo, hi in where_report(model_text(target), list(labels)):
        span = " ".join(f"{a}{l:.0f}..{h:.0f}" for a, l, h in zip("XYZ", lo, hi))
        print(f"{label}  at {at[0]:.0f} {at[1]:.0f} {at[2]:.0f}  box {span}")


def cmd_assembly(target: str) -> None:
    report = assembly_report(model_text(target))
    for w in report:
        print("  ".join(w))
    print(f"{len(report)} assembly finding(s)")


def cmd_joints(target: str) -> None:
    report = joints.joint_report(joints.load(model_text(target), SHAPES))
    findings = [w for w in report if w[0] not in ("summary", "not-checked")]
    for w in report:
        if w[0] != "summary":
            print("  ".join(w))
    print(f"{len(findings)} joint finding(s); {report[-1][1]}")


def cmd_gears(target: str) -> None:
    r = joints.gear_report(joints.load(model_text(target), SHAPES))
    for a, b, kind, error in r.meshes:
        print(f"mesh  {a}  {b}  {kind}, {error:+.1f} LDU from the book distance")
    for g in r.idle:
        print(f"idle  {g}  meshes nothing")
    for w in r.jammed:
        print("jammed  " + "  ".join(w))
    for w in r.loose:
        print("loose  " + "  ".join(w))
    for g in r.unknown:
        print(f"unknown  {g}  not in the gear table (geometry.TOOTHED)")

    def axis(v: tuple[float, float, float]) -> str:
        i = max(range(3), key=lambda c: abs(v[c]))
        if abs(abs(v[i]) - math.hypot(*v)) > 1e-6:
            return "(" + " ".join(f"{c:.2f}" for c in v) + ")"
        return ("+" if v[i] > 0 else "-") + "XYZ"[i]

    for t in r.trains:
        print(f"train  {t.port}  {t.motor} (output {axis(t.output)}) -> {' '.join(t.wheels) or 'its output'}  "
              f"ratio {t.ratio} ({float(t.ratio):.2f})  {t.sense}, turns about {axis(t.omega)}")
    print(f"{len(r.meshes)} mesh(es), {len(r.idle)} idle, {len(r.jammed)} jammed, {len(r.loose)} loose, "
          f"{len(r.trains)} train(s)")
def cmd_clearance(target: str, *region: str) -> None:
    from lego_creator.ldraw import parse

    parts = clearance.placed(parse(model_text(target)), SHAPES)
    at = clearance.floor(parts)
    if at is None:
        print("no 0 !LC GROUND submodel, so no floor")
        return
    try:
        if not region:
            where = clearance.EVERYWHERE
        elif region == ("between",):
            where = clearance.between_ground(parts)
        elif len(region) == 4:
            x0, x1, z0, z1 = map(float, region)
            where = clearance.Region((min(x0, x1), max(x0, x1)), (min(z0, z1), max(z0, z1)))
        else:
            raise ValueError("region is 'between' or X0 X1 Z0 Z1")
    except ValueError as e:
        raise SystemExit(f"clearance: {e}") from e
    found = clearance.clearance(parts, where)
    for p, y in found:
        print(f"{p.label}  y {y:.1f}  {at - y:.1f} LDU above the floor")
    for label, h in clearance.ground_heights(parts, at).items():
        if h > 0.5:
            print(f"ground {label} stands {h:.1f} LDU above the floor")
    if unknown := [p.label for p in parts if not p.shaped]:
        print(f"{len(unknown)} part(s) without geometry, not checked: {' '.join(unknown)}")
    span = ("the model" if where == clearance.EVERYWHERE
            else f"x {where.x[0]:.0f}..{where.x[1]:.0f} z {where.z[0]:.0f}..{where.z[1]:.0f}")
    if not found:
        print(f"no part over {span}, floor y {at:.1f}")
        return
    p, y = found[0]
    print(f"lowest over {span}: {p.label} {at - y:.1f} LDU above the floor at y {at:.1f}, {len(found)} part(s)")


def cmd_access(target: str) -> None:
    from lego_creator.ldraw import parse
    from lego_creator.ports import parse_ports

    doc = parse(model_text(target))
    parts = clearance.placed(doc, SHAPES)
    used = {a.port for a in parse_ports(doc)[0]}
    report = clearance.access(parts, used)
    if not report:
        print("no hub in the model")
        return
    for r in report:
        where = f"{r.hub} {r.feature.name}"
        if r.blocked:
            print(f"{where}  BLOCKED by " + ", ".join(f"{label} {depth:.1f} deep" for label, depth in r.blocked))
        else:
            near = (", ".join(f"{label} {gap:.1f}" for label, gap in r.near[:3])
                    or f"nothing within {clearance.NEAR} LDU")
            print(f"{where}  clear, nearest {near}")
    if unknown := [p.label for p in parts if not p.shaped]:
        print(f"{len(unknown)} part(s) without geometry, not checked: {' '.join(unknown)}")
    blocked = [r.feature.name for r in report if r.blocked]
    unused = sorted(set("ABCDEF") - used)
    print(f"{len(blocked)} of {len(report)} hub feature(s) blocked" + (f" ({', '.join(blocked)})" if blocked else "")
          + (f"; port(s) {' '.join(unused)} not used, not checked" if unused else ""))


def cmd_balance_motion(target: str) -> None:
    from lego_creator.balance import Stance
    from lego_creator.ldraw import parse

    doc = parse(model_text(target))
    stance = Stance(clearance.placed(doc, SHAPES), clearance.turnings(doc), _mass)
    sweep = stance.sweep()

    def told(pose) -> str:
        where = f"centre of gravity x {round(pose.cg[0])} z {round(pose.cg[1])}"
        if pose.margin == float("-inf"):
            return f"{where}, no floor contacts"
        state = "inside" if pose.margin > 0 else "OUTSIDE"
        return f"{where}, {state} the contacts, {pose.margin:.0f} LDU from the nearest edge"

    def angles(pose) -> str:
        return ", ".join(f"{label} {a:g}°" for label, a in pose.angles.items()) or "as drawn"

    print(f"mass about {stance.mass:.0f} g; as drawn: {told(sweep.rest)}")
    for t in stance.turnings:
        pose = sweep.alone[t.label]
        print(f"{t.label} ({t.role}, {t.start:g}..{t.end:g}°) alone, worst at {angles(pose)}: {told(pose)}")
    if not stance.turnings:
        print(f"no 0 !LC TURN sub-assembly; as drawn: {told(sweep.rest)}")
        return
    print(f"worst of {sweep.poses} pose(s), {sweep.step:g}° apart, at {angles(sweep.worst)}: {told(sweep.worst)}")
def cmd_tracks(target: str) -> None:
    found = tracks([(p.levels[-1][0], p) for p in placements(model_text(target))])
    for t in found:
        print(f"{t.name}: {t.links} links at ({t.centre[0]:.0f}, {t.centre[1]:.0f}, {t.centre[2]:.0f}), "
              f"pitch {t.pitch:g}, placed {t.spacing:.2f} apart")
        for w in t.wheels:
            print(f"  wheel {'+'.join(w.labels)} at ({w.at[0]:.0f}, {w.at[1]:.0f}, {w.at[2]:.0f}): rim {w.rim:.1f}, "
                  f"links at {w.wrap:.1f} ({w.wrap_from}){'' if w.on_loop else ', inside the loop'}")
        if t.loop is None:
            print(f"  loop unknown: {len(t.wheels)} wheel(s) found inside the links")
        else:
            state = "SHORT" if t.slack < 0 else "loose by more than a link" if t.slack >= t.pitch else "closes"
            print(f"  loop {t.loop:.1f} LDU needs {t.loop / t.pitch:.2f} links; {t.links} x {t.pitch:g} = "
                  f"{t.links * t.pitch:g}, slack {t.slack:.1f} LDU: {state}")
        for a, b, d in t.gaps:
            print(f"  OPEN between {a} and {b}: {d:.1f} LDU apart")
        for c in t.clashes:
            print(f"  {'INTERFERE' if c.gap < 0 else 'close'} {c.a} x {c.b}: rims {c.gap:.1f} LDU apart")
        for i in t.intruders:
            print(f"  IN BAND {i.label}: {i.vertices} vertices inside the links, {i.depth:.1f} LDU deep")
    if not found:
        print("no track: the model has no tread links (57518, 88323)")
        return
    slack = ", ".join("unknown" if t.slack is None else f"{t.slack:.1f}" for t in found)
    print(f"{len(found)} track(s), slack {slack} LDU; {sum(len(t.gaps) for t in found)} gap(s), "
          f"{sum(c.gap < 0 for t in found for c in t.clashes)} wheel interference(s), "
          f"{sum(len(t.intruders) for t in found)} part(s) in a tread band")


def cmd_cables(target: str) -> None:
    text = model_text(target)
    cables = cable_reach(text, [(p.levels[-1][0], p) for p in placements(text)])
    print(f"hub {cables.hub}" if cables.hub else "no hub: no socket to reach")
    short = unknown = 0
    for r in cables.reaches:
        head = f"{r.port} {r.part} ({r.kind or 'not a hub device'}, {r.role})"
        if r.device is None:
            print(f"{head}: the model has no such device for this line")
            continue
        exit = "" if r.exit_known else ", cable from the part's origin"
        if r.path is None:
            print(f"{head} {r.device}{exit}: no socket to measure to")
            continue
        need = f"straight {r.straight:.0f} LDU, around the hub {r.path:.0f} LDU ({r.path / LDU_PER_MM:.0f} mm)"
        if r.margin is None:
            unknown += 1
            state = f"cable length unknown: needs at least {r.path:.0f} LDU ({r.path / LDU_PER_MM:.0f} mm)"
        else:
            short += r.margin < 0
            state = (f"cable {r.length:.0f} LDU ({r.length / LDU_PER_MM:.0f} mm), "
                     f"{'SHORT by' if r.margin < 0 else 'margin'} {abs(r.margin):.0f} LDU")
        turns = f"; turns with {', '.join(r.turns)}, so the cable twists" if r.turns else ""
        print(f"{head} {r.device}{exit}: {need}; {state}{turns}")
    if not cables.reaches:
        print("no ports: the model has no 0 !LC PORT lines")
        return
    print(f"{len(cables.reaches)} port(s): {short} short, {unknown} of unknown cable length")


if __name__ == "__main__":
    commands = {"bbox": lambda a: cmd_bbox(a), "holes": lambda a: cmd_holes(*a), "slice": lambda a: cmd_slice(*a),
                "overlap": lambda a: cmd_overlap(*a), "pins": lambda a: cmd_pins(*a), "axles": lambda a: cmd_axles(*a),
                "balance": lambda a: cmd_balance(*a), "steps": lambda a: cmd_steps(*a),
                "assembly": lambda a: cmd_assembly(*a), "line": lambda a: cmd_line(*a),
                "where": lambda a: cmd_where(*a), "profile": lambda a: cmd_profile(*a),
                "joints": lambda a: cmd_joints(*a), "gears": lambda a: cmd_gears(*a),
                "place": cmd_place,
                "clearance": lambda a: cmd_clearance(*a), "access": lambda a: cmd_access(*a),
                "balance-motion": lambda a: cmd_balance_motion(*a),
                "tracks": lambda a: cmd_tracks(*a), "cables": lambda a: cmd_cables(*a)}
    if len(sys.argv) < 3 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](sys.argv[2:])
