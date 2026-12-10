"""`place` in scripts/ldraw_measure.py: lines of real models reproduced from connections alone.

Skipped until `lc fetch-ldraw` has run.
"""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

from lego_creator.placement import ROTATIONS, Joint, Refusal

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ldraw_measure", ROOT / "scripts" / "ldraw_measure.py")
assert spec and spec.loader
measure = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = measure  # dataclasses look their module up by name
spec.loader.exec_module(measure)

pytestmark = pytest.mark.skipif(measure.SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")


def hole(part: str, x: float, y: float, z: float) -> int:
    """Index of the joint of `part` whose line runs through local point (x, y, z) within its span."""
    point = (x, y, z)
    for j in measure.part_joints(part):
        off = [point[k] - j.centre[k] for k in range(3) if k != j.axis]
        if all(abs(d) < 0.5 for d in off) and j.span[0] - 0.5 <= point[j.axis] <= j.span[1] + 0.5:
            return j.index
    raise AssertionError(f"no joint of {part} through {point}")


def file_line(slug: str, text: str) -> str:
    lines = (ROOT / "models" / slug / "model.mpd").read_text(encoding="utf-8").splitlines()
    [line] = [line for line in lines if line == text]
    return line


def placed(slug: str, part: str, **kw) -> list[str]:
    report = measure.place_report(measure.model_text(slug), part, **kw)
    return [line for _, line in report["placements"]]


def test_beam_holes_are_one_joint_each_with_both_faces():
    beam = measure.part_joints("32524")
    assert [j.centre for j in beam] == [(0, 0, z) for z in (-60, -40, -20, 0, 20, 40, 60)]
    # the end hole is drawn as two face rings, the others as one beamhole
    assert {(j.kind, j.shaft, j.axis, j.span, j.faces) for j in beam} == {("pin", False, 1, (-10, 10), (True, True))}


def test_one_sided_hole_is_as_deep_as_its_bore_and_a_bare_ring_is_assumed_a_module():
    motor = {j.index: j for j in measure.part_joints("54675")}
    # connhol3 ("Connector Hole One-Sided"): a ring at the face and an 18 LDU bore, from each side of the body
    under, over = motor[hole("54675", 40, 30, 0)], motor[hole("54675", 40, -30, 0)]
    assert (under.kind, under.axis, under.span, under.faces, under.assumed) == ("pin", 1, (12, 30), (False, True), False)
    assert (over.span, over.faces) == ((-30, -12), (True, False))
    ring = motor[hole("54675", 0, -50, -20)]  # one pin hole of the output drawn as a face ring only
    assert (ring.span, ring.faces, ring.assumed) == ((-50, -30), (True, False), True)
    output = motor[hole("54675", 0, -50, 0)]  # the output: an axle hole drawn 20 deep
    assert (output.kind, output.span, output.faces) == ("axle", (-50, -30), (True, True))


def test_gear_axle_hole_drawn_with_axl2hole_is_found():
    assert [(j.kind, j.centre, j.axis, j.span) for j in measure.part_joints("32270")] == [("axle", (0, 0, 0), 2, (-10, 10))]


def test_angle_connector_sockets_drawn_with_reduced_axle_hole_edges_are_found():
    # 32013 (#1) has one socket, 32034 (#2, 180 degrees) one at each end; both draw them with axl2hol2..9.
    one = measure.part_joints("32013")
    assert sorted((j.kind, j.axis) for j in one) == [("axle", 2), ("pin", 0)]
    socket = one[hole("32013", 0, 0, -20)]
    assert socket.kind == "axle" and -30 <= socket.span[0] <= -29 and socket.span[1] == -10
    straight = measure.part_joints("32034")
    assert sorted((j.kind, j.axis) for j in straight) == [("axle", 2), ("axle", 2), ("pin", 0)]
    assert {hole("32034", 0, 0, -20), hole("32034", 0, 0, 20)} == {j.index for j in straight if j.kind == "axle"}


def test_an_axle_moulded_onto_a_part_is_not_an_axle_hole():
    # 22961 draws its axle with axleend20, 6553 with an axle's perimeter beside its own axle hole, 32005 its rod
    # with a bare perimeter.
    assert [(j.kind, j.axis, j.span) for j in measure.part_joints("22961")] == [("pin", 1, (-10, 10))]
    assert [(j.kind, j.axis, j.span) for j in measure.part_joints("6553")] == [("axle", 0, (-10, 10))]
    assert measure.part_joints("32005") == ()


def test_sprocket_axle_hole_merges_its_primitives_and_pins_are_shafts():
    sprocket = measure.part_joints("57519")
    [axle] = [j for j in sprocket if j.kind == "axle"]
    assert (axle.centre, axle.axis, axle.span) == ((0, 0, 0), 2, (-10, 10))
    [pin] = measure.part_joints("61332")
    assert (pin.kind, pin.shaft, pin.axis, pin.span) == ("pin", True, 0, (-20, 20))
    [axle3] = measure.part_joints("4519")
    assert (axle3.kind, axle3.shaft, axle3.span) == ("axle", True, (-30, 30))


def test_tank_motor_flush_on_the_beam_hole():
    want = file_line("tank-1", "1 322 -40 0 0 0 1 0 -1 0 0 0 0 1 54675.dat")
    got = placed("tank-1", "54675", hole=hole("54675", 40, 30, 0), to=f"32524#0:{hole('32524', 0, 0, -60)}",
                 flush=-1, rot="Rz-90", color="322")
    assert got == [want]


def test_tank_long_pin_through_the_beam_hole():
    want = file_line("tank-1", "1 1 0 -40 0 1 0 0 0 1 0 0 0 1 6558.dat")
    got = placed("tank-1", "6558", to=f"32524#0:{hole('32524', 0, 0, -60)}", rot="identity", color="1")
    assert got == [want]


def test_tank_bush_flush_on_the_motor_axle_hole():
    want = file_line("tank-1", "1 71 100 0 0 0 0 1 0 1 0 -1 0 0 3713.dat")
    got = placed("tank-1", "3713", hole=0, to=f"54675#7:{hole('54675', 0, -50, 0)}", flush=1, rot="Ry+90", color="71")
    assert got == [want]


def test_tank_sprocket_on_the_axle_and_flush_on_the_half_bush():
    want = file_line("tank-1", "1 0 150 0 0 0 0 1 0 1 0 -1 0 0 57519.dat")
    axle = hole("57519", 0, 0, 0)
    assert placed("tank-1", "57519", hole=axle, to="44294#16:0", along=30, rot="Ry+90", color="0") == [want]
    assert placed("tank-1", "57519", hole=axle, to="32123b#22:0", flush=1, rot="Ry+90", color="0") == [want]


def test_tank_turret_pin_in_its_submodel_coordinates():
    want = file_line("tank-1", "1 71 0 -70 20 0 -1 0 1 0 0 0 0 1 3673.dat")
    report = measure.place_report(measure.model_text("tank-1"), "3673", to=f"turret.ldr#55/32524#0:{hole('32524', 0, 0, 0)}",
                                  face=-1, rot="Rz+90", color="71")
    assert report["frame"] == "turret.ldr"
    assert [line for _, line in report["placements"]] == [want]


def test_plane_beam_flush_on_the_motor_top_holes():
    want = file_line("plane-1", "1 0 40 -70 220 1 0 0 0 1 0 0 0 1 40490.dat")
    got = placed("plane-1", "40490", hole=hole("40490", 0, 0, -60), to=f"54675#154:{hole('54675', -40, -30, 120)}",
                 flush=-1, rot="identity", color="0")
    assert got == [want]


def test_plane_pin_half_through_the_frame():
    want = file_line("plane-1", "1 0 60 20 -20 0 -1 0 1 0 0 0 0 1 61332.dat")
    got = placed("plane-1", "61332", to=f"39794#1:{hole('39794', 60, 0, -20)}", face=1, rot="Rz+90", color="0")
    assert got == [want]


def test_plane_gear_on_the_motor_axle():
    want = file_line("plane-1", "1 0 0 -90 280 1 0 0 0 0 -1 0 1 0 32270.dat")
    got = placed("plane-1", "32270", hole=hole("32270", 0, 0, 0), to="4519#163:0", along=-20, rot="Rx+90", color="0")
    assert got == [want]


def test_candidates_list_every_table_rotation_that_lines_the_axes_up():
    report = measure.place_report(measure.model_text("tank-1"), "6558", to=f"32524#0:{hole('32524', 0, 0, -60)}")
    names = [p.rotation for p, _ in report["placements"]]
    # local X of the pin onto X: identity, Ry180, Rx+90, Rx-90, Rx180
    assert names == ["identity", "Ry180", "Rx+90", "Rx-90", "Rx180"]
    assert all(p.position == (0, -40, 0) for p, _ in report["placements"])
    # what is already on that line in the model, as the `line` command reports it
    on_line = {h[0]: h[1:] for h in report["line"]["holes"]}
    # the same joints and spans `place` works with: the motors' one-sided bores, the beam's hole
    assert on_line[f"32524#0:{hole('32524', 0, 0, -60)}"] == (-10, 10)
    assert on_line[f"54675#6:{hole('54675', 40, 30, 0)}"] == (-28, -10)
    assert on_line[f"54675#7:{hole('54675', -40, 30, 0)}"] == (10, 28)
    assert [c[0] for c in report["line"]["connectors"]] == ["6558#1"]


def test_a_pin_does_not_go_into_an_axle_hole():
    with pytest.raises(Refusal, match="axle hole"):
        placed("tank-1", "61332", to=f"54675#7:{hole('54675', 0, -50, 0)}")


def test_a_missing_hole_index_is_refused():
    with pytest.raises(Refusal, match="no joint 99"):
        placed("tank-1", "6558", to="32524#0:99")
    with pytest.raises(Refusal, match="no joint 7"):
        placed("tank-1", "32524", hole=7, to="6558#1:0")


def test_a_rotation_that_turns_the_joint_off_the_target_axis_is_refused():
    with pytest.raises(Refusal, match="Rz\\+90 turns"):
        placed("tank-1", "6558", to=f"32524#0:{hole('32524', 0, 0, -60)}", rot="Rz+90")


def test_flush_against_an_assumed_end_is_refused():
    # Rz+90 puts the motor's body on the beam's side of its face ring: the touching end is inside the motor
    report = measure.place_report(measure.model_text("tank-1"), "54675", hole=hole("54675", 40, 30, 0),
                                  to=f"32524#0:{hole('32524', 0, 0, -60)}", flush=-1)
    assert "Rz-90" in [p.rotation for p, _ in report["placements"]]
    assert any(s.startswith("Rz+90") and s.endswith("is inside the part") for s in report["skipped"])
    # the bare ring on the output face: its far end is only assumed
    with pytest.raises(Refusal, match="inside the part \\(depth 20 assumed\\)"):
        placed("tank-1", "3713", to=f"54675#7:{hole('54675', 0, -50, -20)}", flush=-1, rot="Ry+90")



def test_target_not_on_an_axis_is_refused():
    j = Joint("x", 0, (0, 0, 0), 0, "pin", False, (-10, 10), (True, True))
    tilted = ((1, 0, 0), (0, 0.8, -0.6), (0, 0.6, 0.8))
    with pytest.raises(Refusal, match="not along an axis"):
        j.moved(((0.8, -0.6, 0), (0.6, 0.8, 0), (0, 0, 1)), (0, 0, 0))
    assert j.moved(tilted, (0, 0, 0)).axis == 0  # turned about its own axis: still along X


def test_raw_point_target():
    want = file_line("plane-1", "1 0 60 20 -20 0 -1 0 1 0 0 0 0 1 61332.dat")
    assert placed("plane-1", "61332", at=(60, 20, -20), axis="Y", rot="Rz+90", color="0") == [want]


def test_rotations_match_the_ldraw_spike_tables():
    skill = (ROOT / ".claude" / "skills" / "ldraw-spike" / "SKILL.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([^|]+?) \| `([-\d. ]+)` \|", skill, re.MULTILINE)
    table = {name: tuple(tuple(float(v) for v in m.split()[r * 3:r * 3 + 3]) for r in range(3)) for name, m in rows}
    assert table == ROTATIONS


def test_an_l_beam_stands_with_its_short_arm_forward_along_the_bottom():
    # 3 x 5 L-beam: long arm down from (y -80) to the corner (y 0), short arm forward (-Z) at y 0.
    assert "L beam down, arm forward" in ROTATIONS
    report = measure.place_report(measure.model_text("tank-5"), "32526", hole=hole("32526", 0, 0, 80),
                                  at=(190, 0, 280), axis="X", rot="L beam down, arm forward", color="15")
    [line] = [line for _, line in report["placements"]]
    assert line == "1 15 190 -80 280 0 -1 0 0 0 1 -1 0 0 32526.dat"
    first = measure.place_report(measure.model_text("tank-5"), "32526", hole=hole("32526", 0, 0, 0),
                                 at=(190, -80, 280), axis="X", rot="L beam down, arm forward", color="15")
    tip = measure.place_report(measure.model_text("tank-5"), "32526", hole=hole("32526", 40, 0, 80),
                               at=(190, 0, 240), axis="X", rot="L beam down, arm forward", color="15")
    assert [line for _, line in first["placements"]] == [line] == [line for _, line in tip["placements"]]


def test_a_3_4_5_slope_puts_a_beam_hole_five_along_on_the_grid():
    # A brace from a hole to another 60 back and 80 down: holes 0 and 5 of a 7L beam, 100 apart.
    assert "beam 4 down 3 back" in ROTATIONS
    [line] = placed("tank-5", "32524", hole=hole("32524", 0, 0, -60), at=(100, -120, -60), axis="X",
                    rot="beam 4 down 3 back", color="322")
    assert line == "1 322 100 -72 -24 0 -1 0 0.6 0 0.8 -0.8 0 0.6 32524.dat"
    fifth = measure.place_report(measure.model_text("tank-5"), "32524", hole=hole("32524", 0, 0, 40),
                                 at=(100, -40, 0), axis="X", rot="beam 4 down 3 back", color="322")
    assert [line for _, line in fifth["placements"]] == [line]


def test_a_part_with_several_joints_needs_a_hole_index():
    with pytest.raises(Refusal, match="give --hole: 54675 has 38 joints"):
        placed("tank-1", "54675", to=f"32524#0:{hole('32524', 0, 0, -60)}")


def test_a_shaft_target_needs_no_joint_index():
    want = file_line("tank-1", "1 0 150 0 0 0 0 1 0 1 0 -1 0 0 57519.dat")
    assert placed("tank-1", "57519", hole=hole("57519", 0, 0, 0), to="44294#16", along=30, rot="Ry+90",
                  color="0") == [want]


def test_a_submodel_or_unknown_label_is_no_target():
    with pytest.raises(Refusal, match="track.ldr#53 is a submodel"):
        placed("tank-1", "6558", to="track.ldr#53:0")
    with pytest.raises(SystemExit, match="no part labelled 32524#9"):
        placed("tank-1", "6558", to="32524#9:0")


def test_a_target_two_submodels_down_is_in_its_own_coordinates():
    report = measure.place_report(measure.model_text("tank-1"), "3713", hole=0,
                                  to="turret.ldr#55/turret-head.ldr#2/32073#1", rot="identity")
    assert report["frame"] == "turret-head.ldr"
    assert [p.position for p, _ in report["placements"]] == [(20, -80, -20)]


def test_join_rules_for_shafts_and_mixed_holes():
    beam_hole = f"32524#0:{hole('32524', 0, 0, -60)}"
    with pytest.raises(Refusal, match="both pins or axles"):
        placed("tank-1", "61332", to="6558#1")
    assert "turns freely" in measure.place_report(measure.model_text("tank-1"), "4519", to=beam_hole)["note"]
    assert "axle end" in measure.place_report(measure.model_text("tank-1"), "43093", to=beam_hole)["note"]
    gear_on_beam = measure.place_report(measure.model_text("tank-1"), "32270", hole=hole("32270", 0, 0, 0),
                                        to=beam_hole, flush=1)
    assert "only an axle goes through both" in gear_on_beam["note"]


def test_face_and_flush_on_a_point_use_the_point():
    # a point has no length: face puts the centre on it, flush puts the pin's end on it
    def report(**kw):
        text = measure.model_text("tank-1")
        return [p.position for p, _ in measure.place_report(text, "61332", at=(0, 0, 0), axis="Y", rot="Rz+90",
                                                             **kw)["placements"]]

    assert report(face=1) == [(0, 0, 0)]
    assert report(flush=1) == [(0, 20, 0)] and report(flush=-1) == [(0, -20, 0)]


def test_a_point_in_a_submodel_has_no_model_line_report():
    report = measure.place_report(measure.model_text("tank-1"), "61332", at=(0, 0, 0), axis="Y", frame="turret.ldr")
    assert report["frame"] == "turret.ldr" and report["line"] is None


def test_an_unknown_label_lists_the_labels_of_that_part():
    with pytest.raises(SystemExit, match=r"no part labelled 54675#0\. 54675 in this model: 54675#6, 54675#7"):
        placed("tank-1", "6558", to="54675#0:0")
    with pytest.raises(SystemExit, match="no part labelled 3001#0. No 3001 in this model"):
        placed("tank-1", "6558", to="3001#0:0")


def test_holes_lists_the_numbered_joints_place_takes(capsys):
    measure.cmd_holes("32524")
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "  0  pin hole along Y at (0, 0, -60), Y -10..10" and len(lines) == 7
    assert "joints PART" not in measure.__doc__  # `joints` is the model-wide joint graph


def test_a_one_sided_hole_is_measured_from_its_opening():
    # the motor's side hole is a bore 18 deep open at y 50 (world); a beam centred on it sits on the grid at y 40,
    # half a module in from the opening, where a pin seated flush at the face has its middle
    report = measure.place_report(measure.model_text("tank-1"), "32524", hole=0, to="54675#6:0", rot="identity")
    assert report["target"].span == (32, 50) and report["target"].centre[1] == 40
    assert [line for _, line in report["placements"]] == ["1 16 -60 40 40 1 0 0 0 1 0 0 0 1 32524.dat"]
    assert report["warnings"] == []
    under = {j.index: j for j in measure.part_joints("54675")}[hole("54675", 40, 30, 0)]
    assert (under.span, under.centre) == ((12, 30), (40, 20, 0))


def test_a_position_off_the_grid_along_the_axis_is_warned():
    # tank-1's half bushes sit half a module off the grid on purpose: reproduced, with the warning
    want = file_line("tank-1", "1 14 135 0 0 0 0 1 0 1 0 -1 0 0 32123b.dat")
    report = measure.place_report(measure.model_text("tank-1"), "32123b", to="3713#18", flush=1, rot="Ry+90",
                                  color="14")
    assert [line for _, line in report["placements"]] == [want]
    assert report["warnings"] == ["Ry+90: X 135 is 5 LDU off the 10 LDU grid along the joint's axis"]
    on_grid = measure.place_report(measure.model_text("tank-1"), "3713", hole=0, to=f"54675#7:{hole('54675', 0, -50, 0)}",
                                   flush=1)
    assert on_grid["warnings"] == []
