"""Model checks in scripts/ldraw_measure.py. Skipped until `lc fetch-ldraw` has run."""

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ldraw_measure", ROOT / "scripts" / "ldraw_measure.py")
assert spec and spec.loader
measure = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = measure  # dataclasses look their module up by name
spec.loader.exec_module(measure)

pytestmark = pytest.mark.skipif(measure.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
UP = "0 -1 0 1 0 0 0 0 1"  # local X along Y: pins and axles standing up
FLAT = "1 0 0 0 0 -1 0 1 0"  # gear axis along Y
ALONG_X = "0 0 1 0 1 0 -1 0 0"  # beam lying along X, holes vertical


def model(*steps, extra=""):
    body = "".join("".join(f"1 {line}\n" for line in step) + "0 STEP\n" for step in steps)
    return f"0 FILE main.ldr\n0 test\n{body}0 NOFILE\n{extra}"


def kinds(report, kind):
    return [w for w in report if w[0] == kind]


def test_axle_that_stops_at_a_beam_face_is_reported():
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -40 0 {UP} 4519.dat", f"0 0 -30 40 {UP} 4519.dat"])
    report = measure.axle_report(text)
    touching = kinds(report, "touches-only")
    assert [w[1] for w in touching] == ["4519#1"]
    assert "32316#0" in touching[0][2]


def test_gear_that_can_slide_off_the_axle_end_is_free():
    # flush with the axle's top end, a half bush under it
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -30 40 {UP} 4519.dat",
                  f"0 0 -50 40 {FLAT} 32270.dat", f"0 0 -35 40 {FLAT} 32123b.dat"])
    report = measure.axle_report(text)
    assert [(w[1], w[2]) for w in kinds(report, "gear-free")] == [("32270#2", "-Y")]
    assert kinds(report, "gear-play") == []


def test_gear_with_a_gap_to_the_next_part_has_play():
    band = "15 0 -20 61 0 0 1 0 1 0 -1 0 0 85543.dat"  # a rubber band across the gap is no stop
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -30 40 {UP} 4519.dat",
                  f"0 0 -40 40 {FLAT} 32270.dat", f"0 0 -55 40 {FLAT} 32123b.dat", band])
    report = measure.axle_report(text)
    assert [w[1:3] + (w[4],) for w in kinds(report, "gear-play")] == [("32270#2", "+Y", "20 LDU to 32316#0")]
    assert kinds(report, "gear-free") == []


def test_axle_turning_in_a_beam_with_nothing_on_one_side_is_free():
    # a bush on top of the beam; the axle ends flush with the beam's bottom face (tank-4's idlers, 2026-12-06)
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -20 40 {UP} 4519.dat", f"0 0 -20 40 {FLAT} 3713.dat"])
    report = measure.axle_report(text)
    assert [w[1:4] for w in kinds(report, "axle-free")] == [("4519#1", "-Y", "32316#0")]
    assert kinds(report, "axle-play") == []


def test_axle_with_a_bush_on_each_side_of_its_beam_is_held():
    bushes = [f"0 0 {y} 40 {FLAT} 3713.dat" for y in (-20, 20)]
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 0 40 {UP} 4519.dat", *bushes])
    report = measure.axle_report(text)
    assert kinds(report, "axle-free") == [] and kinds(report, "axle-play") == []


def test_axle_with_a_gap_between_its_bush_and_the_beam_has_play():
    bushes = [f"0 0 -25 40 {FLAT} 3713.dat", f"0 0 20 40 {FLAT} 3713.dat"]
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 0 40 {UP} 4519.dat", *bushes])
    report = measure.axle_report(text)
    assert [w[1:3] + (w[4],) for w in kinds(report, "axle-play")] == [("4519#1", "+Y", "5 LDU to 32316#0")]
    assert kinds(report, "axle-free") == []


