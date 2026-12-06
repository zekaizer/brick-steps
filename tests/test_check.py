"""`lc check`: every model check in one run, each report kept as a file. Most tests need `lc fetch-ldraw`."""

from pathlib import Path

import pytest

from lego_creator.cli import main

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_LIB = Path(__file__).parent / "fixtures" / "ldraw"
CHECKS = ["validate", "insertions", "pins", "overlap", "axles", "assembly", "balance", "balance-motion", "steps",
          "clearance", "access", "joints", "gears", "tracks", "cables"]
needs_ldraw = pytest.mark.skipif(not (ROOT / "ldraw" / "parts" / "3001.dat").is_file(),
                                 reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"


def model(*steps, extra=""):
    body = "".join("".join(f"1 {line}\n" for line in step) + "0 STEP\n" for step in steps)
    return f"0 FILE main.ldr\n0 test\n{body}0 NOFILE\n{extra}"


def report(path: Path, name: str, out: Path) -> list[str]:
    """The lines `lc check FILE --only NAME` keeps, without the command line above them."""
    assert main(["check", str(path), "--only", name, "--out", str(out)]) == 0
    kept = out / f"{name}.txt"
    assert kept.is_file()
    return kept.read_text(encoding="utf-8").splitlines()[1:]


@needs_ldraw
def test_check_keeps_every_report_of_a_model_and_prints_each_summary(tmp_path, capsys):
    assert main(["check", "tank-1", "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == len(CHECKS) + 1 and out[-1] == f"evidence: {tmp_path.resolve()}"
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(f"{name}.txt" for name in CHECKS)
    for name, line in zip(CHECKS, out):
        kept = (tmp_path / f"{name}.txt").read_text(encoding="utf-8").splitlines()
        assert kept[0] == f"$ lc check tank-1 --only {name}"
        assert line == f"{name:<9} {kept[-1]}"
    assert out[0].startswith("validate  tank-1: 0 error(s), ")
    assert out[CHECKS.index("pins")] == "pins      0 pin or axle pair(s) sharing a hole"


@needs_ldraw
def test_only_runs_the_named_checks_in_their_order(tmp_path, capsys):
    assert main(["check", "tank-1", "--only", "steps,pins", "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert [line.split()[0] for line in out] == ["pins", "steps", "evidence:"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["pins.txt", "steps.txt"]


@needs_ldraw
def test_a_file_is_checked_without_validate_into_a_folder_named_after_it(tmp_path, capsys):
    path = tmp_path / "variant.mpd"
    path.write_text(model([f"15 0 0 0 {I} 32316.dat"], [f"15 0 -20 0 {I} 32316.dat"]))
    root = tmp_path / "repo"
    only = "validate,insertions,steps"
    assert main(["--root", str(root), "--ldraw", str(ROOT / "ldraw"), "check", str(path), "--only", only]) == 0
    out = capsys.readouterr().out.splitlines()
    evidence = (root / ".verify" / "model-variant").resolve()
    assert len(out) == 4 and out[0] == "validate  skipped: variant is a file, not a slug"
    assert out[1].startswith("insertions 2 reference(s): ")
    assert out[2:] == ["steps     2 steps, 0 above 10 parts", f"evidence: {evidence}"]
    assert sorted(p.name for p in evidence.iterdir()) == ["insertions.txt", "steps.txt"]
    assert (evidence / "steps.txt").read_text(encoding="utf-8").splitlines()[0] == f"$ lc check {path} --only steps"


def test_check_fails_when_validate_reports_an_error(tmp_path, capsys):
    inv = tmp_path / "inventory"
    inv.mkdir()
    (inv / "45678-1.csv").write_text("part_num,color_id,quantity,name\n3001,4,1,Brick\n")
    (inv / "id-map.csv").write_text("ldraw_id,kit_part,qty,color,note\n")

    def run(*args: str) -> int:
        return main(["--root", str(tmp_path), "--ldraw", str(FIXTURE_LIB), *args])

    run("new", "x", "--kit", "45678-1")
    mpd = tmp_path / "models" / "x-1" / "model.mpd"
    scaffold = mpd.read_text()
    mpd.write_text(scaffold + "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n" * 2)
    capsys.readouterr()
    assert run("check", "x-1", "--only", "validate") == 1
    assert capsys.readouterr().out.splitlines()[0].startswith("validate  x-1: 1 error(s), ")
    assert "inventory-shortage" in (tmp_path / ".verify" / "model-x-1" / "validate.txt").read_text()
    mpd.write_text(scaffold + "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n")
    assert run("check", "x-1", "--only", "validate") == 0


def test_only_with_an_unknown_check_is_refused_with_the_names(capsys):
    with pytest.raises(SystemExit) as refused:
        main(["check", "tank-1", "--only", "steps,nope"])
    assert refused.value.code == 2
    err = capsys.readouterr().err
    assert "nope" in err and ", ".join(CHECKS) in err


@needs_ldraw
def test_access_names_blocked_features_and_unused_ports(tmp_path):
    path = tmp_path / "hub.mpd"
    over = f"0 40 -120 90 {I} 32316.dat"  # 30 LDU above the Bluetooth button, inside its 40 LDU of room
    path.write_text(model([f"14 0 0 0 {I} 45601c01.dat", over]).replace("0 test\n", "0 test\n0 !LC PORT A 54675 x\n"))
    out = report(path, "access", tmp_path / "hub")
    assert "45601c01#0 Bluetooth button  BLOCKED by 32316#1 10.0 deep" in out
    assert out[-1] == "1 of 6 hub feature(s) blocked (Bluetooth button); port(s) B C D E F not used, not checked"
    (tmp_path / "loose.mpd").write_text(model([f"0 0 -50 0 {I} 32316.dat"]))
    assert report(tmp_path / "loose.mpd", "access", tmp_path / "loose") == ["no hub in the model"]


@needs_ldraw
def test_balance_motion_names_the_pose_that_tips(tmp_path):
    block = "0 FILE block.ldr\n0 !LC GROUND\n1 15 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n0 NOFILE\n"
    boom = ("0 FILE boom.ldr\n0 !LC TURN 1 0 0 0 0 0 0 90 boom\n"
            "1 14 0 -600 0 1 0 0 0 1 0 0 0 1 45601c01.dat\n0 NOFILE\n")
    corners = [f"16 {x} 0 {z} {I} block.ldr" for x in (-100, 100) for z in (-100, 100)]
    path = tmp_path / "boom.mpd"
    path.write_text(model(corners + [f"16 0 0 0 {I} boom.ldr"], extra=block + boom))
    out = report(path, "balance-motion", tmp_path / "boom")
    assert out[-1].startswith("worst of 7 pose(s), 15° apart, at boom.ldr#4 90°: centre of gravity x 0 z ")
    assert "OUTSIDE the contacts" in out[-1]
