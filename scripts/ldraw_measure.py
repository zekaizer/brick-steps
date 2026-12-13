"""Measure LDraw parts and models, and place parts, before writing or reviewing a model. Part geometry is
lego_creator.geometry; the model checks are `uv run lc check SLUG`.

    uv run python scripts/ldraw_measure.py bbox PART...       bounding box of each part
    uv run python scripts/ldraw_measure.py holes PART         numbered holes (or the shaft of a pin or axle): kind, axis,
                                                              centre and span, the joints `place` takes
    uv run python scripts/ldraw_measure.py slice PART AXIS LO HI   bounding box of the geometry between LO and HI
    uv run python scripts/ldraw_measure.py profile PART [AXIS]     width along a wheel's axis (Z) ring by ring, and
                                                                   its hub, where a bush on the axle stops it
    uv run python scripts/ldraw_measure.py clearance SLUG [between | X0 X1 Z0 Z1]   lowest point of each part
                                                              over the region, and its height above the floor
    uv run python scripts/ldraw_measure.py line SLUG X Y Z AXIS   holes on that line as LABEL:J with their spans, pins on it
    uv run python scripts/ldraw_measure.py where SLUG LABEL...    model position and box of parts a report named
    uv run python scripts/ldraw_measure.py gap SLUG LABEL...      parts within 20 LDU of a part, nearest first, by the
                                                              exact distance between the drawn faces, and the point
                                                              of it that is nearest; 0 where they touch or are joined
    uv run python scripts/ldraw_measure.py sweep SLUG LABEL... --dir +X|-X|+Y|-Y|+Z|-Z [--built]   how far these parts go together
                                                              along an axis of the main model before each part in
                                                              their way, and how much of it is; LABEL/ is a whole
                                                              sub-assembly, --built only what their step finds there
    uv run python scripts/ldraw_measure.py diff SLUG SLUG2        parts only one of two models has, in main axes; exit 0
                                                              when they have the same parts in the same places
    uv run python scripts/ldraw_measure.py reframe --at X Y Z --rot NAME [--mirror] < LINES   type 1 lines of a parent
                                                              as a submodel placed there holds them, mirrored across
                                                              the parent's X = 0 first; its own line on stderr
    uv run python scripts/ldraw_measure.py place SLUG PART [--hole I] (--to LABEL:J | --at X Y Z --axis A [--in SUB])
            [--along D | --flush +|- | --face +|-] [--rot NAME] [--color C]
                                                              type 1 lines that put joint I on joint J's line

Parts are looked up in ldraw/ and custom/. SLUG may also be a path to an .mpd file. Labels are the ones `lc check`
reports print. `clearance` without a region is the `lc check` clearance report; `between` is the region between
the GROUND submodels left and right of x 0. `sweep` has every other part of the finished model in place, and samples
along lines 1 LDU apart: faces along the movement stop nothing, so an axle slides out of its hole, but the lip on a
pin's end meets the edge of its own hole (12 to 22 square LDU). `reframe` changes type 1 lines only: the axes in a
`0 !LC` line stay the parent's.
"""
from __future__ import annotations

import argparse
import functools
import math
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from lego_creator import clearance, placement
from lego_creator.assembly import Placed, blocks, placements
from lego_creator.check import clearance_report
from lego_creator.geometry import (
    BUSHES,
    CONNECTORS,
    IDENTITY,
    Matrix,
    Shapes,
    Solid,
    Vec,
    apply,
    box,
    compose,
)
from lego_creator.insertion import Side
from lego_creator.ldraw import INHERIT_COLOR, parse
from lego_creator.placement import ROTATIONS, Joint, Refusal, join_note, num, off_grid, place, type1
from lego_creator.raster import Contact, sweep

ROOT = Path(__file__).resolve().parents[1]
ROOTS = (ROOT / "ldraw", ROOT / "custom")
SHAPES = Shapes(ROOTS)
points = SHAPES.points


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


