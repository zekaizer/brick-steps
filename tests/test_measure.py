"""Measuring commands in scripts/ldraw_measure.py. Skipped until `lc fetch-ldraw` has run."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ldraw_measure", ROOT / "scripts" / "ldraw_measure.py")
assert spec and spec.loader
measure = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = measure  # dataclasses look their module up by name
spec.loader.exec_module(measure)

pytestmark = pytest.mark.skipif(measure.SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
UP = "0 -1 0 1 0 0 0 0 1"  # local X along Y: pins and axles standing up
ALONG_X = "0 0 1 0 1 0 -1 0 0"  # beam lying along X, holes vertical


def model(*steps, extra=""):
    body = "".join("".join(f"1 {line}\n" for line in step) + "0 STEP\n" for step in steps)
    return f"0 FILE main.ldr\n0 test\n{body}0 NOFILE\n{extra}"


def test_line_lists_holes_and_pins_on_it():
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 0 0 {UP} 61332.dat", f"14 10 20 0 {ALONG_X} 32523.dat"])
    on_hole = measure.line_report(text, (0, 0, 0), "Y")
    assert on_hole["holes"] == [("32316#0:2", -10, 10)]  # each hole as LABEL:J, the target `place --to` takes
    assert [c[0] for c in on_hole["connectors"]] == ["61332#1"]
    beside = measure.line_report(text, (0, 0, 20), "Y")
    assert [h[0] for h in beside["holes"]] == ["32316#0:3"] and beside["connectors"] == []
    across = measure.line_report(text, (10, 0, 0), "Y")
    assert across["holes"] == [("32523#2:1", 10, 30)]


def test_where_gives_model_coordinates_of_a_part_inside_a_submodel():
    sub = "0 FILE sub.ldr\n1 0 0 0 20 1 0 0 0 1 0 0 0 1 32316.dat\n0 NOFILE\n"
    text = model([f"0 0 0 0 {I} 32316.dat", f"16 40 -24 0 {I} sub.ldr"], extra=sub)
    [(label, at, lo, hi)] = measure.where_report(text, ["sub.ldr#1/32316#0"])
    assert label == "sub.ldr#1/32316#0" and tuple(round(v) for v in at) == (40, -24, 20)
    assert round(lo[2]) == -29 and round(hi[2]) == 69 and lo[0] < 40 < hi[0]  # 32316 spans Z -49..49
    with pytest.raises(SystemExit, match="no part labelled 32316#9"):
        measure.where_report(text, ["32316#9"])


def test_hub_span_is_where_a_bush_on_the_axle_meets_the_part():
    # The sprocket's box is 36 wide, but its hub, the face a bush on the axle stops, is 20 (tank-1 to tank-4, 2026-11-29).
    assert measure.hub_span("57519.dat") == (-10, 10)
    assert measure.hub_span("32498.dat") == (-10, 10)


def test_profile_lists_the_width_ring_by_ring():
    rings = measure.profile("57519.dat")
    assert rings[0][0] < measure.HUB_RADIUS and rings[0][2:] == (-10, 10)  # no geometry right on the axis
    assert any(r0 >= 30 and r1 <= 40 and (lo, hi) == (-18, 18) for r0, r1, lo, hi in rings)  # the rim the links ride on
    assert rings[-1][3] - rings[-1][2] < 20  # the teeth are thinner than the hub


def test_axle_holes_drawn_with_reduced_primitives_are_holes():
    # The 12-tooth gear and the brick with axle holes draw them with axl2hole and axl3hol2..9.
    assert [h[0] for h in measure.SHAPES.holes("32270.dat")] == [((0.0, 0.0, -10.0), "Z")]
    assert {h[0][0][0] for h in measure.SHAPES.holes("39789.dat") if h[0][1] == "Y"} == {-20.0, 0.0, 20.0}
    # An angle connector's socket is drawn with axl2hol2..9; its opening is 29 out.
    assert ((0.0, 0.0, -29.0), "Z") in dict(measure.SHAPES.holes("32013.dat"))


def test_the_surface_between_two_holes_is_no_hole():
    # 64179 draws npeghol9 between its holes, 20 times with nothing else on the line.
    holes = measure.SHAPES.holes("64179.dat")
    assert len(holes) == 20 and not [names for _, names in holes if all(n.startswith("npeghol") for n in names)]


def test_an_axle_on_a_part_leaves_no_hole_marks():
    # What `lc check` reads: axlehol8 is the side of an axle and axleend* its end, not holes.
    assert measure.SHAPES.holes("32005.dat") == ()
    assert [names for _, names in measure.SHAPES.holes("22961.dat")] == [("connhole.dat",)]
    assert [axis for (_, axis), _ in measure.SHAPES.holes("6553.dat")] == ["X"]  # its axle hole; the axle is along Y


def test_one_sided_connector_holes_are_holes():
    # The large motor draws its holes with connhol3 ("Connector Hole One-Sided"), whose origin is 10 inside the face.
    holes = dict(measure.SHAPES.holes("54675.dat"))
    assert holes[((40.0, -20.0, 0.0), "Y")] == ("connhol3.dat",)  # the top of a hole through the body at x 40
    assert holes[((40.0, -20.0, -20.0), "X")] == ("connhol3.dat",)  # a side hole, face at x 50
    rot = ((0, -1, 0), (1, 0, 0), (0, 0, 1))  # the primitive's Y (the hole's axis) along -X
    assert ("connhol3.dat", rot, (40, -20, -20)) in measure.SHAPES.hole_marks("54675.dat")


def test_holes_drawn_as_plain_cylinders_are_listed():
    plate = [h[0] for h in measure.SHAPES.holes("3738.dat")]
    assert plate == [((float(x), 4.0, 0.0), "Y") for x in range(-60, 61, 20)]
    wheel = {at for (at, axis), names in measure.SHAPES.holes("4185a.dat") if names == ("cylinder",)}
    assert len(wheel) == 6 and all(round((x * x + y * y) ** 0.5) == 20 for x, y, _ in wheel)


def test_studs_point_up_from_their_base():
    studs = measure.SHAPES.studs("3001.dat")
    assert len(studs) == 8 and {up for _, up in studs} == {(0.0, -1.0, 0.0)}
    assert {at[1] for at, _ in studs} == {0.0}  # the brick's top face
    [(at, up)] = measure.SHAPES.studs("4274.dat")  # a half pin's stud end points along its +X
    assert at == (0.0, 0.0, 0.0) and up == (1.0, 0.0, 0.0)


def test_clearance_command_reads_a_region_or_says_why_not(tmp_path, capsys):
    block = "0 FILE block.ldr\n0 !LC GROUND\n1 15 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n0 NOFILE\n"
    path = tmp_path / "one-side.mpd"
    path.write_text(model([f"16 100 0 0 {I} block.ldr", f"0 0 -50 0 {I} 32316.dat"], extra=block))
    measure.cmd_clearance(str(path))
    assert capsys.readouterr().out.splitlines()[-1] == (
        "lowest over the model: 32316#1 64.0 LDU above the floor at y 24.0, 1 part(s)")
    with pytest.raises(SystemExit, match="both sides"):
        measure.cmd_clearance(str(path), "between")
    with pytest.raises(SystemExit, match="X0 X1 Z0 Z1"):
        measure.cmd_clearance(str(path), "1", "2")
    (tmp_path / "loose.mpd").write_text(model([f"0 0 -50 0 {I} 32316.dat"]))
    measure.cmd_clearance(str(tmp_path / "loose.mpd"))
    assert capsys.readouterr().out == "no 0 !LC GROUND submodel, so no floor\n"


def history(revision):
    """tank-5 as of `revision`."""
    show = subprocess.run(["git", "show", f"{revision}:models/tank-5/model.mpd"], cwd=ROOT, capture_output=True,
                          text=True)
    if show.returncode:
        pytest.skip(f"{revision} is not in this clone")
    return show.stdout


def submodel_lines(text, name):
    return [line for line in measure.blocks(text)[name] if line.startswith("1 ")]


def test_gap_lists_neighbours_by_the_distance_between_surfaces():
    # Beams 18 wide and 20 high: 42 beside the middle one, 12 above it, and a pin in one of its holes.
    text = model([f"4 0 0 0 {I} 32523.dat", f"4 60 0 0 {I} 32523.dat", f"4 0 -32 0 {I} 32523.dat",
                  f"0 0 10 0 {UP} 61332.dat", f"4 0 0 500 {I} 32523.dat"])
    rows = measure.gap_report(text, "32523#0")
    assert [(label, round(d, 2)) for d, label, _ in rows] == [("61332#3", 0), ("32523#2", 12)]
    assert [at[1] for _, _, at in rows[1:]] == [pytest.approx(-10)]  # the point is on the part asked about
    far = measure.gap_report(text, "32523#4")  # nothing near it: the nearest part all the same
    assert [(label, round(d)) for d, label, _ in far] == [("32523#0", 442)]


def test_gap_sees_faces_that_come_close_away_from_their_corners():
    # A 15L beam across a 16 x 8 plate with 5 LDU between them, then turned 45 degrees about the vertical.
    for turn in (I, "0.70710678 0 0.70710678 0 1 0 -0.70710678 0 0.70710678"):
        text = model([f"4 0 0 0 {I} 32278.dat", f"4 0 25 0 {turn} 32278.dat"])
        assert [(label, round(d, 2)) for d, label, _ in measure.gap_report(text, "32278#0")] == [("32278#1", 5)]


def test_gap_on_tank_5():
    text = history("23e837e")
    band = {label: round(d, 1) for d, label, _ in measure.gap_report(text, "side-r.ldr#12/85546-hooked#13")}
    assert band.get("side-r.ldr#12/slide-r.ldr#9/42003#11") == 2.8
    axle = [round(d) for d, label, _ in measure.gap_report(text, "side-r.ldr#12/slide-r.ldr#9/60485#5")
            if "57518" in label]
    assert axle[:1] == [15]


def test_sweep_moves_a_sub_assembly_until_a_part_is_in_the_way():
    pair = f"0 FILE pair.ldr\n1 4 0 0 0 {I} 32523.dat\n1 4 20 0 0 {I} 32523.dat\n0 NOFILE\n"
    text = model([f"16 0 0 0 {I} pair.ldr", f"4 100 0 0 {I} 32523.dat"], extra=pair)
    assert [(c.label, round(c.travel)) for c in measure.sweep_report(text, ["pair.ldr#0/"], "+X")] == [("32523#1", 62)]
    alone = measure.sweep_report(text, ["pair.ldr#0/32523#0"], "+X")
    assert [(c.label, round(c.travel)) for c in alone] == [("pair.ldr#0/32523#1", 2), ("32523#1", 82)]
    with pytest.raises(SystemExit, match="no part labelled pair.ldr#7/"):
        measure.sweep_report(text, ["pair.ldr#7/"], "+X")


def test_sweep_as_built_sees_only_what_is_placed_by_the_step_the_parts_go_in():
    beam = "0 -1 0 1 0 0 0 0 1 32523.dat"  # 3L, holes along X, x -10..10
    pair = f"0 FILE pair.ldr\n1 4 0 0 0 {beam}\n0 STEP\n1 4 0 0 100 {beam}\n0 NOFILE\n"
    text = (f"0 FILE main.ldr\n1 4 200 0 0 {beam}\n0 STEP\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 pair.ldr\n1 4 150 0 0 {beam}\n"
            f"0 STEP\n1 4 100 0 0 {beam}\n0 NOFILE\n{pair}")
    met = lambda built, *labels: [(c.label, round(c.travel)) for c in measure.sweep_report(text, [*labels], "+X", built)]
    assert met(False, "pair.ldr#1/") == [("32523#3", 80), ("32523#2", 130), ("32523#0", 180)]
    assert met(True, "pair.ldr#1/") == [("32523#2", 130), ("32523#0", 180)]
    assert met(True, "pair.ldr#1/32523#0") == []  # inside its sub-assembly, built apart, nothing else is there


def test_sweep_finds_the_carriage_s_play_before_its_cross_block():
    """The right carriage of tank-5, in slide-r's own axes, where the rear is -X."""
    slide = "0 FILE slide-r.ldr\n" + "\n".join(submodel_lines(history("af2ec7b"), "slide-r.ldr")) + "\n0 NOFILE\n"
    carriage = ["42003#9", "42003#10", "43093#11", "43093#12", "32316#13", "3713#17", "3713#18", "44294#19"]
    rows = measure.sweep_report(slide, carriage, "-X")
    assert [(c.label, round(c.travel, 1)) for c in rows[:1]] == [("6536#14", 10)]