def test_axle_stop_under_the_beam_holds_the_axle():
    # 87083's stop is its local +X end, here the bottom; a bush on top holds the other way
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -28 40 {UP} 87083.dat", f"0 0 -20 40 {FLAT} 3713.dat"])
    report = measure.axle_report(text)
    assert kinds(report, "axle-free") == [] and kinds(report, "axle-play") == []


def test_balance_compares_the_centre_of_gravity_with_the_wheels():
    wheel = "0 FILE wheel.ldr\n0 !LC GROUND\n1 15 0 0 0 1 0 0 0 1 0 0 0 1 56903.dat\n0 NOFILE\n"
    wheels = [f"16 100 30 0 {I} wheel.ldr", f"16 -100 30 0 {I} wheel.ldr", f"16 0 30 150 {I} wheel.ldr"]
    inside = measure.balance_report(model(wheels + [f"14 0 0 60 {I} 45601c01.dat"], extra=wheel))
    outside = measure.balance_report(model(wheels + [f"14 0 0 -100 {I} 45601c01.dat"], extra=wheel))
    assert inside["inside"] and inside["margin"] > 0
    assert not outside["inside"] and outside["margin"] < 0


def test_step_sizes_count_parts_per_step():
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -40 0 {UP} 4519.dat"], [f"0 0 20 0 {I} 32316.dat"])
    assert measure.step_sizes(text) == [("main.ldr", 1, 2), ("main.ldr", 2, 1)]


def test_part_with_nothing_to_hold_it_yet_is_floating():
    text = model([f"0 0 0 0 {I} 32316.dat"], [f"0 0 0 400 {I} 32316.dat"])
    assert [w[1] for w in kinds(measure.assembly_report(text), "floating")] == ["32316#1"]


@pytest.mark.parametrize("axle", ["3707", "55013", "15462", "87083"])
def test_a_beam_slides_onto_an_axle_with_a_stop_like_any_axle(axle):
    # Two axles stand up through the first beam and past where the second beam goes; the second slides on from above.
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -30 -20 {UP} 3707.dat", f"0 0 -30 20 {UP} {axle}.dat"],
                 [f"0 0 -20 0 {I} 32316.dat"])
    assert kinds(measure.assembly_report(text), "no-slide") == []


def test_pin_shut_in_on_both_sides_cannot_be_inserted():
    # 3L beams across, shifted half a hole, so their solid web sits on the pin's line
    above, below = f"14 10 -20 0 {ALONG_X} 32523.dat", f"14 10 20 0 {ALONG_X} 32523.dat"
    shut = model([f"0 0 0 0 {I} 32316.dat", above, below], [f"0 0 0 0 {UP} 61332.dat"])
    open_below = model([f"0 0 0 0 {I} 32316.dat", above], [f"0 0 0 0 {UP} 61332.dat"])
    assert [w[1] for w in kinds(measure.assembly_report(shut), "pin-blocked")] == ["61332#3"]
    assert kinds(measure.assembly_report(open_below), "pin-blocked") == []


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


def test_gear_pinned_to_the_beam_beside_it_is_held():
    # pins through the gear's own pin holes into the beam above; nothing under the gear on its axle
    pins = [f"0 0 10 {z} {UP} 61332.dat" for z in (-20, 20)]
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 40 0 {UP} 4519.dat", f"0 0 20 0 {FLAT} 46372.dat", *pins])
    report = measure.axle_report(text)
    assert kinds(report, "gear-free") == [] and kinds(report, "gear-play") == []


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
    assert [h[0] for h in measure.hole_list("32270.dat")] == [((0.0, 0.0, -10.0), "Z")]
    assert {h[0][0][0] for h in measure.hole_list("39789.dat") if h[0][1] == "Y"} == {-20.0, 0.0, 20.0}


