"""A model as it is built, step by step: every part with its instruction step, and what the steps leave wrong.

`overlaps` compares axis-aligned boxes, so it gives candidates to look at, not proven collisions; pins, axles and
bushes are skipped because they sit inside other parts on purpose, and so are pairs that mesh (tread on sprocket).
`shared_holes` gives two pins or axles on one line whose lengths overlap: both are drawn in one hole.
`axle_report` and `assembly_report` read real geometry, but they know nothing of friction, flex or fingers.
`assembly_report` follows the instruction steps: a part may rest only on parts of earlier or the same step, and a
pin or axle is pushed in along its own axis, so one of its ends needs a clear line out past every part placed
before it.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import joints
from .geometry import (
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
    compose,
    first_blocker,
)

# Pairs that mesh by design and always intersect as boxes.
MESHING = {frozenset(("57518", "57519")), frozenset(("57518",))}  # tread on sprocket, tread link on its neighbour


@dataclass(eq=False)
class Placed(Solid):
    levels: tuple[tuple[str, int], ...]  # (sub-assembly instance, step in it) from the main model down
    ground: bool


def blocks(text: str) -> dict[str, list[str]]:
    """The lines of each `0 FILE` block by lower-case name, the main model first."""
    out: dict[str, list[str]] = {}
    name = None
    for line in text.splitlines():
        t = line.split(None, 2)
        if t[:2] == ["0", "FILE"]:
            name = t[2].strip().lower()
            out[name] = []
        elif name:
            out[name].append(line)
    return out


def placements(text: str, shapes: Shapes) -> list[Placed]:
    """Every part with its instruction step at each sub-assembly level, sub-assemblies flattened."""
    files = blocks(text)
    grounds = {n for n, lines in files.items() if any(line.split()[:3] == ["0", "!LC", "GROUND"] for line in lines)}
    out: list[Placed] = []

    def walk(sub: str, m: Matrix, t: tuple[float, float, float], path: str, levels: tuple, ground: bool) -> None:
        step, k = 1, 0
        for line in files[sub]:
            tok = line.split(None, 14)
            if tok[:2] == ["0", "STEP"]:
                step += 1
            elif len(tok) == 15 and tok[0] == "1":
                v = [float(x) for x in tok[2:14]]
                n = (tuple(v[3:6]), tuple(v[6:9]), tuple(v[9:12]))
                child = tok[14].strip().lower()
                world, at, here = compose(m, n), apply(m, t, tuple(v[:3])), levels + ((path, step),)
                if child in files:
                    walk(child, world, at, f"{path}{child}#{k}/", here, ground or child in grounds)
                else:
                    part = child.removesuffix(".dat")
                    out.append(Placed(f"{path}{part}#{k}", part, child, world, at, shapes, here, ground))
                k += 1

    main = next(iter(files))
    walk(main, IDENTITY, (0, 0, 0), "", (), main in grounds)
    return out


def overlaps(ps: list[Placed], tolerance: float = 2.0) -> tuple[list[tuple[str, str, list[float]]], int]:
    """(part, part, depth along X, Y and Z) of every two parts whose boxes intersect deeper than `tolerance` on
    every axis, and how many parts were compared."""
    placed = [(p.label, p.part, p.box) for p in ps if p.part not in CONNECTORS and p.shaped]
    hits = []
    for i, (a, ka, (alo, ahi)) in enumerate(placed):
        for b, kb, (blo, bhi) in placed[i + 1:]:
            if frozenset((ka, kb)) in MESHING:
                continue
            depth = [min(ahi[k], bhi[k]) - max(alo[k], blo[k]) for k in range(3)]
            if min(depth) > tolerance:
                hits.append((a, b, depth))
    return hits, len(placed)


def shared_holes(ps: list[Placed],
                 tolerance: float = 1.0) -> list[tuple[str, str, str, tuple[int, ...], float, float]]:
    """(pin, pin, axis, the line's other two coordinates, from, to) of two pins or axles on one line whose lengths
    overlap by more than `tolerance`."""
    lines: dict[tuple, list] = {}
    for p in ps:
        if p.part not in CONNECTORS or p.part in BUSHES or not p.shaped:
            continue
        axis = [abs(p.rot[i][0]) for i in range(3)]  # pins and axles are modelled along local X
        i = axis.index(max(axis))
        lo, hi = p.shapes.box(p.name)
        ends = sorted(p.pos[i] + p.rot[i][0] * x for x in (lo[0], hi[0]))
        line = (i, *(round(p.pos[k]) for k in range(3) if k != i))
        lines.setdefault(line, []).append((ends, p.label))
    out = []
    for (i, *rest), segs in lines.items():
        for j, ((a0, a1), a) in enumerate(segs):
            for (b0, b1), b in segs[j + 1:]:
                if min(a1, b1) - max(a0, b0) > tolerance:
                    out.append((a, b, "XYZ"[i], tuple(rest), max(a0, b0), min(a1, b1)))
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


def _axle_slide(ps: list[Placed], s: joints.Structure) -> list[tuple[str, ...]]:
    """("axle-free", axle, side, bearings) and ("axle-play", axle, side, bearings, detail) for an axle that turns
    in round holes: the axle and everything locked to it slide together, so they need a stop on each side that is
    not part of them."""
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


def axle_report(ps: list[Placed], s: joints.Structure) -> list[tuple[str, ...]]:
    """("touches-only", axle, part) when an axle end only meets a part's face; ("gear-free", gear, side, axle)
    when nothing on the axle stops the gear on that side, so it can come off; ("gear-play", gear, side, axle,
    detail) when the nearest stop on that side is more than 1.5 LDU away. Rubber bands are no stop, and a gear
    pinned to a neighbour through its own pin holes is held. An axle that turns in round holes is checked the
    same way with everything locked to it (`_axle_slide`)."""
    out: list[tuple[str, ...]] = _axle_slide(ps, s)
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


def step_sizes(text: str) -> list[tuple[str, int, int]]:
    out = []
    for name, lines in blocks(text).items():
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


def assembly_report(ps: list[Placed]) -> list[tuple[str, ...]]:
    """("floating", part, detail), ("pin-blocked", pin, detail) and ("no-slide", part, detail) by instruction step."""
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
        for (pos, axis), _ in p.shapes.holes(p.name):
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
                    and _before(q, p, False) and q.ends(i)[0] < p.box[1][i] - 1 and q.ends(i)[1] > p.box[0][i] + 1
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

