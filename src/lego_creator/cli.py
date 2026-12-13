"""`lc` command line entry point."""

from __future__ import annotations

import argparse
import csv
import dataclasses
import datetime
import gzip
import io
import json
import os
import re
import shutil
import sys
import tomllib
import zipfile
from pathlib import Path

import yaml

from .bom import left, load_id_map, load_kits, to_kit_space
from .catalog import (
    all_metas,
    amend,
    built,
    kit_counts,
    load_model,
    mark_same,
    model_slug,
    new_meta,
    next_number,
    revise,
    updated,
)
from .check import CHECKS, Model, Repo, run
from .export import (
    ExportEnv,
    build_manual,
    build_site,
    finish_manuals,
    load_mission_views,
    write_assets,
)
from .fetch import download
from .findings import FindingsFileError, describe, judge, parse_accepted, yaml_key
from .geometry import Shapes
from .ldraw import Library, flatten, parse
from .rebrickable import extract_set_inventory
from .release import check_release, release_notes
from .render import RenderCache

# Editable install: src/lego_creator/cli.py -> repo root.
DEFAULT_ROOT = Path(__file__).resolve().parents[2]
LDRAW_URL = "https://library.ldraw.org/library/updates/complete.zip"
REBRICKABLE_URL = "https://cdn.rebrickable.com/media/downloads/{}.csv.gz"
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

MPD_TEMPLATE = """\
0 FILE main.ldr
0 {name}
0 Name: main.ldr
0 Author: {author}
0 // Port map: 0 !LC PORT <A-F> <ldraw part id> <role>
"""

SPEC_TEMPLATE = """\
# {name}

## Purpose

## What makes it recognisable

## Mechanism

## Load paths

## Ports

Declared in `model.mpd` as `0 !LC PORT` lines; `lc validate` checks them.

## Open questions

## Build results
"""

MISSIONS_TEMPLATE = """\
# SPIKE App word-block missions shown after the finished model (ADR 0003).
# Block ids and arguments: src/lego_creator/missions.py
[]
"""


def _fail(msg: str) -> int:
    print(f"error: {msg}", file=sys.stderr)
    return 2


def _owned_kits(root: Path) -> dict[str, int]:
    owned = root / ".local" / "owned.yaml"
    if owned.exists():
        return kit_counts((yaml.safe_load(owned.read_text(encoding="utf-8")) or {}).get("kits"))
    return {"45678-1": 1}


def _write_meta(d: Path, meta: dict) -> None:
    (d / "model.yaml").write_text(yaml.safe_dump(meta, sort_keys=False, allow_unicode=True), encoding="utf-8")


def _numbered_name(name: str | None, base_name: str | None, series: str, number: int) -> str:
    """Display name with the number: Korean names read "탱크 2호", others "Tank 2"."""
    if name is None and base_name is not None:
        name = re.sub(r"\s*\d+호?$", "", base_name)
    if name is None:
        name = series.replace("-", " ").title()
    return f"{name} {number}호" if re.search(r"[가-힣]", name) else f"{name} {number}"