def test_one_sided_connector_holes_are_holes():
    # The large motor draws its holes with connhol3 ("Connector Hole One-Sided"), whose origin is 10 inside the face.
    holes = dict(measure.hole_list("54675.dat"))
    assert holes[((40.0, -20.0, 0.0), "Y")] == ("connhol3.dat",)  # the top of a hole through the body at x 40
    assert holes[((40.0, -20.0, -20.0), "X")] == ("connhol3.dat",)  # a side hole, face at x 50
    rot = ((0, -1, 0), (1, 0, 0), (0, 0, 1))  # the primitive's Y (the hole's axis) along -X
    assert ("connhol3.dat", rot, (40, -20, -20)) in measure.SHAPES.hole_marks("54675.dat")


def test_holes_drawn_as_plain_cylinders_are_listed():
    plate = [h[0] for h in measure.hole_list("3738.dat")]
    assert plate == [((float(x), 4.0, 0.0), "Y") for x in range(-60, 61, 20)]
    wheel = {at for (at, axis), names in measure.hole_list("4185a.dat") if names == ("cylinder",)}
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


def test_access_command_names_blocked_features_and_unused_ports(tmp_path, capsys):
    path = tmp_path / "hub.mpd"
    over = f"0 40 -120 90 {I} 32316.dat"  # 30 LDU above the Bluetooth button, inside its 40 LDU of room
    path.write_text(model([f"14 0 0 0 {I} 45601c01.dat", over]).replace("0 test\n", "0 test\n0 !LC PORT A 54675 x\n"))
    measure.cmd_access(str(path))
    out = capsys.readouterr().out.splitlines()
    assert "45601c01#0 Bluetooth button  BLOCKED by 32316#1 10.0 deep" in out
    assert out[-1] == "1 of 6 hub feature(s) blocked (Bluetooth button); port(s) B C D E F not used, not checked"
    (tmp_path / "loose.mpd").write_text(model([f"0 0 -50 0 {I} 32316.dat"]))
    measure.cmd_access(str(tmp_path / "loose.mpd"))
    assert capsys.readouterr().out == "no hub in the model\n"


@pytest.mark.parametrize("slug", ["tank-1", "tank-2", "plane-1"])
def test_balance_motion_as_drawn_is_the_balance_check(slug):
    from lego_creator import clearance
    from lego_creator.balance import Stance
    from lego_creator.ldraw import parse

    text = measure.model_text(slug)
    doc = parse(text)
    rest = Stance(clearance.placed(doc, measure.SHAPES), clearance.turnings(doc), measure._mass).pose({})
    b = measure.balance_report(text)
    assert rest.cg == pytest.approx(b["cg"]) and rest.margin == pytest.approx(b["margin"])


def test_balance_motion_command_names_the_pose_that_tips(tmp_path, capsys):
    block = "0 FILE block.ldr\n0 !LC GROUND\n1 15 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n0 NOFILE\n"
    boom = ("0 FILE boom.ldr\n0 !LC TURN 1 0 0 0 0 0 0 90 boom\n"
            "1 14 0 -600 0 1 0 0 0 1 0 0 0 1 45601c01.dat\n0 NOFILE\n")
    corners = [f"16 {x} 0 {z} {I} block.ldr" for x in (-100, 100) for z in (-100, 100)]
    path = tmp_path / "boom.mpd"
    path.write_text(model(corners + [f"16 0 0 0 {I} boom.ldr"], extra=block + boom))
    measure.cmd_balance_motion(str(path))
    out = capsys.readouterr().out.splitlines()
    assert out[-1].startswith("worst of 7 pose(s), 15° apart, at boom.ldr#4 90°: centre of gravity x 0 z ")
    assert "OUTSIDE the contacts" in out[-1]


@pytest.mark.parametrize("command", ["overlap", "pins", "axles", "balance", "balance-motion", "steps", "assembly",
                                     "clearance", "access", "joints", "gears", "tracks", "cables"])
def test_every_model_command_runs_from_the_command_line(command):
    import subprocess
    run = subprocess.run([sys.executable, str(ROOT / "scripts" / "ldraw_measure.py"), command, "tank-1"],
                         capture_output=True, text=True, cwd=ROOT)
    assert run.returncode == 0, run.stderr[-500:]
