"""Every check on one model, in one process (`lc check`): the model is parsed and its joints found once, and each
check reports from that. A report is lines whose last is its summary, and the findings those lines name (ADR 0008).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from . import assembly, clearance, joints
from .balance import Stance, balance_report, part_mass
from .bom import load_id_map, load_kits, load_unknown_parts
from .cable_reach import LDU_PER_MM, cable_reach
from .catalog import all_metas, check_catalog, check_same, kit_counts, load_model
from .findings import Finding, Severity, unnumbered
from .geometry import BUSHES, PIN_LIKE, Shapes
from .insertion import FROM_ABOVE, insertions
from .instructions import plan
from .ldraw import Document, Library, parse, part_id
from .missions import check_missions, parse_missions
from .ports import DEVICES, parse_ports
from .raster import hidden
from .report import Issue
from .tracks import Outside, tracks
from .validate import validate

if TYPE_CHECKING:
    from .structure import Bodies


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
    def bodies(self) -> Bodies:
        from . import structure  # loads scipy, which `lc validate` and `lc site` must not (ADR 0009)

        return structure.bodies(self.joint_model, self.structure.joints, self.structure.skipped)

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

        def text_of(other: str) -> str | None:
            path = root / "models" / other / "model.mpd"
            return path.read_text(encoding="utf-8") if path.is_file() else None

        issues += check_same(self.text, text_of)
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
    findings: list[Finding] = field(default_factory=list)
    skipped: bool = False  # the check needs the repository and the model is a file; `lines` says so


@dataclass
class Out:
    """A report as a check writes it: each line, and the finding a line states."""

    check: str
    lines: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def add(self, line: str, kind: str | None = None, *parts: str, severity: Severity = "finding") -> None:
        self.lines.append(line)
        if kind is not None:
            self.also(kind, *parts, severity=severity)

    def also(self, kind: str, *parts: str, severity: Severity = "finding") -> None:
        """One more finding stated by the last line."""
        self.findings.append(Finding(self.check, kind, severity, parts, self.lines[-1].strip()))


@dataclass(frozen=True)
class Check:
    write: Callable[[Model, Out], None]
    repo: bool = False  # reads Model.repo, so a file is skipped


def run(model: Model, name: str) -> Report:
    check = CHECKS[name]
    if check.repo and model.repo is None:
        return Report(name, [f"skipped: {Path(model.name).stem} is a file, not a slug"], skipped=True)
    out = Out(name)
    check.write(model, out)
    return Report(name, out.lines, out.findings)


_FILE_NAME = re.compile(r"[^\s()]+\.(?:dat|ldr|mpd)\b")


def _issue_parts(message: str) -> tuple[str, ...]:
    """The names in a validate message: the subject before its colon without "line N", then every part and
    submodel file name after it; never a line number or an angle."""
    subject, colon, rest = message.partition(": ")
    if not colon:
        subject, rest = "", message
    subject = " ".join(re.sub(r"\bline \d+\b", "", subject).split())
    return tuple(([subject] if subject else []) + _FILE_NAME.findall(rest))


def _validate(model: Model, out: Out) -> None:
    issues = model.issues
    errors = sum(i.level == "error" for i in issues)
    for i in issues:
        out.add(f"{i.level:7} {i.code:20} {i.message}", i.code, *_issue_parts(i.message),
                severity="error" if i.level == "error" else "finding")
    out.add(f"{model.repo.slug}: {errors} error(s), {len(issues) - errors} warning(s)")


def _insertions(model: Model, out: Out) -> None:
    doc = model.doc
    arrivals = insertions(doc, model.shapes)
    sections = plan(doc)
    width = max(len(s.submodel) for s in sections)
    rows = []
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
            if a.blocked_by is None:
                out.add(row.rstrip())
            else:
                out.add(row.rstrip(), "blocked", sub.name, part, part_id(sub.refs[a.blocked_by].name))
            rows.append(a)
    above = sum(a.side == FROM_ABOVE for a in rows)
    out.add(f"{len(rows)} reference(s): {above} from above, {len(rows) - above} from the side, "
            f"{sum(a.blocked_by is not None for a in rows)} blocked, "
            f"{sum(a.rule == 'override' for a in rows)} set by 0 !LC INSERT")


def _pins(model: Model, out: Out, tolerance: float = 1.0) -> None:
    hits = assembly.shared_holes(model.placements, tolerance)
    for a, b, axis, rest, lo, hi in hits:
        out.add(f"{a}  x  {b}  along {axis} at {rest}: {lo:.0f}..{hi:.0f}", "shared-hole", a, b)
    out.add(f"{len(hits)} pin or axle pair(s) sharing a hole")


def _overlap(model: Model, out: Out, tolerance: float = 2.0) -> None:
    hits, compared = assembly.overlaps(model.placements, tolerance)
    for a, b, depth in hits:
        out.add(f"{a}  x  {b}  overlap " + " ".join(f"{ax}{d:.0f}" for ax, d in zip("XYZ", depth)), "candidate", a, b)
    out.add(f"{len(hits)} candidate overlap(s) deeper than {tolerance:g} LDU among {compared} parts")


# The fields of each kind of row that are part labels; the first field of a row is its kind.
_AXLE_PARTS = {"touches-only": (1,), "gear-free": (1, 3), "gear-play": (1, 3), "axle-free": (1,), "axle-play": (1,)}
_ASSEMBLY_PARTS = {"floating": (1,), "pin-blocked": (1,), "no-slide": (1,)}
_JOINT_PARTS = {"floating": (1,), joints.PIN_IN_AXLE: (1, 2), "blocked-hole": (1, 2)}


def _rows(out: Out, report: list[tuple[str, ...]], parts: dict[str, tuple[int, ...]]) -> None:
    for w in report:
        out.add("  ".join(w), w[0], *(w[i] for i in parts[w[0]]))


def _axles(model: Model, out: Out) -> None:
    report = assembly.axle_report(model.placements, model.structure)
    _rows(out, report, _AXLE_PARTS)
    out.add(f"{len(report)} axle finding(s)")


def _assembly(model: Model, out: Out) -> None:
    report = assembly.assembly_report(model.placements)
    _rows(out, report, _ASSEMBLY_PARTS)
    out.add(f"{len(report)} assembly finding(s)")


def _balance(model: Model, out: Out) -> None:
    b = balance_report(model.placements)
    state = "inside" if b["inside"] else "OUTSIDE"
    out.add(f"mass about {b['mass']:.0f} g, centre of gravity x {b['cg'][0]:.0f} z {b['cg'][1]:.0f}, "
            f"floor y {b['floor']:.0f}")
    out.add("floor contacts (x, z): " + " ".join(f"({x:.0f}, {z:.0f})" for x, z in b["support"]))
    out.add(f"centre of gravity is {state} the contacts, {b['margin']:.0f} LDU from the nearest edge",
            None if b["inside"] else "outside")


def _balance_motion(model: Model, out: Out) -> None:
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

    def outside(pose) -> str | None:
        return "outside" if -math.inf < pose.margin <= 0 else None

    out.add(f"mass about {stance.mass:.0f} g; as drawn: {told(sweep.rest)}")
    for t in stance.turnings:
        pose = sweep.alone[t.label]
        out.add(f"{t.label} ({t.role}, {t.start:g}..{t.end:g}°) alone, worst at {angles(pose)}: {told(pose)}")
    if not stance.turnings:
        out.add(f"no 0 !LC TURN sub-assembly; as drawn: {told(sweep.rest)}", outside(sweep.rest))
    else:
        out.add(f"worst of {sweep.poses} pose(s), {sweep.step:g}° apart, at {angles(sweep.worst)}: "
                f"{told(sweep.worst)}", outside(sweep.worst))


def _steps(model: Model, out: Out, most: int = 10) -> None:
    sizes = assembly.step_sizes(model.text)
    big = [s for s in sizes if s[2] > most]
    for name, step, count in big:
        out.add(f"{name} step {step}: {count} parts", "big-step", name)
    out.add(f"{len(sizes)} steps, {len(big)} above {most} parts")


def _visible(model: Model, out: Out) -> None:
    found = hidden(model.doc, model.shapes)
    inside = 0
    for h in found:
        # A child finds a pin, an axle or a bush by the hole or the axle it goes into or onto.
        small = h.part in PIN_LIKE or h.part in BUSHES
        inside += small
        out.add(f"{h.submodel}  step {h.step}  {h.part}  {h.copies} of {h.copies} hidden in the step picture and in "
                "the 3D view as it opens", "hidden", h.submodel, h.part, severity="note" if small else "finding")
    out.add(f"{len(found)} kind(s) of new part hidden in their step, {inside} of them pins, axles or bushes")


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
        out.append(_without_geometry(unknown))
    span = ("the model" if where == clearance.EVERYWHERE
            else f"x {where.x[0]:.0f}..{where.x[1]:.0f} z {where.z[0]:.0f}..{where.z[1]:.0f}")
    if not found:
        return out + [f"no part over {span}, floor y {at:.1f}"]
    p, y = found[0]
    return out + [f"lowest over {span}: {p.label} {at - y:.1f} LDU above the floor at y {at:.1f}, {len(found)} part(s)"]


def _without_geometry(labels: list[str]) -> str:
    return f"{len(labels)} part(s) without geometry, not checked: {' '.join(labels)}"


def _clearance(model: Model, out: Out) -> None:
    unknown = [p.label for p in model.parts if not p.shaped]
    note = _without_geometry(unknown) if unknown else None
    for line in clearance_report(model.parts):
        out.add(line, "no-geometry" if line == note else None, severity="note")


def _access(model: Model, out: Out) -> None:
    parts = model.parts
    used = {a.port for a in parse_ports(model.doc)[0]}
    report = clearance.access(parts, used)
    if not report:
        out.add("no hub in the model")
        return
    for r in report:
        where = f"{r.hub} {r.feature.name}"
        if r.blocked:
            out.add(f"{where}  BLOCKED by " + ", ".join(f"{label} {depth:.1f} deep" for label, depth in r.blocked),
                    "blocked", r.hub, r.feature.name, *(label for label, _ in r.blocked))
        else:
            near = (", ".join(f"{label} {gap:.1f}" for label, gap in r.near[:3])
                    or f"nothing within {clearance.NEAR} LDU")
            out.add(f"{where}  clear, nearest {near}")
    if unknown := [p.label for p in parts if not p.shaped]:
        out.add(_without_geometry(unknown), "no-geometry", severity="note")
    blocked = [r.feature.name for r in report if r.blocked]
    unused = sorted(set("ABCDEF") - used)
    out.add(f"{len(blocked)} of {len(report)} hub feature(s) blocked"
            + (f" ({', '.join(blocked)})" if blocked else "")
            + (f"; port(s) {' '.join(unused)} not used, not checked" if unused else ""))


def _joints(model: Model, out: Out) -> None:
    report = joints.joint_report(model.joint_model, model.structure)
    rows = [w for w in report if w[0] != "summary"]
    for w in rows:
        if w[0] == "not-checked":
            out.add("  ".join(w), "not-checked", w[1], severity="note")
        else:
            # A group's "and N more" counts every part added to it anywhere, which may not change the key.
            out.add("  ".join(w), w[0], *(re.sub(r" and \d+ more$", "", w[i]) for i in _JOINT_PARTS[w[0]]))
    findings = [w for w in rows if w[0] != "not-checked"]
    out.add(f"{len(findings)} joint finding(s); {report[-1][1]}")


def _mechanisms(model: Model, out: Out) -> None:
    from . import structure

    m = structure.mechanisms(model.bodies)
    for motion, blocked in m.declared:
        how = "about" if motion.kind == "turn" else "along"
        what = f"{motion.kind} {motion.label} ({motion.role}) {how} {motion.line}"
        if blocked:
            out.add(f"blocked  {what}: the joints hold it", "blocked", motion.label)
        else:
            out.add(f"declared {what}")
    for f in m.free:
        how = f"{'turns about' if f.turns else 'slides along'} {f.line}"
        if f.count > 1:
            how = f"{f.count} independent motions, the first {how}"
        out.add(f"free-motion  {'  '.join(f.bodies)}  {how}", "free-motion", *sorted(f.bodies, key=unnumbered))
    out.add(f"{sum(f.count for f in m.free)} free motion(s) in {len(m.free)} group(s), "
            f"{sum(b for _, b in m.declared)} of {len(m.declared)} declared motion(s) blocked; {m.bodies} bodies, "
            f"{m.spinning} turning on their own line (wheels, gears, motor outputs, shafts)")


def _axis(v: tuple[float, float, float]) -> str:
    i = max(range(3), key=lambda c: abs(v[c]))
    if abs(abs(v[i]) - math.hypot(*v)) > 1e-6:
        return "(" + " ".join(f"{c:.2f}" for c in v) + ")"
    return ("+" if v[i] > 0 else "-") + "XYZ"[i]


def _play(model: Model, out: Out) -> None:
    from . import structure

    levers = structure.play(model.bodies)
    measured = [w for w in levers if not math.isinf(w.lever)]
    high = 0
    for w in levers:
        j = w.joint
        if math.isinf(w.lever):
            out.add(f"{w.wheel}  moves without bound: a free motion (mechanisms)")
        elif j is None:
            out.add(f"{w.wheel}  lever 0.00 c, no joint with play moves it; every joint at c: {w.total:.2f} c")
        else:
            finding = round(w.lever, 2) >= structure.LEVER
            high += finding
            out.add(f"{w.wheel}  lever {w.lever:.2f} c across {_axis(w.across).lstrip('+-')}, {j.a} in {j.b} "
                    f"({j.kind}, {j.span[1] - j.span[0]:.1f} LDU engaged); every joint at c: {w.total:.2f} c",
                    "lever" if finding else None, w.wheel, j.b)
    summary = f"{len(measured)} wheel(s) measured, {high} with a lever of {structure.LEVER:g} c or more"
    if len(measured) < len(levers):
        summary += f", {len(levers) - len(measured)} free to move"
    if measured:
        top = max(measured, key=lambda w: w.lever)
        summary += f"; largest {top.lever:.2f} c at {top.wheel}"
        if top.joint is not None:
            summary += f" ({top.joint.a} in {top.joint.b})"
    out.add(summary)


def _bearings(model: Model, out: Out) -> None:
    from . import structure

    b = structure.bearings(model.bodies)
    for w in b.one_way:
        out.add(f"{w.wheel}  {_axis(w.side)} side held along {_axis(w.along).lstrip('+-')} only by "
                f"{' '.join(w.bearings)}; free along {_axis(w.free).lstrip('+-')}", "one-way", w.wheel, w.bearings[0])
        for part in w.bearings[1:]:
            out.also("one-way", w.wheel, part)
    out.add(f"{b.wheels} wheel(s), {b.bearings} bearing(s), {len(b.one_way)} side(s) held one way only")


def _gears(model: Model, out: Out) -> None:
    r = joints.gear_report(model.joint_model, model.structure)
    for a, b, kind, error in r.meshes:
        out.add(f"mesh  {a}  {b}  {kind}, {error:+.1f} LDU from the book distance")
    for g in r.idle:
        out.add(f"idle  {g}  meshes nothing", "idle", g)
    for w in r.jammed:
        out.add("jammed  " + "  ".join(w), "jammed", w[1], w[2])
    for w in r.loose:
        out.add("loose  " + "  ".join(w), "loose", w[0], w[1])
    for g in r.unknown:
        out.add(f"unknown  {g}  not in the gear table (geometry.TOOTHED)", "unknown", g, severity="note")

    for t in r.trains:
        out.add(f"train  {t.port}  {t.motor} (output {_axis(t.output)}) -> {' '.join(t.wheels) or 'its output'}  "
                f"ratio {t.ratio} ({float(t.ratio):.2f})  {t.sense}, turns about {_axis(t.omega)}")
    out.add(f"{len(r.meshes)} mesh(es), {len(r.idle)} idle, {len(r.jammed)} jammed, {len(r.loose)} loose, "
            f"{len(r.trains)} train(s)")


def _tracks(model: Model, out: Out) -> None:
    found = tracks([(p.levels[-1][0], p) for p in model.placements])
    if not found:
        out.add("no track: the model has no tread links (57518, 88323)")
        return
    turning = {p.label for p in model.parts if p.turns}
    outside = 0
    for t in found:
        out.add(f"{t.name}: {t.links} links at ({t.centre[0]:.0f}, {t.centre[1]:.0f}, {t.centre[2]:.0f}), "
                f"pitch {t.pitch:g}, placed {t.spacing:.2f} apart")
        for w in t.wheels:
            out.add(f"  wheel {'+'.join(w.labels)} at ({w.at[0]:.0f}, {w.at[1]:.0f}, {w.at[2]:.0f}): "
                    f"rim {w.rim:.1f}, links at {w.wrap:.1f} ({w.wrap_from})"
                    + ("" if w.on_loop else ", inside the loop"))
        if t.loop is None:
            out.add(f"  loop unknown: {len(t.wheels)} wheel(s) found inside the links", "loop-unknown", t.name,
                    severity="note")
        else:
            state, kind = (("SHORT", "short") if t.slack < 0 else ("loose by more than a link", "loose")
                           if t.slack >= t.pitch else ("closes", None))
            out.add(f"  loop {t.loop:.1f} LDU needs {t.loop / t.pitch:.2f} links; {t.links} x {t.pitch:g} = "
                    f"{t.links * t.pitch:g}, slack {t.slack:.1f} LDU: {state}", kind, t.name)
        for a, b, d in t.gaps:
            out.add(f"  OPEN between {a} and {b}: {d:.1f} LDU apart", "open", a, b)
        for c in t.clashes:
            if c.gap < 0:
                out.add(f"  INTERFERE {c.a} x {c.b}: rims {c.gap:.1f} LDU apart", "interfere", c.a, c.b)
            else:
                out.add(f"  close {c.a} x {c.b}: rims {c.gap:.1f} LDU apart", "close", c.a, c.b, severity="note")
        for i in t.intruders:
            out.add(f"  IN BAND {i.label}: {i.vertices} vertices inside the links, {i.depth:.1f} LDU deep",
                    "in-band", i.label)
        alike: dict[str, list[Outside]] = {}
        for o in t.outside:
            if o.label not in turning:  # a turning sub-assembly sweeps past the tracks anyway
                alike.setdefault(unnumbered(o.label), []).append(o)
        for group in alike.values():
            worst = max(group, key=lambda o: o.past)
            more = f", and {len(group) - 1} more like it" if len(group) > 1 else ""
            out.add(f"  OUTSIDE {worst.label}: {worst.past:.1f} LDU past the links' outer face{more}",
                    "outside", worst.label)
            outside += len(group)
    slack = ", ".join("unknown" if t.slack is None else f"{t.slack:.1f}" for t in found)
    out.add(f"{len(found)} track(s), slack {slack} LDU; {sum(len(t.gaps) for t in found)} gap(s), "
            f"{sum(c.gap < 0 for t in found for c in t.clashes)} wheel interference(s), "
            f"{sum(len(t.intruders) for t in found)} part(s) in a tread band, {outside} outside the tracks")


def _cables(model: Model, out: Out) -> None:
    cables = cable_reach(model.text, [(p.levels[-1][0], p) for p in model.placements])
    out.add(f"hub {cables.hub}" if cables.hub else "no hub: no socket to reach")
    short = unknown = 0
    for r in cables.reaches:
        head = f"{r.port} {r.part} ({r.kind or 'not a hub device'}, {r.role})"
        if r.device is None:
            out.add(f"{head}: the model has no such device for this line")
            continue
        exit = "" if r.exit_known else ", cable from the part's origin"
        if r.path is None:
            out.add(f"{head} {r.device}{exit}: no socket to measure to")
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
        out.add(f"{head} {r.device}{exit}: {need}; {state}{turns}")
        if r.margin is None:
            out.also("length-unknown", r.device)
        elif r.margin < 0:
            out.also("short", r.device)
        if r.turns:
            out.also("twists", r.device, *r.turns)
        if not r.exit_known:
            out.also("from-origin", r.device, severity="note")
    if not cables.reaches:
        out.add("no ports: the model has no 0 !LC PORT lines")
        return
    out.add(f"{len(cables.reaches)} port(s): {short} short, {unknown} of unknown cable length")


CHECKS: dict[str, Check] = {
    "validate": Check(_validate, repo=True),
    "insertions": Check(_insertions),
    "pins": Check(_pins),
    "overlap": Check(_overlap),
    "axles": Check(_axles),
    "assembly": Check(_assembly),
    "balance": Check(_balance),
    "balance-motion": Check(_balance_motion),
    "steps": Check(_steps),
    "visible": Check(_visible),
    "clearance": Check(_clearance),
    "access": Check(_access),
    "joints": Check(_joints),
    "mechanisms": Check(_mechanisms),
    "play": Check(_play),
    "bearings": Check(_bearings),
    "gears": Check(_gears),
    "tracks": Check(_tracks),
    "cables": Check(_cables),
}