def test_sweep_finds_the_stop_axle_that_cannot_go_in_from_outside():
    """tank-5's horn idler axle moved inwards, its stop first: it meets the other side's, then that one's beam."""
    rows = measure.sweep_report(history("9de9f9e^"), ["55013#76"], "-X")
    assert [c.label for c in rows[:2]] == ["55013#79", "40490#75"] and 98 <= rows[1].travel <= 101


def test_diff_finds_a_restructured_model_the_same():
    flat = model([f"4 40 0 20 {I} 32523.dat", f"0 40 -20 20 {UP} 3705.dat", f"7 0 0 0 {I} 32316.dat"])
    # The first two in a sub-assembly turned half round, the axle end for end, and the beam's colour from the line.
    half = "-1 0 0 0 1 0 0 0 -1"
    sub = f"0 FILE sub.ldr\n1 16 0 0 0 {I} 32523.dat\n1 0 0 -20 0 0 1 0 1 0 0 0 0 -1 3705.dat\n0 NOFILE\n"
    assert measure.diff_report(flat, model([f"7 0 0 0 {I} 32316.dat"], [f"4 40 0 20 {half} sub.ldr"], extra=sub)) == (
        [], [], 3)


@pytest.mark.parametrize("line", [
    pytest.param(f"4 0 0 20 {I} 32523.dat", id="a stud off"), pytest.param(f"1 0 0 0 {I} 32523.dat", id="another colour"),
    pytest.param(f"4 0 0 0 {UP} 32523.dat", id="turned"),
    pytest.param("4 0 0 0 0.99985 0 0.01745 0 1 0 -0.01745 0 0.99985 32523.dat", id="a degree off"),
])
def test_diff_names_a_part_that_changed(line):
    base = f"7 0 80 0 {I} 32316.dat"
    gone, new, unchanged = measure.diff_report(model([base, f"4 0 0 0 {I} 32523.dat"]), model([base, line]))
    assert gone == [f"1 4 0 0 0 {I} 32523.dat"] and new == [f"1 {line}"] and unchanged == 1