def where_report(text: str, labels: list[str]) -> list[tuple[str, tuple, tuple, tuple]]:
    """(label, position, box low corner, box high corner) in model coordinates for each label a report printed."""
    by_label = {p.label: p for p in placements(text, SHAPES)}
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
    ps = placements(text, SHAPES)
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
    files = blocks(text)
    *path, last = label.split("/")
    frame = path[-1].rsplit("#", 1)[0] if path else next(iter(files))
    part, _, k = last.rpartition("#")
    lines = [t for t in (line.split(None, 14) for line in files.get(frame, [])) if len(t) == 15 and t[0] == "1"]
    name = lines[int(k)][14].strip().lower() if k.isdigit() and int(k) < len(lines) else None
    if name in files and name == part:
        raise Refusal(f"{label} is a submodel, not a part: name a part inside it ({label}/<part>#<n>)")
    if name is None or name.removesuffix(".dat") != part:
        same = [p.label for p in placements(text, SHAPES) if p.part == part]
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
        p = next(p for p in placements(text, SHAPES) if p.label == label)
        world = ref.moved(p.rot, p.pos)
    else:
        i = "XYZ".index((axis or "").upper())
        target = Joint("", -1, at, i, None, False, (at[i], at[i]), (True, True))
        frame = frame or next(iter(blocks(text)))
        if frame == next(iter(blocks(text))):
            world = target
    note = join_note(joint, target)
    found, skipped = place(joint, target, along=along, flush=flush, face=face, rotation=rot)
    line = line_report(text, world.centre, "XYZ"[world.axis]) if world else None
    return {"joint": joint, "target": target, "frame": frame, "note": note, "skipped": skipped, "line": line,
            "warnings": [w for p in found if (w := off_grid(p, target.axis))],
            "placements": [(p, type1(color, p, part + ".dat")) for p in found]}


def cmd_place(args: list[str]) -> None:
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


GAP_REACH = 20.0  # LDU, one module


def gap_report(text: str, label: str) -> list[tuple[float, str, tuple[float, float, float]]]:
    """(distance, label, the nearest point on the labelled part) of every part within GAP_REACH of a part, or of
    the nearest one when there is none, nearest first. The distance is exact between the faces as they are drawn,
    where an arc is a row of flat sides; faces that touch or cross are at 0."""
    ps = _shaped(text)
    part = _labelled(ps, [label])[0]
    found: list[tuple[float, str, tuple[float, float, float]]] = []
    boxes = [(float(np.linalg.norm(_apart(np.array(part.box), np.array(p.box)))), p) for p in ps if p is not part]
    for apart, p in sorted(boxes, key=lambda b: b[0]):
        if apart > max(GAP_REACH, min((d for d, _, _ in found), default=math.inf)):
            break
        found.append(_surface_gap(part, p))
    found.sort()
    return [row for row in found if row[0] <= GAP_REACH] or found[:1]


def _shaped(text: str) -> list[Placed]:
    """The model's parts with geometry; names the others on stderr."""
    ps = placements(text, SHAPES)
    if without := sorted({p.part for p in ps if not p.shaped}):
        print(f"no geometry, left out: {' '.join(without)}", file=sys.stderr)
    return [p for p in ps if p.shaped]


