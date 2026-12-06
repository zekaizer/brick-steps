"""Every check on one model, in one process (`lc check`): the model is parsed and its joints found once, and each
check reports from that. A report is lines whose last is its summary. Only `validate` fails a run: the other
checks point at places to look at, they do not decide.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml

from . import assembly, clearance, joints
from .balance import Stance, balance_report, part_mass
from .bom import load_id_map, load_kits, load_unknown_parts
from .cable_reach import LDU_PER_MM, cable_reach
from .catalog import all_metas, check_catalog, kit_counts, load_model
from .geometry import PIN_LIKE, Shapes
from .insertion import FROM_ABOVE, insertions
from .instructions import plan
from .ldraw import Document, Library, parse, part_id
from .missions import check_missions, parse_missions
from .ports import DEVICES, parse_ports
from .report import Issue
from .tracks import tracks
from .validate import validate


@dataclass(frozen=True)
class Repo:
    """Where a model sits in the repository, for `validate`: its kits, the catalog and its missions."""

    root: Path
    lib: Library
    slug: str


@dataclass(eq=False)
class Model:
    """One model as every check reads it; each view of it is worked out once, when a check first needs it."""

    text: str
    shapes: Shapes
    name: str = "main.ldr"  # file name; a file without `0 FILE` lines is one submodel of this name
    repo: Repo | None = None  # None for a file outside models/

    @cached_property
    def doc(self) -> Document:
        return parse(self.text, default_name=self.name)

    @cached_property
    def placements(self) -> list[assembly.Placed]:
        return assembly.placements(self.text, self.shapes)

    @cached_property
    def joint_model(self) -> joints.Model:
        return joints.load(self.text, self.shapes)

    @cached_property
    def structure(self) -> joints.Structure:
        return joints.structure(self.joint_model)

    @cached_property
    def parts(self) -> list[clearance.Placed]:
        return clearance.placed(self.doc, self.shapes)

    @cached_property
    def issues(self) -> list[Issue]:
        """What `validate` finds; needs `repo`."""
        root, slug = self.repo.root, self.repo.slug
        meta, mpd = load_model(root, slug)
        kits = kit_counts(meta.get("kits"))
        available = load_kits(root, kits)
        unknown = set().union(*(load_unknown_parts(root / "inventory" / f"{k}.csv") for k in kits))
        issues = validate(self.doc, self.repo.lib, available, load_id_map(root / "inventory" / "id-map.csv"), unknown)
        issues += check_catalog(slug, all_metas(root))
        missions_file = mpd.parent / "missions.yaml"
        if missions_file.exists():
            missions, mission_issues = parse_missions(yaml.safe_load(missions_file.read_text(encoding="utf-8")) or [])
            assignments = parse_ports(self.doc)[0]
            boards = {a.port for a in assignments if DEVICES.get(a.part) == "lms_esp32"}
            issues += mission_issues + check_missions(missions, {a.port for a in assignments}, boards)
        return issues


@dataclass(frozen=True)
class Report:
    name: str
    lines: list[str]  # the last is the summary
    failed: bool = False
    skipped: bool = False  # the check needs the repository and the model is a file; `lines` says so


@dataclass(frozen=True)
class Check:
    lines: Callable[[Model], list[str]]
    repo: bool = False  # reads Model.repo, so a file is skipped
    fails: Callable[[Model], bool] = lambda model: False


def run(model: Model, name: str) -> Report:
    check = CHECKS[name]
    if check.repo and model.repo is None:
        return Report(name, [f"skipped: {Path(model.name).stem} is a file, not a slug"], skipped=True)
    return Report(name, check.lines(model), check.fails(model))


def _validate(model: Model) -> list[str]:
    issues = model.issues
    errors = sum(i.level == "error" for i in issues)
    return ([f"{i.level:7} {i.code:20} {i.message}" for i in issues]
            + [f"{model.repo.slug}: {errors} error(s), {len(issues) - errors} warning(s)"])


def _insertions(model: Model) -> list[str]:
    doc = model.doc
    arrivals = insertions(doc, model.shapes)
    sections = plan(doc)
    width = max(len(s.submodel) for s in sections)
    out, rows = [], []
    for section in sections:
        sub = doc.models[section.submodel]
        here = arrivals[sub.name]
        label = [f"{part_id(ref.name)} (line {ref.line})" for ref in sub.refs]
        for i in sorted(range(len(sub.refs)), key=lambda i: (sub.refs[i].step, here[i].order)):
            ref, a = sub.refs[i], here[i]
            part = part_id(ref.name)
            row = (f"{sub.name:{width}} step {ref.step + 1:<3} line {ref.line:<4} {part:12} from {a.side.name}  "
                   f"{a.rule:8} wave {a.wave}  travel {a.travel:<4.0f}")
            if a.partners:
                row += f"  {'into' if part in PIN_LIKE else 'onto'} {', '.join(label[p] for p in a.partners)}"
            if a.blocked_by is not None:
                row += f"  BLOCKED by {label[a.blocked_by]}"
            if a.note:
                row += f"  ({a.note})"
            out.append(row.rstrip())
            rows.append(a)
    above = sum(a.side == FROM_ABOVE for a in rows)
    out.append(f"{len(rows)} reference(s): {above} from above, {len(rows) - above} from the side, "
               f"{sum(a.blocked_by is not None for a in rows)} blocked, "
               f"{sum(a.rule == 'override' for a in rows)} set by 0 !LC INSERT")
    return out


def _pins(model: Model, tolerance: float = 1.0) -> list[str]:
    hits = assembly.shared_holes(model.placements, tolerance)
    return ([f"{a}  x  {b}  along {axis} at {rest}: {lo:.0f}..{hi:.0f}" for a, b, axis, rest, lo, hi in hits]
            + [f"{len(hits)} pin or axle pair(s) sharing a hole"])


def _overlap(model: Model, tolerance: float = 2.0) -> list[str]:
    hits, compared = assembly.overlaps(model.placements, tolerance)
    return ([f"{a}  x  {b}  overlap " + " ".join(f"{ax}{d:.0f}" for ax, d in zip("XYZ", depth))
             for a, b, depth in hits]
            + [f"{len(hits)} candidate overlap(s) deeper than {tolerance:g} LDU among {compared} parts"])


def _axles(model: Model) -> list[str]:
    report = assembly.axle_report(model.placements, model.structure)
    return ["  ".join(w) for w in report] + [f"{len(report)} axle finding(s)"]


def _assembly(model: Model) -> list[str]:
    report = assembly.assembly_report(model.placements)
    return ["  ".join(w) for w in report] + [f"{len(report)} assembly finding(s)"]


def _balance(model: Model) -> list[str]:
    b = balance_report(model.placements)
    state = "inside" if b["inside"] else "OUTSIDE"
    return [f"mass about {b['mass']:.0f} g, centre of gravity x {b['cg'][0]:.0f} z {b['cg'][1]:.0f}, "
            f"floor y {b['floor']:.0f}",
            "floor contacts (x, z): " + " ".join(f"({x:.0f}, {z:.0f})" for x, z in b["support"]),
            f"centre of gravity is {state} the contacts, {b['margin']:.0f} LDU from the nearest edge"]


def _balance_motion(model: Model) -> list[str]:
    stance = Stance(model.parts, clearance.turnings(model.doc), part_mass)
    sweep = stance.sweep()

    def told(pose) -> str:
        where = f"centre of gravity x {round(pose.cg[0])} z {round(pose.cg[1])}"
        if pose.margin == float("-inf"):
            return f"{where}, no floor contacts"
        state = "inside" if pose.margin > 0 else "OUTSIDE"
        return f"{where}, {state} the contacts, {pose.margin:.0f} LDU from the nearest edge"

    def angles(pose) -> str:
        return ", ".join(f"{label} {a:g}°" for label, a in pose.angles.items()) or "as drawn"

    out = [f"mass about {stance.mass:.0f} g; as drawn: {told(sweep.rest)}"]
    for t in stance.turnings:
        pose = sweep.alone[t.label]
        out.append(f"{t.label} ({t.role}, {t.start:g}..{t.end:g}°) alone, worst at {angles(pose)}: {told(pose)}")
    if not stance.turnings:
        return out + [f"no 0 !LC TURN sub-assembly; as drawn: {told(sweep.rest)}"]
    return out + [f"worst of {sweep.poses} pose(s), {sweep.step:g}° apart, at {angles(sweep.worst)}: "
                  f"{told(sweep.worst)}"]


def _steps(model: Model, most: int = 10) -> list[str]:
    sizes = assembly.step_sizes(model.text)
    big = [s for s in sizes if s[2] > most]
    return ([f"{name} step {step}: {count} parts" for name, step, count in big]
            + [f"{len(sizes)} steps, {len(big)} above {most} parts"])


def clearance_report(parts: list[clearance.Placed], region: Sequence[str] = ()) -> list[str]:
    """The lowest point of each part over the model, or over `region` ("between" the GROUND submodels left and
    right, or X0 X1 Z0 Z1), and its height above the floor. Raises ValueError for any other region."""
    at = clearance.floor(parts)
    if at is None:
        return ["no 0 !LC GROUND submodel, so no floor"]
    if not region:
        where = clearance.EVERYWHERE
    elif tuple(region) == ("between",):
        where = clearance.between_ground(parts)
    elif len(region) == 4:
        x0, x1, z0, z1 = map(float, region)
        where = clearance.Region((min(x0, x1), max(x0, x1)), (min(z0, z1), max(z0, z1)))
    else:
        raise ValueError("region is 'between' or X0 X1 Z0 Z1")
    found = clearance.clearance(parts, where)
    out = [f"{p.label}  y {y:.1f}  {at - y:.1f} LDU above the floor" for p, y in found]
    out += [f"ground {label} stands {h:.1f} LDU above the floor"
            for label, h in clearance.ground_heights(parts, at).items() if h > 0.5]
    if unknown := [p.label for p in parts if not p.shaped]:
        out.append(f"{len(unknown)} part(s) without geometry, not checked: {' '.join(unknown)}")
    span = ("the model" if where == clearance.EVERYWHERE
            else f"x {where.x[0]:.0f}..{where.x[1]:.0f} z {where.z[0]:.0f}..{where.z[1]:.0f}")
    if not found:
        return out + [f"no part over {span}, floor y {at:.1f}"]
    p, y = found[0]
    return out + [f"lowest over {span}: {p.label} {at - y:.1f} LDU above the floor at y {at:.1f}, {len(found)} part(s)"]


def _access(model: Model) -> list[str]:
    parts = model.parts
    used = {a.port for a in parse_ports(model.doc)[0]}
    report = clearance.access(parts, used)
    if not report:
        return ["no hub in the model"]
    out = []
    for r in report:
        where = f"{r.hub} {r.feature.name}"
        if r.blocked:
            out.append(f"{where}  BLOCKED by " + ", ".join(f"{label} {depth:.1f} deep" for label, depth in r.blocked))
        else:
            near = (", ".join(f"{label} {gap:.1f}" for label, gap in r.near[:3])
                    or f"nothing within {clearance.NEAR} LDU")
            out.append(f"{where}  clear, nearest {near}")
    if unknown := [p.label for p in parts if not p.shaped]:
        out.append(f"{len(unknown)} part(s) without geometry, not checked: {' '.join(unknown)}")
    blocked = [r.feature.name for r in report if r.blocked]
    unused = sorted(set("ABCDEF") - used)
    return out + [f"{len(blocked)} of {len(report)} hub feature(s) blocked"
                  + (f" ({', '.join(blocked)})" if blocked else "")
                  + (f"; port(s) {' '.join(unused)} not used, not checked" if unused else "")]


def _joints(model: Model) -> list[str]:
    report = joints.joint_report(model.joint_model, model.structure)
    findings = [w for w in report if w[0] not in ("summary", "not-checked")]
    return ["  ".join(w) for w in report if w[0] != "summary"] + [f"{len(findings)} joint finding(s); {report[-1][1]}"]


def _gears(model: Model) -> list[str]:
    r = joints.gear_report(model.joint_model, model.structure)
    out = [f"mesh  {a}  {b}  {kind}, {error:+.1f} LDU from the book distance" for a, b, kind, error in r.meshes]
    out += [f"idle  {g}  meshes nothing" for g in r.idle]
    out += ["jammed  " + "  ".join(w) for w in r.jammed]
    out += ["loose  " + "  ".join(w) for w in r.loose]
    out += [f"unknown  {g}  not in the gear table (geometry.TOOTHED)" for g in r.unknown]

    def axis(v: tuple[float, float, float]) -> str:
        i = max(range(3), key=lambda c: abs(v[c]))
        if abs(abs(v[i]) - math.hypot(*v)) > 1e-6:
            return "(" + " ".join(f"{c:.2f}" for c in v) + ")"
        return ("+" if v[i] > 0 else "-") + "XYZ"[i]

    out += [f"train  {t.port}  {t.motor} (output {axis(t.output)}) -> {' '.join(t.wheels) or 'its output'}  "
            f"ratio {t.ratio} ({float(t.ratio):.2f})  {t.sense}, turns about {axis(t.omega)}" for t in r.trains]
    return out + [f"{len(r.meshes)} mesh(es), {len(r.idle)} idle, {len(r.jammed)} jammed, {len(r.loose)} loose, "
                  f"{len(r.trains)} train(s)"]


def _tracks(model: Model) -> list[str]:
    found = tracks([(p.levels[-1][0], p) for p in model.placements])
    out = []
    for t in found:
        out.append(f"{t.name}: {t.links} links at ({t.centre[0]:.0f}, {t.centre[1]:.0f}, {t.centre[2]:.0f}), "
                   f"pitch {t.pitch:g}, placed {t.spacing:.2f} apart")
        for w in t.wheels:
            out.append(f"  wheel {'+'.join(w.labels)} at ({w.at[0]:.0f}, {w.at[1]:.0f}, {w.at[2]:.0f}): "
                       f"rim {w.rim:.1f}, links at {w.wrap:.1f} ({w.wrap_from})"
                       + ("" if w.on_loop else ", inside the loop"))
        if t.loop is None:
            out.append(f"  loop unknown: {len(t.wheels)} wheel(s) found inside the links")
        else:
            state = "SHORT" if t.slack < 0 else "loose by more than a link" if t.slack >= t.pitch else "closes"
            out.append(f"  loop {t.loop:.1f} LDU needs {t.loop / t.pitch:.2f} links; {t.links} x {t.pitch:g} = "
                       f"{t.links * t.pitch:g}, slack {t.slack:.1f} LDU: {state}")
        out += [f"  OPEN between {a} and {b}: {d:.1f} LDU apart" for a, b, d in t.gaps]
        out += [f"  {'INTERFERE' if c.gap < 0 else 'close'} {c.a} x {c.b}: rims {c.gap:.1f} LDU apart"
                for c in t.clashes]
        out += [f"  IN BAND {i.label}: {i.vertices} vertices inside the links, {i.depth:.1f} LDU deep"
                for i in t.intruders]
    if not found:
        return ["no track: the model has no tread links (57518, 88323)"]
    slack = ", ".join("unknown" if t.slack is None else f"{t.slack:.1f}" for t in found)
    return out + [f"{len(found)} track(s), slack {slack} LDU; {sum(len(t.gaps) for t in found)} gap(s), "
                  f"{sum(c.gap < 0 for t in found for c in t.clashes)} wheel interference(s), "
                  f"{sum(len(t.intruders) for t in found)} part(s) in a tread band"]


def _cables(model: Model) -> list[str]:
    cables = cable_reach(model.text, [(p.levels[-1][0], p) for p in model.placements])
    out = [f"hub {cables.hub}" if cables.hub else "no hub: no socket to reach"]
    short = unknown = 0
    for r in cables.reaches:
        head = f"{r.port} {r.part} ({r.kind or 'not a hub device'}, {r.role})"
        if r.device is None:
            out.append(f"{head}: the model has no such device for this line")
            continue
        exit = "" if r.exit_known else ", cable from the part's origin"
        if r.path is None:
            out.append(f"{head} {r.device}{exit}: no socket to measure to")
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
        out.append(f"{head} {r.device}{exit}: {need}; {state}{turns}")
    if not cables.reaches:
        return out + ["no ports: the model has no 0 !LC PORT lines"]
    return out + [f"{len(cables.reaches)} port(s): {short} short, {unknown} of unknown cable length"]


CHECKS: dict[str, Check] = {
    "validate": Check(_validate, repo=True, fails=lambda model: any(i.level == "error" for i in model.issues)),
    "insertions": Check(_insertions),
    "pins": Check(_pins),
    "overlap": Check(_overlap),
    "axles": Check(_axles),
    "assembly": Check(_assembly),
    "balance": Check(_balance),
    "balance-motion": Check(_balance_motion),
    "steps": Check(_steps),
    "clearance": Check(lambda model: clearance_report(model.parts)),
    "access": Check(_access),
    "joints": Check(_joints),
    "gears": Check(_gears),
    "tracks": Check(_tracks),
    "cables": Check(_cables),
}
