"""Checks against the real LDraw library and committed inventory data. Skipped until `lc fetch-ldraw` has run."""

import csv
from collections import Counter
from pathlib import Path

import pytest

from lego_creator.bom import load_id_map
from lego_creator.cli import main
from lego_creator.ldraw import Library
from lego_creator.ports import DEVICES

ROOT = Path(__file__).resolve().parents[1]
LIB = Library(ROOT / "ldraw", ROOT / "custom")
ID_MAP = load_id_map(ROOT / "inventory" / "id-map.csv")

pytestmark = pytest.mark.skipif(LIB.find("3001") is None, reason="LDraw library not fetched")

# Kit items that are not modelled in LDraw (packaging, cable, stickers) or whose print is not yet identified.
KNOWN_UNMAPPED = {"39881", "54187", "54190", "57277", "902097", "98138pr0062", "98138pr0076"}


@pytest.mark.parametrize("pid", sorted(ID_MAP))
def test_id_map_sources_are_real_non_alias_parts(pid):
    assert LIB.find(pid) is not None
    assert LIB.moved_to(pid) is None


@pytest.mark.parametrize("pid", sorted(DEVICES))
def test_devices_are_real_non_alias_parts(pid):
    assert LIB.find(pid) is not None
    assert LIB.moved_to(pid) is None


@pytest.mark.parametrize("kit", sorted(p.stem for p in (ROOT / "inventory").glob("*.csv") if p.stem != "id-map"))
def test_every_kit_part_is_reachable_from_ldraw(kit):
    mapped_targets = {k for targets in ID_MAP.values() for k, _, _ in targets}
    with (ROOT / "inventory" / f"{kit}.csv").open(newline="", encoding="utf-8") as f:
        unreachable = {
            r["part_num"]
            for r in csv.DictReader(f)
            if r["part_num"] not in mapped_targets
            and (LIB.find(r["part_num"]) is None or LIB.moved_to(r["part_num"]) is not None)
        }
    assert unreachable <= KNOWN_UNMAPPED


@pytest.mark.parametrize("path", sorted((ROOT / "templates").glob("*.mpd")), ids=lambda p: p.name)
def test_templates_resolve_without_errors(path):
    from lego_creator.ldraw import parse
    from lego_creator.validate import validate

    issues = validate(parse(path.read_text(encoding="utf-8"), default_name=path.name), LIB, None, ID_MAP)
    assert [i for i in issues if i.level == "error"] == []


# Defects a model is known to have and that wait for a fix: slug -> (why it waits, {finding key: count}), each key
# as `lc check` prints it after "not accepted". A waiver changes this test only - `lc check` still exits 1 for the
# model, and it is not done (CLAUDE.md). An error cannot be waived.
RIDGE = ("The ridge rule of `insertions` came after this version: pins go between parts that are both in place, or their "
         "ridge is drawn on the wrong side. Each fix is a revision of the model, so it waits for one.")
WAIVED: dict[str, tuple[str, dict[str, int]]] = {
    "excavator-1": (RIDGE, {
        "insertions/blocked base.ldr 18938 61332": 1,
        "insertions/blocked bucket.ldr 61332 32526": 2,
        "insertions/blocked bucket.ldr 6558 32526": 1,
        "insertions/blocked boom.ldr 61332 32271": 4,
        "insertions/blocked boom.ldr 3749 32271": 2,
        "insertions/blocked upper.ldr 61332 64179": 6,
        "insertions/blocked upper.ldr 32524 99773": 1,
        "insertions/blocked main.ldr 6558 base.ldr": 2,
        "insertions/blocked main.ldr 6558 64179": 3,
        "insertions/blocked main.ldr 61332 64179": 2,
        "insertions/blocked main.ldr tail.ldr 61332": 1,
    }),
    "plane-1": (RIDGE, {
        "insertions/blocked engine.ldr 6558 24119": 2,
        "insertions/blocked tail.ldr 14720 32278": 1,
        "insertions/blocked tail.ldr 14720 64179": 1,
        "insertions/blocked main.ldr 6558 39794": 2,
        "insertions/blocked main.ldr 6558 32316": 4,
        "insertions/blocked main.ldr 54696p01 61332": 1,
        "insertions/blocked main.ldr 61332 32316": 4,
        "insertions/blocked main.ldr 32316 6558": 2,
        "insertions/blocked main.ldr 54675 61332": 1,
        "insertions/blocked main.ldr 6558 39369": 10,
        "insertions/blocked main.ldr 6558 wing-r.ldr": 4,
        "insertions/blocked main.ldr 6558 wing-l.ldr": 4,
    }),
    "tank-2": (RIDGE, {
        "insertions/blocked turntable.ldr 18939 61332": 1,
        "insertions/blocked turret.ldr 61332 64179": 4,
        "insertions/blocked turret.ldr 61332 40490": 2,
        "insertions/blocked main.ldr 61332 39794": 6,
    }),
    "tank-3": (RIDGE, {
        "insertions/blocked turntable.ldr 18939 61332": 1,
        "insertions/blocked turret.ldr 61332 64179": 4,
        "insertions/blocked turret.ldr 61332 40490": 2,
        "insertions/blocked main.ldr 61332 39794": 6,
    }),
    "tank-5": (RIDGE, {
        "insertions/blocked side-l.ldr 32525 61332": 1,
        "insertions/blocked main.ldr side-l.ldr 6558": 1,
        "insertions/blocked main.ldr 6558 39793": 1,
    }),
}


@pytest.mark.parametrize("slug", sorted(p.parent.name for p in (ROOT / "models").glob("*/model.mpd")))
def test_every_model_passes_lc_check(slug, tmp_path, capsys):
    """No error, and no finding that is neither accepted in the model's findings.yaml nor waived above. A waiver
    the model no longer needs fails too."""
    code = main(["check", slug, "--out", str(tmp_path)])
    out = capsys.readouterr().out
    reason, waived = WAIVED.get(slug, ("no waiver", {}))
    assert reason.strip()
    assert not [line for line in out.splitlines() if line.startswith("error ")], out
    opened = Counter(line.removeprefix("not accepted").strip() for line in out.splitlines()
                     if line.startswith("not accepted"))
    assert opened == Counter(waived), out
    assert code == (1 if waived else 0), out