def placed_lines(lines):
    return "0 FILE main.ldr\n" + "\n".join(lines) + "\n0 NOFILE\n"


def test_reframe_gives_the_lines_a_submodel_holds():
    lines = ["0 // a comment", f"1 4 100 0 310 {I} 32523.dat", "1 71 100 -20 290 0 0 1 0 1 0 -1 0 0 60485.dat"]
    out = measure.reframe(lines, (100, 0, 290), "Ry+90")
    assert out[:1] == lines[:1]
    sub = "0 FILE sub.ldr\n" + "\n".join(out) + "\n0 NOFILE\n"
    back = model(["16 100 0 290 0 0 1 0 1 0 -1 0 0 sub.ldr"], extra=sub)
    assert measure.diff_report(placed_lines(lines), back) == ([], [], 2)


def test_reframe_mirrors_one_side_of_tank_5_into_the_other():
    text = history("23e837e")

    def side(which):
        """The parts of side-X.ldr, its slide's (placed without a turn) among them, in side-X's axes."""
        return [line for name in (f"side-{which}.ldr", f"slide-{which}.ldr") for line in submodel_lines(text, name)
                if not line.endswith(".ldr")]

    # Main axes are placed in side-r's by the inverse of side-r's own placement, (100, 0, 290) and Ry+90.
    in_main = measure.reframe(side("r"), (290, 0, -100), "Ry-90")
    mirrored = measure.reframe(in_main, (-100, 0, 290), "Ry-90", mirror=True)
    gone, new, unchanged = measure.diff_report(placed_lines(mirrored), placed_lines(side("l")))
    # side-l has these four in the same places the other way round: a 39794's two faces and a 6558's two ends differ
    # by 2 LDU.
    assert unchanged == 28 and sorted(line.split()[-1] for line in gone) == ["39794.dat"] + ["6558.dat"] * 3
    assert sorted(line.split()[:5] for line in gone) == sorted(line.split()[:5] for line in new)

    def boxes(lines, flip=False):
        out = []
        for p in measure.placements(placed_lines(lines), measure.SHAPES):
            (x0, *lo), (x1, *hi) = p.box
            out.append([-x1, *lo, -x0, *hi] if flip else [x0, *lo, x1, *hi])
        return out

    over = measure.reframe(mirrored, (-290, 0, -100), "Ry+90")  # back in main axes
    for ours, theirs in zip(boxes(over), boxes(in_main, flip=True)):
        assert ours == pytest.approx(theirs, abs=1)
    for line in mirrored:
        a, b, c, d, e, f, g, h, i = map(float, line.split()[5:14])
        assert a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g) == pytest.approx(1, abs=1e-5)