def cmd_new(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    if not SLUG_RE.match(args.series):
        return _fail(f"series must match {SLUG_RE.pattern}")
    metas = all_metas(root)
    base = metas.get(args.base) if args.base else None
    if args.base and base is None:
        return _fail(f"--from {args.base}: no such model")
    number = next_number(metas, args.series)
    d = root / "models" / model_slug(args.series, number)
    if d.exists():
        return _fail(f"{d} already exists")
    d.mkdir(parents=True)
    name = _numbered_name(args.name, base and base.get("name"), args.series, number)
    if args.kit:
        kits = kit_counts(args.kit)
    else:
        kits = kit_counts(base.get("kits")) if base else _owned_kits(root)
    _write_meta(d, new_meta(name, args.series, number, kits, datetime.date.today().isoformat(), args.base))
    if base:
        src = root / "models" / args.base
        (d / "model.mpd").write_text(mark_same((src / "model.mpd").read_text(encoding="utf-8"), args.base),
                                     encoding="utf-8")
        shutil.copyfile(src / "missions.yaml", d / "missions.yaml")
        if (src / "findings.yaml").is_file():
            shutil.copyfile(src / "findings.yaml", d / "findings.yaml")
    else:
        (d / "model.mpd").write_text(MPD_TEMPLATE.format(name=name, author=args.author), encoding="utf-8")
        (d / "missions.yaml").write_text(MISSIONS_TEMPLATE, encoding="utf-8")
    (d / "spec.md").write_text(SPEC_TEMPLATE.format(name=name), encoding="utf-8")
    print(f"created {d}")
    return 0


def cmd_revise(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    d = root / "models" / args.slug
    if not (d / "model.yaml").exists():
        return _fail(f"{args.slug}: no such model")
    meta = yaml.safe_load((d / "model.yaml").read_text(encoding="utf-8")) or {}
    try:
        meta = (amend if args.amend else revise)(meta, args.message, datetime.date.today().isoformat())
    except ValueError as e:
        return _fail(f"{args.slug}: {e}")
    _write_meta(d, meta)
    print(f"{args.slug}: revision {meta['version']}{' amended' if args.amend else ''}")
    return 0


def cmd_built(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    d = root / "models" / args.slug
    if not (d / "model.yaml").exists():
        return _fail(f"{args.slug}: no such model")
    meta = yaml.safe_load((d / "model.yaml").read_text(encoding="utf-8")) or {}
    if args.version is not None and args.version not in {r.get("version") for r in meta.get("revisions") or []}:
        return _fail(f"{args.slug}: no revision {args.version}")
    meta = built(meta, args.message, datetime.date.today().isoformat(), args.version)
    _write_meta(d, meta)
    print(f"{args.slug}: build of version {meta['builds'][-1]['version']} recorded")
    return 0


def cmd_list(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    rows = [("MODEL", "NAME", "STATUS", "REV", "UPDATED", "BUILT", "BASED ON")]
    metas = all_metas(root)
    for slug in sorted(metas, key=lambda s: (str(metas[s].get("series", s)), int(metas[s].get("number", 0)))):
        m = metas[slug]
        if args.series and m.get("series") != args.series:
            continue
        if args.status and m.get("status") != args.status:
            continue
        builds = [b["version"] for b in m.get("builds") or []]
        rows.append((slug, str(m.get("name", "")), str(m.get("status", "")), str(m.get("version", "")), updated(m),
                     str(max(builds)) if builds else "-", str(m.get("based_on", "-"))))
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip())
    return 0


def _slug_model(root: Path, lib: Library, slug: str) -> Model:
    mpd = root / "models" / slug / "model.mpd"
    return Model(mpd.read_text(encoding="utf-8"), Shapes(lib.roots), mpd.name, Repo(root, lib, slug))


def cmd_validate(root: Path, lib: Library, args: argparse.Namespace) -> int:
    report = run(_slug_model(root, lib, args.slug), "validate")
    print("\n".join(report.lines))
    return 1 if any(f.severity == "error" for f in report.findings) else 0


def cmd_insertions(root: Path, lib: Library, args: argparse.Namespace) -> int:
    print("\n".join(run(_slug_model(root, lib, args.slug), "insertions").lines))
    return 0


def cmd_check(root: Path, lib: Library, args: argparse.Namespace) -> int:
    if args.target.endswith(".mpd"):
        path = Path(args.target)
        if not path.is_file():
            return _fail(f"no file {args.target}")
        name, model = path.stem, Model(path.read_text(encoding="utf-8"), Shapes(lib.roots), path.name)
        accepted = {}
    else:
        if not (root / "models" / args.target / "model.mpd").is_file():
            return _fail(f"no model at models/{args.target}")
        name = args.target
        model = _slug_model(root, lib, args.target)
        listed = root / "models" / args.target / "findings.yaml"
        try:
            accepted = parse_accepted(listed.read_text(encoding="utf-8")) if listed.is_file() else {}
        except (FindingsFileError, yaml.YAMLError) as e:
            print(f"error: {listed}: {e}", file=sys.stderr)
            return 1
    out = (args.out or root / ".verify" / f"model-{name}").resolve()
    out.mkdir(parents=True, exist_ok=True)
    reports = []
    for check in (c for c in CHECKS if c in args.only):
        report = run(model, check)
        if not report.skipped:
            text = "\n".join([f"$ lc check {args.target} --only {check}", *report.lines]) + "\n"
            (out / f"{check}.txt").write_text(text, encoding="utf-8")
        print(f"{check:<9} {report.lines[-1]}")
        reports.append(report)
    verdict = judge([f for r in reports for f in r.findings], accepted, [r.name for r in reports if not r.skipped])
    for status, f in verdict.statuses:
        if status in ("error", "not accepted"):
            print(describe(status, f))
    print(f"{verdict.count('accepted')} accepted finding(s), {verdict.count('note')} note(s)")
    for key, n, found in verdict.stale:
        print(f"no longer found  {yaml_key(key)}  (accepted {n}, found {found})")
    (out / "findings.txt").write_text("".join(describe(s, f) + "\n" for s, f in verdict.statuses), encoding="utf-8")
    print(f"evidence: {out}")
    return 1 if verdict.failed else 0


def _check_names(value: str) -> list[str]:
    names = value.split(",")
    if unknown := [n for n in names if n not in CHECKS]:
        raise argparse.ArgumentTypeError(f"no check {', '.join(unknown)}; the checks are {', '.join(CHECKS)}")
    return names


def cmd_bom(root: Path, lib: Library, args: argparse.Namespace) -> int:
    meta, mpd = load_model(root, args.slug)
    bom = flatten(parse(mpd.read_text(encoding="utf-8"), default_name=mpd.name))
    if args.left:
        required = to_kit_space(bom, load_id_map(root / "inventory" / "id-map.csv"))
        print("kit_part,color,have,used,left")
        for row in left(required, load_kits(root, kit_counts(meta.get("kits")))):
            print(",".join(map(str, row)))
        return 0
    print("part,color,qty,title")
    for (pid, color), n in sorted(bom.items()):
        print(f"{pid},{color},{n},{lib.title(pid) or '?'}")
    return 0


def cmd_fetch_ldraw(root: Path, _lib: Library, _args: argparse.Namespace) -> int:
    z = download(LDRAW_URL, root / ".cache" / "dl" / "complete.zip")
    with zipfile.ZipFile(z) as zf:
        zf.extractall(root)  # archive entries are rooted at ldraw/
    print(f"extracted to {root / 'ldraw'}")
    return 0


def _read_gz_csv(path: Path) -> list[dict[str, str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def cmd_import_inventory(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    dl = root / ".cache" / "dl"
    tables = {t: _read_gz_csv(download(REBRICKABLE_URL.format(t), dl / f"{t}.csv.gz"))
              for t in ("inventories", "inventory_parts", "parts")}
    names = {r["part_num"]: r["name"] for r in tables["parts"]}
    for set_num in args.sets:
        rows = extract_set_inventory(tables["inventories"], tables["inventory_parts"], names, set_num)
        if not rows:
            return _fail(f"set {set_num} not found in Rebrickable data")
        out = root / "inventory" / f"{set_num}.csv"
        out.parent.mkdir(parents=True, exist_ok=True)
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["part_num", "color_id", "quantity", "name"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        out.write_text(buf.getvalue(), encoding="utf-8")
        print(f"{out}: {len(rows)} rows, {sum(int(r['quantity']) for r in rows)} parts")
    return 0


def _export_env(root: Path, args: argparse.Namespace) -> ExportEnv:
    tokens = json.loads((root / "design" / "brick-steps.tokens.json").read_text(encoding="utf-8"))
    return ExportEnv(args.ldraw_dir, root / "custom", tokens, root / ".cache" / "leocad", root / ".cache" / "fonts")


def cmd_site(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    out = args.out or root / "site"
    env = _export_env(root, args)
    if args.render_cache:
        env = dataclasses.replace(env, render_cache=RenderCache(args.render_cache))
    cards, lab = build_site(root, out, env, pdf=not args.no_pdf)
    print(f"{out}: {len(cards)} manual(s): {', '.join(c.slug for c in cards) or 'none'}; "
          f"lab: {', '.join(c.slug for c in lab) or 'none'}")
    if cache := env.render_cache:
        # Pruned only after a whole site build, which uses every picture the site needs.
        print(f"render cache: {cache.reused} reused, {cache.rendered} rendered, {cache.prune()} removed")
    return 0


def cmd_instructions(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    meta, mpd = load_model(root, args.slug)
    out = args.out or root / "models" / args.slug / "out" / "manual"
    env = _export_env(root, args)
    write_assets(out / "assets", env.tokens)
    manual = build_manual(
        meta.get("name", args.slug), args.slug, mpd.read_text(encoding="utf-8"), env, out,
        thumbs_dir=out / "parts", thumbs_href="parts/", assets_href="assets/", sw_href=None, manifest_href=None,
        pdf=not args.no_pdf, intro=(meta.get("story") or {}).get("intro"), missions=load_mission_views(root, mpd.parent, meta),
    )
    finish_manuals(out, [manual], env, pdf=not args.no_pdf)
    print(f"{out / 'index.html'}: {manual.card.step_count} steps, {manual.card.part_count} parts")
    return 0


def cmd_release_check(root: Path, _lib: Library, args: argparse.Namespace) -> int:
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    problems = check_release(args.tag, version, changelog)
    for p in problems:
        print(f"error: {p}", file=sys.stderr)
    if problems:
        return 1
    print(release_notes(changelog, args.tag.removeprefix("v")))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lc", description="LEGO SPIKE Prime model tooling")
    p.add_argument("--root", type=Path, default=Path(os.environ.get("LC_ROOT", DEFAULT_ROOT)))
    p.add_argument("--ldraw", type=Path, default=None, help="LDraw library dir (default: $LDRAWDIR or <root>/ldraw)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("new", help="scaffold the next model of a series: models/<series>-<n>")
    s.add_argument("series", help="e.g. tank; the model becomes tank-1, tank-2, ...")
    s.add_argument("--name", help="display name of the series; the number is appended (default: from --from, else the series)")
    s.add_argument("--from", dest="base", metavar="SLUG", help="start from a copy of this model and record it as based_on")
    s.add_argument("--kit", action="append", help="kit set id, repeat for multiple copies (default: .local/owned.yaml, else 45678-1)")
    s.add_argument("--author", default="")
    s.set_defaults(func=cmd_new)

    s = sub.add_parser("revise", help="record a new revision of a model (version, date, note)")
    s.add_argument("slug")
    s.add_argument("-m", "--message", required=True, help="what changed, one line")
    s.add_argument("--amend", action="store_true",
                   help="replace the note and date of the latest revision; only before that revision is merged, "
                        "which this command cannot check")
    s.set_defaults(func=cmd_revise)

    s = sub.add_parser("built", help="record that a version of a model was really built (version, date, note)")
    s.add_argument("slug")
    s.add_argument("--version", type=int, help="the version that was built (default: the current one)")
    s.add_argument("-m", "--message", required=True, help="what the build showed, one line")
    s.set_defaults(func=cmd_built)

    s = sub.add_parser("list",
                       help="list models with status, revision, last change, latest version built and base model")
    s.add_argument("--series")
    s.add_argument("--status")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("validate", help="check parts, kit inventory, ports, catalog fields and missions")
    s.add_argument("slug")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("insertions", help="how the 3D step view brings each part in, in build order")
    s.add_argument("slug")
    s.set_defaults(func=cmd_insertions)

    s = sub.add_parser("check", help="run every model check, keep each report; exit 1 on an error or on a finding "
                                     "that models/<slug>/findings.yaml does not accept")
    s.add_argument("target", metavar="SLUG|FILE.mpd", help="a model slug, or an .mpd file (lc validate is skipped)")
    s.add_argument("--only", type=_check_names, default=list(CHECKS), metavar="NAME,...",
                   help=f"run only these checks: {', '.join(CHECKS)}")
    s.add_argument("--out", type=Path, help="where the reports go (default: <root>/.verify/model-<slug or file name>)")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("bom", help="print flattened BOM in LDraw ids")
    s.add_argument("slug")
    s.add_argument("--left", action="store_true", help="what the model's kits still have, by kit part and colour")
    s.set_defaults(func=cmd_bom)

    s = sub.add_parser("instructions", help="export one model's manual (HTML + PDF) via LeoCAD")
    s.add_argument("slug")
    s.add_argument("--out", type=Path, help="default: models/<slug>/out/manual")
    s.add_argument("--no-pdf", action="store_true")
    s.set_defaults(func=cmd_instructions)

    s = sub.add_parser("site", help="build the gallery, manuals and the hidden lab of drafts (GitHub Pages) via LeoCAD")
    s.add_argument("--out", type=Path, help="default: <root>/site")
    s.add_argument("--no-pdf", action="store_true")
    s.add_argument("--render-cache", type=Path, metavar="DIR",
                   help="reuse pictures from earlier builds kept in DIR; keeps only what this build used")
    s.set_defaults(func=cmd_site)

    s = sub.add_parser("release-check", help="check tag, pyproject and CHANGELOG agree; print the release notes")
    s.add_argument("tag", help="e.g. v0.0.1")
    s.set_defaults(func=cmd_release_check)

    s = sub.add_parser("fetch-ldraw", help="download and extract the official LDraw library")
    s.set_defaults(func=cmd_fetch_ldraw)

    s = sub.add_parser("import-inventory", help="write inventory/<set>.csv from Rebrickable bulk data")
    s.add_argument("sets", nargs="+", metavar="SET", help="e.g. 45678-1")
    s.set_defaults(func=cmd_import_inventory)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root: Path = args.root
    ldraw = args.ldraw or Path(os.environ.get("LDRAWDIR", root / "ldraw"))
    args.ldraw_dir = ldraw
    return args.func(root, Library(ldraw, root / "custom"), args)


if __name__ == "__main__":
    sys.exit(main())
