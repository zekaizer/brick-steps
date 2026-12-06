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
    uv run python scripts/ldraw_measure.py place SLUG PART [--hole I] (--to LABEL:J | --at X Y Z --axis A [--in SUB])
            [--along D | --flush +|- | --face +|-] [--rot NAME] [--color C]
                                                              type 1 lines that put joint I on joint J's line

Parts are looked up in ldraw/ and custom/. SLUG may also be a path to an .mpd file. Labels are the ones `lc check`
reports print. `clearance` without a region is the `lc check` clearance report; `between` is the region between
the GROUND submodels left and right of x 0.
"""
from __future__ import annotations

import functools
import math
import sys
from pathlib import Path

from lego_creator import clearance, placement
from lego_creator.assembly import blocks, placements
from lego_creator.check import clearance_report
from lego_creator.geometry import BUSHES, CONNECTORS, Matrix, Shapes, box
from lego_creator.ldraw import parse
from lego_creator.placement import Joint, Refusal, join_note, off_grid, place, type1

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
                "profile": lambda a: cmd_profile(*a), "place": cmd_place, "clearance": lambda a: cmd_clearance(*a)}
    if len(sys.argv) < 3 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](sys.argv[2:])