def test_reframe_refuses_to_mirror_what_has_no_symmetry():
    with pytest.raises(measure.Refusal, match="41749"):  # the right one of a pair of slopes
        measure.reframe([f"1 322 40 0 0 {I} 41749.dat"], (0, 0, 0), "identity", mirror=True)
    with pytest.raises(measure.Refusal, match="horn.ldr"):
        measure.reframe([f"1 16 40 0 0 {I} horn.ldr"], (0, 0, 0), "identity", mirror=True)


@pytest.mark.parametrize("args", [["bbox", "3001", "54675"], ["holes", "54675"], ["slice", "54675", "Z", "60", "150"],
                                  ["profile", "57519"], ["clearance", "tank-1"], ["clearance", "tank-1", "between"],
                                  ["line", "tank-1", "0", "0", "0", "Y"], ["where", "tank-1", "54675#6", "32524#0"],
                                  ["gap", "tank-1", "54675#6"], ["sweep", "tank-1", "track.ldr#53/", "--dir", "-X"],
                                  ["diff", "tank-1", "tank-1"], ["reframe", "--at", "0", "0", "-20", "--rot", "Ry-90"],
                                  ["place", "tank-1", "54675", "--hole", "31", "--to", "32524#0:0", "--flush", "-"]])
def test_every_command_runs_from_the_command_line(args):
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "ldraw_measure.py"), *args],
                         input="", capture_output=True, text=True, cwd=ROOT)
    assert run.returncode == 0, run.stderr[-500:]