def _apart(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Along each axis, the room between boxes (..., low and high corner, 3)."""
    return np.maximum(np.maximum(a[..., 0, :] - b[..., 1, :], b[..., 0, :] - a[..., 1, :]), 0)


def _surface_gap(a: Solid, b: Solid) -> tuple[float, str, tuple[float, float, float]]:
    """(distance, b's label, point on a) where the faces of two parts come nearest."""
    ours, theirs = a.triangles_array, b.triangles_array
    best, at = cKDTree(b.points_array).query(a.points_array)
    i = int(np.argmin(best))
    least, point = float(best[i]), a.points_array[i]
    # Only faces whose boxes are nearer than two corners are can be nearer still.
    boxes_a, boxes_b = np.stack(a.triangle_bounds, axis=1), np.stack(b.triangle_bounds, axis=1)
    ours = ours[np.linalg.norm(_apart(boxes_a, np.array(b.box)), axis=1) < least]
    theirs = theirs[np.linalg.norm(_apart(boxes_b, np.array(a.box)), axis=1) < least]
    boxes_b = np.stack([theirs.min(axis=1), theirs.max(axis=1)], axis=1)
    for face in ours:
        near = theirs[np.linalg.norm(_apart(np.array([face.min(axis=0), face.max(axis=0)]), boxes_b), axis=1) < least]
        if len(near):
            d, where = _face_gap(face, near)
            if d < least:
                least, point = d, where
    return least, b.label, tuple(point.tolist())


def _face_gap(face: np.ndarray, others: np.ndarray) -> tuple[float, np.ndarray]:
    """(distance, point on `face`) from a triangle to the nearest of others, shape (n, 3, 3). Two triangles are
    nearest at two edges, at a corner of one over the other, or where an edge of one goes through the other."""
    found = []
    for i, j in np.ndindex(3, 3):
        p, q = _edges_nearest(face[i], face[(i + 1) % 3], others[:, j], others[:, (j + 1) % 3])
        found.append((np.linalg.norm(p - q, axis=1), p))
    faces = np.broadcast_to(face, others.shape)
    for i in range(3):
        corner, foot = faces[:, i], _foot(faces[:, i], others)
        found.append((np.linalg.norm(corner - foot, axis=1), corner))
        foot = _foot(others[:, i], faces)
        found.append((np.linalg.norm(others[:, i] - foot, axis=1), foot))
        for at in (_through(faces[:, i], faces[:, (i + 1) % 3], others),
                   _through(others[:, i], others[:, (i + 1) % 3], faces)):
            found.append((at[:, 0] * 0, at))
    gaps = np.stack([d for d, _ in found])
    kind, n = np.unravel_index(np.nanargmin(gaps), gaps.shape)
    return float(gaps[kind, n]), found[kind][1][n]


def _dot(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a * b).sum(axis=-1)


def _edges_nearest(p0: np.ndarray, p1: np.ndarray, q0: np.ndarray, q1: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The nearest points of an edge p0 p1 and each of n edges q0 q1."""
    u, v, w = p1 - p0, q1 - q0, p0 - q0
    uu, vv, uv, uw, vw = _dot(u, u), _dot(v, v), _dot(u, v), _dot(u, w), _dot(v, w)
    across = uu * vv - uv * uv
    s = np.where(across > 1e-9, np.clip(np.divide(uv * vw - uw * vv, across, where=across > 1e-9,
                                                  out=np.zeros_like(across)), 0, 1), 0)
    t = np.clip(np.divide(uv * s + vw, vv, where=vv > 0, out=np.zeros_like(vv)), 0, 1)
    s = np.clip((t * uv - uw) / uu, 0, 1) if uu > 0 else s
    return p0 + s[:, None] * u, q0 + t[:, None] * v


def _inside(at: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Points in the planes of n triangles, each kept where it is inside its triangle, else nan."""
    ab, ac, ap = faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0], at - faces[:, 0]
    bb, cc, bc, pb, pc = _dot(ab, ab), _dot(ac, ac), _dot(ab, ac), _dot(ap, ab), _dot(ap, ac)
    with np.errstate(divide="ignore", invalid="ignore"):
        s, t = np.array([cc * pb - bc * pc, bb * pc - bc * pb]) / (bb * cc - bc * bc)
        return np.where(((s >= 0) & (t >= 0) & (s + t <= 1))[:, None], at, np.nan)


def _foot(points: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Where the perpendicular from each point meets its triangle; nan where it passes beside it."""
    n = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    with np.errstate(divide="ignore", invalid="ignore"):
        return _inside(points - (_dot(points - faces[:, 0], n) / _dot(n, n))[:, None] * n, faces)


def _through(start: np.ndarray, end: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Where each edge goes through its triangle; nan where it does not."""
    n = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    with np.errstate(divide="ignore", invalid="ignore"):
        along = _dot(faces[:, 0] - start, n) / _dot(end - start, n)
        along = np.where((along >= 0) & (along <= 1), along, np.nan)
        return _inside(start + along[:, None] * (end - start), faces)


def _labelled(ps: list[Placed], labels: list[str]) -> list[Placed]:
    """The parts a report labelled so; a label that ends in "/" is a whole sub-assembly."""
    out = []
    for label in labels:
        named = [p for p in ps if (p.label.startswith(label) if label.endswith("/") else p.label == label)]
        if not named:
            raise SystemExit(f"no part labelled {label}")
        out += named
    return out


def sweep_report(text: str, labels: list[str], side: str, built: bool = False) -> list[Contact]:
    """What the labelled parts meet when they move together towards `side` ("+X" .. "-Z") of the main model: every
    other part of the finished model, or with `built` those placed by the step these parts go in."""
    ps = _shaped(text)
    moving = _labelled(ps, labels)
    towards = Side.parse(side)
    if towards is None:
        raise SystemExit(f"--dir is one of +X -X +Y -Y +Z -Z, not {side}")
    others = [p for p in ps if p not in moving]
    return sweep(moving, _placed_by(moving, labels, others) if built else others, towards.axis, towards.sign)


def _placed_by(moving: list[Placed], labels: list[str], others: list[Placed]) -> list[Placed]:
    """Those of `others` in place when the parts go in, in the sub-assembly that takes them all: the ones of its
    earlier steps and of the same step. A sub-assembly named whole goes into the one that holds it."""
    paths = [label.rstrip("/").rpartition("/")[0] for label in labels]
    if len(set(paths)) > 1:
        raise SystemExit("--built needs parts of one sub-assembly")
    depth = paths[0].count("/") + 1 if paths[0] else 0
    inside, step = moving[0].levels[depth][0], max(p.levels[depth][1] for p in moving)
    return [p for p in others if len(p.levels) > depth and p.levels[depth][0] == inside and p.levels[depth][1] <= step]


@dataclass(frozen=True)
class Flat:
    """A library part in the main model's axes."""

    name: str
    color: int
    pos: Vec
    rot: Matrix

    @property
    def line(self) -> str:
        return _type1(str(self.color), self.pos, np.array(self.rot), self.name)


def _flat(text: str) -> list[Flat]:
    doc = parse(text)
    out = []

    def walk(sub: str, color: int, rot: Matrix, pos: Vec) -> None:
        for ref in doc.models[sub].refs:
            own = color if ref.color == INHERIT_COLOR else ref.color
            m = compose(rot, (ref.matrix[:3], ref.matrix[3:6], ref.matrix[6:]))
            at = apply(rot, pos, ref.pos)
            if ref.name in doc.models:
                walk(ref.name, own, m, at)
            else:
                out.append(Flat(ref.name, own, at, m))

    walk(doc.main.name, INHERIT_COLOR, IDENTITY, (0.0, 0.0, 0.0))
    return out


ALIKE = 1.0  # LDU; the number on the angle connector 32013 and the corners of its axle hole are up to 0.8 off


def _alike(name: str, turn: np.ndarray) -> bool:
    """Whether a part looks the same after a turn or a mirroring that puts its axes on each other: every vertex
    lands within ALIKE of its faces."""
    if not np.allclose(turn, np.round(turn), atol=1e-3):
        return False
    turn = np.round(turn)
    if (turn == np.eye(3)).all():
        return True
    points, faces = SHAPES.points_array(name), SHAPES.triangles_array(name)
    if not len(points):
        return False
    boxes = np.stack([faces.min(axis=1), faces.max(axis=1)], axis=1)

    def on_a_face(point: np.ndarray) -> bool:
        near = faces[(_apart(np.array([point, point]), boxes) <= ALIKE).all(axis=1)]
        return len(near) > 0 and _face_gap(np.array([point] * 3), near)[0] <= ALIKE

    moved = np.unique(points, axis=0) @ turn.T
    return all(map(on_a_face, moved[cKDTree(points).query(moved)[0] > ALIKE]))


def diff_report(text: str, other: str) -> tuple[list[str], list[str], int]:
    """The type 1 lines, in main axes, of the parts only the first model has and of those only the other has, and
    how many both have: the same part and colour, within 0.01 LDU, and turned alike or so that the part looks
    the same."""
    left: dict[tuple[str, int], list[Flat]] = {}
    for p in _flat(other):
        left.setdefault((p.name, p.color), []).append(p)
    gone, unchanged = [], 0
    for p in _flat(text):
        there = left.get((p.name, p.color), [])
        same = next((q for q in there if math.dist(p.pos, q.pos) <= 0.01
                     and _alike(p.name, np.array(p.rot).T @ np.array(q.rot))), None)
        if same is None:
            gone.append(p.line)
        else:
            there.remove(same)
            unchanged += 1
    return gone, [p.line for parts in left.values() for p in parts], unchanged


def _type1(color: str, pos: Sequence[float], rot: np.ndarray, name: str) -> str:
    values = (f"{v:.6f}".rstrip("0").rstrip(".") for v in [*pos, *rot.ravel()])
    return f"1 {color} {' '.join('0' if v == '-0' else v for v in values)} {name}"


def reframe(lines: list[str], at: Vec, rot: str, mirror: bool = False) -> list[str]:
    """Type 1 lines of a parent as the submodel placed at `at` with the table's rotation `rot` holds them; any other
    line as it is.

    `mirror` takes each part across the parent's X = 0 first. A mirrored matrix is no rotation, so the part is also
    mirrored in itself, which needs one of its three local planes to be a symmetry plane.
    """
    if rot not in ROTATIONS:
        raise Refusal(f"no rotation {rot!r} in the ldraw-spike tables: {', '.join(ROTATIONS)}")
    frame = np.array(ROTATIONS[rot], dtype=float)
    out = []
    for line in lines:
        t = line.split(None, 14)
        if len(t) != 15 or t[0] != "1":
            out.append(line)
            continue
        v = np.array([float(x) for x in t[2:14]])
        pos, m, name = v[:3], v[3:].reshape(3, 3), t[14].strip()
        if mirror:
            planes = [np.diag([-1.0 if c == k else 1.0 for c in range(3)]) for k in range(3)]
            own = next((p for p in planes if _alike(name, p)), None)
            if own is None:
                raise Refusal(f"{name} has no symmetry plane among its own axes, so its mirror image is another part"
                              if SHAPES.find(name) else f"{name} is no library part: mirror the lines inside it")
            across = planes[0]
            pos, m = across @ pos, across @ m @ own
        out.append(_type1(t[1], frame.T @ (pos - at), frame.T @ m, name))
    return out


def cmd_gap(target: str, *labels: str) -> None:
    text = model_text(target)
    for label in labels:
        print(label)
        for d, other, at in gap_report(text, label):
            print(f"{d:7.1f}  {other}  at {' '.join(num(v) for v in at)}")


def cmd_sweep(target: str, *args: str) -> None:
    if "--dir" not in args[:-1]:
        sys.exit("sweep TARGET LABEL [LABEL...] --dir +Z [--built]")
    i = args.index("--dir")
    labels = [a for a in (*args[:i], *args[i + 2:]) if a != "--built"]
    found = sweep_report(model_text(target), labels, args[i + 1], "--built" in args)
    for c in found:
        print(f"{args[i + 1]} {c.travel:.1f} LDU  {c.label}  {c.area:.0f} LDU² in the way")
    if not found:
        print(f"{args[i + 1]}  nothing in the way")


def cmd_diff(target: str, other: str) -> None:
    gone, new, unchanged = diff_report(model_text(target), model_text(other))
    for what, lines in (("gone", gone), ("new ", new)):
        for line in lines:
            print(f"{what}  {line}")
    print(f"{unchanged} unchanged, {len(gone)} gone, {len(new)} new")
    sys.exit(1 if gone or new else 0)


def cmd_reframe(args: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="ldraw_measure.py reframe")
    ap.add_argument("--at", nargs=3, type=float, required=True)
    ap.add_argument("--rot", required=True)
    ap.add_argument("--mirror", action="store_true")
    a = ap.parse_args(args)
    try:
        lines = reframe(sys.stdin.read().splitlines(), tuple(a.at), a.rot, a.mirror)
    except Refusal as e:
        sys.exit(f"refused: {e}")
    print("\n".join(lines))
    print(_type1("16", a.at, np.array(ROTATIONS[a.rot]), "SUBMODEL.ldr"), file=sys.stderr)


def cmd_clearance(target: str, *region: str) -> None:
    parts = clearance.placed(parse(model_text(target)), SHAPES)
    try:
        report = clearance_report(parts, region)
    except ValueError as e:
        raise SystemExit(f"clearance: {e}") from e
    print("\n".join(report))


if __name__ == "__main__":
    commands = {"bbox": lambda a: cmd_bbox(a), "holes": lambda a: cmd_holes(*a), "slice": lambda a: cmd_slice(*a),
                "line": lambda a: cmd_line(*a), "where": lambda a: cmd_where(*a),
                "profile": lambda a: cmd_profile(*a), "place": cmd_place, "clearance": lambda a: cmd_clearance(*a),
                "gap": lambda a: cmd_gap(*a), "sweep": lambda a: cmd_sweep(*a), "diff": lambda a: cmd_diff(*a),
                "reframe": cmd_reframe}
    if len(sys.argv) < 3 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](sys.argv[2:])
