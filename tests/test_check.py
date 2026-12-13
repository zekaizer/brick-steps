"""`lc check`: every model check in one run, each report kept as a file. Most tests need `lc fetch-ldraw`."""

import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from lego_creator.cli import main

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_LIB = Path(__file__).parent / "fixtures" / "ldraw"
CHECKS = ["validate", "insertions", "pins", "overlap", "axles", "assembly", "balance", "balance-motion", "steps",
          "visible", "clearance", "access", "joints", "mechanisms", "play", "bearings", "gears", "tracks", "cables"]
needs_ldraw = pytest.mark.skipif(not (ROOT / "ldraw" / "parts" / "3001.dat").is_file(),
                                 reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"


def model(*steps, extra=""):
    body = "".join("".join(f"1 {line}\n" for line in step) + "0 STEP\n" for step in steps)
    return f"0 FILE main.ldr\n0 test\n{body}0 NOFILE\n{extra}"


def report(path: Path, name: str, out: Path, exit: int = 0) -> list[str]:
    """The lines `lc check FILE --only NAME` keeps, without the command line above them."""
    assert main(["check", str(path), "--only", name, "--out", str(out)]) == exit
    kept = out / f"{name}.txt"
    assert kept.is_file()
    return kept.read_text(encoding="utf-8").splitlines()[1:]


@needs_ldraw
def test_check_keeps_every_report_of_a_model_and_prints_each_summary(tmp_path, capsys):
    assert main(["check", "tank-1", "--out", str(tmp_path)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == len(CHECKS) + 2 and out[-1] == f"evidence: {tmp_path.resolve()}"
    assert out[-2].endswith(" accepted finding(s), 2 note(s)")
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([f"{name}.txt" for name in CHECKS] + ["findings.txt"])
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
    assert [line.split()[0] for line in out] == ["pins", "steps", "0", "evidence:"]  # no other check's key is stale
    assert sorted(p.name for p in tmp_path.iterdir()) == ["findings.txt", "pins.txt", "steps.txt"]


@needs_ldraw
def test_a_file_is_checked_without_validate_into_a_folder_named_after_it(tmp_path, capsys):
    path = tmp_path / "variant.mpd"
    path.write_text(model([f"15 0 0 0 {I} 32316.dat"], [f"15 0 -20 0 {I} 32316.dat"]))
    root = tmp_path / "repo"
    only = "validate,insertions,steps"
    assert main(["--root", str(root), "--ldraw", str(ROOT / "ldraw"), "check", str(path), "--only", only]) == 0
    out = capsys.readouterr().out.splitlines()
    evidence = (root / ".verify" / "model-variant").resolve()
    assert len(out) == 5 and out[0] == "validate  skipped: variant is a file, not a slug"
    assert out[1].startswith("insertions 2 reference(s): ")
    assert out[2:] == ["steps     2 steps, 0 above 10 parts", "0 accepted finding(s), 0 note(s)", f"evidence: {evidence}"]
    assert sorted(p.name for p in evidence.iterdir()) == ["findings.txt", "insertions.txt", "steps.txt"]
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
    out = report(path, "access", tmp_path / "hub", exit=1)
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
    out = report(path, "balance-motion", tmp_path / "boom", exit=1)
    assert out[-1].startswith("worst of 7 pose(s), 15° apart, at boom.ldr#4 90°: centre of gravity x 0 z ")
    assert "OUTSIDE the contacts" in out[-1]


HUB_AT_0 = f"14 0 0 0 {I} 45601c01.dat"  # x -70..70, y -80..0, z -110..110


@needs_ldraw
def test_visible_reports_a_part_and_a_sub_assembly_hidden_in_both_start_views(tmp_path):
    sub = f"0 FILE beams.ldr\n1 4 0 0 0 {I} 32523.dat\n1 4 0 -20 0 {I} 32523.dat\n0 NOFILE\n"
    path = tmp_path / "in-hub.mpd"
    path.write_text(model([HUB_AT_0], [f"4 -20 -40 0 {I} 32523.dat", f"4 20 -40 0 {I} 32523.dat",
                                       f"16 0 -30 60 {I} beams.ldr", f"4 0 -200 0 {I} 32316.dat"], extra=sub))
    out = report(path, "visible", tmp_path / "in-hub", exit=1)
    assert out == ["main.ldr  step 2  32523  2 of 2 hidden in the step picture and in the 3D view as it opens",
                   "main.ldr  step 2  beams.ldr  1 of 1 hidden in the step picture and in the 3D view as it opens",
                   "2 kind(s) of new part hidden in their step, 0 of them pins, axles or bushes"]
    kept = (tmp_path / "in-hub" / "findings.txt").read_text()
    assert "not accepted  visible/hidden main.ldr 32523" in kept
    assert "not accepted  visible/hidden main.ldr beams.ldr" in kept


@needs_ldraw
def test_a_hidden_pin_or_bush_is_a_note(tmp_path):
    path = tmp_path / "pins.mpd"
    path.write_text(model([HUB_AT_0, f"0 0 -40 0 {I} 61332.dat", f"0 40 -40 0 {I} 3713.dat"]))
    out = report(path, "visible", tmp_path / "pins")
    assert out[-1] == "2 kind(s) of new part hidden in their step, 2 of them pins, axles or bushes"
    kept = (tmp_path / "pins" / "findings.txt").read_text()
    assert "note          visible/hidden main.ldr 61332" in kept and "note          visible/hidden main.ldr 3713" in kept


@needs_ldraw
@pytest.mark.parametrize("steps", [
    pytest.param(([HUB_AT_0], [f"4 -82 -10 0 {I} 32523.dat"]), id="only the 3D view shows it"),
    pytest.param(([HUB_AT_0], [f"4 82 -10 0 {I} 32523.dat"]), id="only the picture shows it"),
    pytest.param(([HUB_AT_0], [f"4 0 -40 0 {I} 32523.dat", f"4 0 -200 0 {I} 32523.dat"]), id="one copy shows"),
    pytest.param(([f"4 0 -40 0 {I} 32523.dat"], [HUB_AT_0]), id="covered in a later step"),
])
def test_a_part_that_shows_in_one_view_or_copy_is_no_finding(tmp_path, steps):
    path = tmp_path / "shown.mpd"
    path.write_text(model(*steps))
    assert report(path, "visible", tmp_path / "shown") == [
        "0 kind(s) of new part hidden in their step, 0 of them pins, axles or bushes"]


@needs_ldraw
def test_visible_finds_the_band_the_maintainer_could_not(tmp_path):
    """tank-5 version 10: its rubber bands showed in neither view of main.ldr's step 15."""
    show = subprocess.run(["git", "show", "8322256:models/tank-5/model.mpd"], cwd=ROOT, capture_output=True, text=True)
    if show.returncode:
        pytest.skip("8322256 is not in this clone")
    path = tmp_path / "tank-5.mpd"
    path.write_text(show.stdout)
    out = report(path, "visible", tmp_path / "tank-5", exit=1)
    assert "main.ldr  step 15  85543  2 of 2 hidden in the step picture and in the 3D view as it opens" in out
    kept = (tmp_path / "tank-5" / "findings.txt").read_text()
    assert [line for line in kept.splitlines() if line.startswith("not accepted")] == [
        "not accepted  visible/hidden main.ldr 85543"]


def repo(tmp_path: Path, ldraw: Path, quantity: str = "1") -> tuple[Path, Callable[..., int]]:
    """A repository with an empty model x-1 whose kit has one red 3001 (`quantity` blank: count unknown)."""
    inv = tmp_path / "inventory"
    inv.mkdir()
    (inv / "45678-1.csv").write_text(f"part_num,color_id,quantity,name\n3001,4,{quantity},Brick\n")
    (inv / "id-map.csv").write_text("ldraw_id,kit_part,qty,color,note\n")

    def run(*args: str) -> int:
        return main(["--root", str(tmp_path), "--ldraw", str(ldraw), *args])

    run("new", "x", "--kit", "45678-1")
    return tmp_path / "models" / "x-1", run


def opened(out: str) -> list[tuple[str, str]]:
    """The findings `lc check` prints as not accepted: (status, key line), each followed by its report line."""
    lines = out.splitlines()
    return [(line[:12].rstrip(), line[14:]) for line in lines if line.startswith(("error  ", "not accepted  "))]


BRICK = "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n"


def test_a_finding_without_a_reason_fails_the_run_until_it_is_accepted(tmp_path, capsys):
    d, run = repo(tmp_path, FIXTURE_LIB, quantity="")
    (d / "model.mpd").write_text((d / "model.mpd").read_text() + BRICK)
    capsys.readouterr()
    assert run("check", "x-1", "--only", "validate") == 1
    out = capsys.readouterr().out
    assert opened(out) == [("not accepted", "validate/quantity-unknown 3001")]
    assert "warning quantity-unknown     3001: owned count unknown, not checked" in out
    kept = (tmp_path / ".verify" / "model-x-1" / "findings.txt").read_text()
    assert "not accepted  validate/quantity-unknown 3001" in kept

    (d / "findings.yaml").write_text("- reason: The kit's count of 3001 is not known.\n"
                                     "  findings:\n    validate/quantity-unknown 3001: 1\n")
    assert run("check", "x-1", "--only", "validate") == 0
    out = capsys.readouterr().out
    assert opened(out) == [] and "1 accepted finding(s), 0 note(s)" in out.splitlines()
    kept = (tmp_path / ".verify" / "model-x-1" / "findings.txt").read_text()
    assert "accepted      validate/quantity-unknown 3001" in kept


def test_a_validate_error_fails_the_run_even_when_listed_as_accepted(tmp_path, capsys):
    d, run = repo(tmp_path, FIXTURE_LIB)
    (d / "model.mpd").write_text((d / "model.mpd").read_text() + BRICK * 2)
    (d / "findings.yaml").write_text("- reason: Wishful.\n  findings:\n    validate/inventory-shortage 3001: 1\n")
    capsys.readouterr()
    assert run("check", "x-1", "--only", "validate") == 1
    assert opened(capsys.readouterr().out) == [("error", "validate/inventory-shortage 3001")]


def test_a_malformed_findings_file_fails_the_run_and_names_the_entry(tmp_path, capsys):
    d, run = repo(tmp_path, FIXTURE_LIB)
    (d / "findings.yaml").write_text("- reason: Fine.\n  findings:\n    a/b: 1\n- findings:\n    c/d: 1\n")
    capsys.readouterr()
    assert run("check", "x-1", "--only", "validate") == 1
    assert "entry 2" in capsys.readouterr().err


BEAM = "1 15 0 0 0 1 0 0 0 1 0 0 0 1 32316.dat\n"


@needs_ldraw
def test_accepted_findings_are_counted_by_key(tmp_path, capsys):
    d, run = repo(tmp_path, ROOT / "ldraw")
    (d / "model.mpd").write_text((d / "model.mpd").read_text() + BEAM * 3)  # three beams in one place: three pairs
    key = "overlap/candidate 32316 32316"

    def check(accepted: int) -> int:
        (d / "findings.yaml").write_text(f"- reason: Drawn on purpose.\n  findings:\n    {key}: {accepted}\n")
        capsys.readouterr()
        return run("check", "x-1", "--only", "overlap")

    assert check(2) == 1
    out = capsys.readouterr().out
    assert opened(out) == [("not accepted", key)] and "2 accepted finding(s), 0 note(s)" in out
    assert check(3) == 0
    assert "no longer found" not in capsys.readouterr().out
    assert check(4) == 0
    assert f"no longer found  {key}  (accepted 4, found 3)" in capsys.readouterr().out.splitlines()


@needs_ldraw
def test_an_accepted_finding_stays_accepted_when_a_part_is_added_above_it(tmp_path, capsys):
    d, run = repo(tmp_path, ROOT / "ldraw")
    head = (d / "model.mpd").read_text()
    (d / "model.mpd").write_text(head + BEAM * 2)
    (d / "findings.yaml").write_text("- reason: Drawn on purpose.\n"
                                     "  findings:\n    overlap/candidate 32316 32316: 1\n")
    assert run("check", "x-1", "--only", "overlap") == 0
    (d / "model.mpd").write_text(head + "1 15 0 -400 0 1 0 0 0 1 0 0 0 1 3001.dat\n" + BEAM * 2)
    capsys.readouterr()
    assert run("check", "x-1", "--only", "overlap") == 0
    out = capsys.readouterr().out
    assert "1 accepted finding(s), 0 note(s)" in out and "no longer found" not in out


@needs_ldraw
def test_a_note_never_fails_the_run(tmp_path, capsys):
    path = tmp_path / "link.mpd"
    path.write_text(model([f"4 0 0 0 {I} 3001.dat", f"0 0 0 200 {I} 57518.dat"]))
    assert main(["check", str(path), "--only", "joints", "--out", str(tmp_path / "out")]) == 0
    out = capsys.readouterr().out
    assert opened(out) == [] and "0 accepted finding(s), 1 note(s)" in out.splitlines()
    assert "note          joints/not-checked flexible" in (tmp_path / "out" / "findings.txt").read_text()


UP = "0 -1 0 1 0 0 0 0 1"  # a pin's axis X along Y, through the beams' holes


@needs_ldraw
def test_a_free_motion_stays_accepted_when_its_frame_grows(tmp_path, capsys):
    d, run = repo(tmp_path, ROOT / "ldraw")
    head = (d / "model.mpd").read_text()

    def frame(beams: int) -> str:
        """`beams` 5L beams stacked into one rigid frame by 3L pins, and a 7L beam hung on it by one pin."""
        rows = [f"15 0 {20 * k} 0 {I} 32316.dat" for k in range(beams)]
        rows += [f"0 0 {20 * k + 20} {z} {UP} 6558.dat" for k in range(beams - 2) for z in (-40, 40)]
        return head + "".join(f"1 {row}\n" for row in rows + [f"15 0 -20 0 {I} 32524.dat", f"0 0 -10 0 {UP} 3673.dat"])

    (d / "model.mpd").write_text(frame(4))
    (d / "findings.yaml").write_text("- reason: Meant to swing.\n  findings:\n    mechanisms/free-motion 32524: 1\n")
    assert run("check", "x-1", "--only", "mechanisms") == 0
    (d / "model.mpd").write_text(frame(5))
    capsys.readouterr()
    assert run("check", "x-1", "--only", "mechanisms") == 0
    out = capsys.readouterr().out
    assert "1 accepted finding(s), 0 note(s)" in out and "no longer found" not in out


@needs_ldraw
def test_mechanisms_names_a_free_motion_and_a_declared_turn_that_is_blocked(tmp_path):
    # A beam on one pin in a submodel that declares a turn 40 LDU away from that pin.
    lid = (f"0 FILE lid.ldr\n0 !LC TURN 0 1 0 0 0 60 0 360 lid\n1 15 0 -20 0 {I} 32316.dat\n"
           f"1 0 0 -10 20 {UP} 61332.dat\n0 NOFILE\n")
    path = tmp_path / "lid.mpd"
    path.write_text(model([f"15 0 0 0 {I} 32316.dat", f"16 0 0 0 {I} lid.ldr"], extra=lid))
    out = report(path, "mechanisms", tmp_path / "lid", exit=1)
    assert "free-motion  lid.ldr#1/32316#0  turns about Y at x 0 z 20" in out
    assert out[-1].startswith("1 free motion(s) in 1 group(s), 1 of 1 declared motion(s) blocked; ")
    kept = (tmp_path / "lid" / "findings.txt").read_text()
    assert "not accepted  mechanisms/free-motion lid.ldr/32316" in kept
    assert "not accepted  mechanisms/blocked lid.ldr" in kept


# A hub with a 5 x 7 frame under it on two friction pins, at x -60 and 20.
HUB = [f"0 0 0 0 {I} 45601.dat", f"0 -20 10 -40 {I} 64179.dat", *(f"0 {x} 0 -100 {UP} 61332.dat" for x in (-60, 20))]
GEAR_Y = "1 0 0 0 0 -1 0 1 0"  # a gear's axle hole along Y


def wheel(arm: int, pins: int = 2) -> str:
    """`HUB` on `pins` of its pins, and a 12-tooth gear on a 6L axle that turns in the frame's pin hole at x 20,
    z -60 (y 0..20), `arm` beyond that hole's lower face."""
    return model(HUB[:2 + pins] + [f"0 20 50 -60 {UP} 3706.dat", f"0 20 {20 + arm} -60 {GEAR_Y} 32270.dat"])


@needs_ldraw
def test_play_names_a_wheel_overhung_beyond_one_bearing(tmp_path):
    path = tmp_path / "overhung.mpd"
    path.write_text(wheel(60))
    out = report(path, "play", tmp_path / "overhung", exit=1)
    assert out[0].startswith("32270#5  lever 7.00 c across ")
    assert out[0].endswith(", 3706#4 in 64179#1 (axle-in-round-hole, 20.0 LDU engaged); every joint at c: 7.00 c")
    assert out[-1] == ("1 wheel(s) measured, 1 with a lever of 2.5 c or more; "
                       "largest 7.00 c at 32270#5 (3706#4 in 64179#1)")
    assert "not accepted  play/lever 32270 64179" in (tmp_path / "overhung" / "findings.txt").read_text()


@needs_ldraw
def test_play_leaves_a_lever_under_2_5_as_information(tmp_path):
    path = tmp_path / "short.mpd"
    path.write_text(wheel(10))
    out = report(path, "play", tmp_path / "short")
    assert " lever 2.00 c across " in out[0] and out[-1].startswith("1 wheel(s) measured, 0 with a lever of 2.5 c ")


@needs_ldraw
def test_play_reports_a_wheel_on_a_part_that_turns_freely_without_a_finding(tmp_path):
    path = tmp_path / "hinged.mpd"
    path.write_text(wheel(60, pins=1))
    out = report(path, "play", tmp_path / "hinged")
    assert out == ["32270#4  moves without bound: a free motion (mechanisms)",
                   "0 wheel(s) measured, 0 with a lever of 2.5 c or more, 1 free to move"]


def tied(*ties: int) -> str:
    """`HUB` and a 12-tooth gear on a 4L axle that turns in the frame's hole at x 20, z -60 (y 0..20) and in a 7L
    beam along Z at y 40..60 beyond the gear, with a 3L tie axle from the frame's hole at x 20 to that beam's at
    each z of `ties`."""
    axle = [f"0 20 30 -60 {UP} 3705.dat", f"0 20 30 -60 {GEAR_Y} 32270.dat", f"0 20 50 -40 {I} 32524.dat"]
    return model(HUB + axle + [f"0 20 30 {z} {UP} 4519.dat" for z in ties])


@needs_ldraw
def test_bearings_names_the_side_of_a_wheel_held_one_way(tmp_path):
    path = tmp_path / "one-way.mpd"
    path.write_text(tied(-20))
    out = report(path, "bearings", tmp_path / "one-way", exit=1)
    assert out == ["32270#5  +Y side held along Z only by 32524#6; free along X",
                   "1 wheel(s), 2 bearing(s), 1 side(s) held one way only"]
    assert "not accepted  bearings/one-way 32270 32524" in (tmp_path / "one-way" / "findings.txt").read_text()


@needs_ldraw
def test_bearings_finds_nothing_when_the_outer_beam_has_a_second_tie(tmp_path):
    path = tmp_path / "two-ties.mpd"
    path.write_text(tied(-20, 20))
    assert report(path, "bearings", tmp_path / "two-ties") == ["1 wheel(s), 2 bearing(s), 0 side(s) held one way only"]


def loaded(tmp_path: Path, *args: str) -> list[str]:
    """Which of numpy and scipy an `lc` run in its own process imports, on the empty model x-1."""
    tmp_path.mkdir()
    repo(tmp_path, FIXTURE_LIB)
    run = (f"from lego_creator.cli import main; main({['--root', str(tmp_path), '--ldraw', str(FIXTURE_LIB), *args]!r})"
           "; import sys; print('loaded:', *(m for m in ('numpy', 'scipy') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", run], capture_output=True, text=True, check=True).stdout
    return out.splitlines()[-1].split()[1:]


def test_validate_does_not_load_scipy(tmp_path):
    assert loaded(tmp_path / "validate", "validate", "x-1") == ["numpy"]
    assert loaded(tmp_path / "check", "check", "x-1", "--only", "mechanisms,play,bearings") == ["numpy", "scipy"]
