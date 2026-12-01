"""Joints and gear trains (lego_creator.joints). Skipped until `lc fetch-ldraw` has run."""

from fractions import Fraction
from pathlib import Path

import pytest

from lego_creator import joints
from lego_creator.geometry import AXLES, GEARS, PIN_LIKE, PIN_SEGMENTS, TOOTHED, Shapes

ROOT = Path(__file__).resolve().parents[1]
SHAPES = Shapes((ROOT / "ldraw", ROOT / "custom"))

pytestmark = pytest.mark.skipif(SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
UP = "0 -1 0 1 0 0 0 0 1"  # local X along Y: pins and axles standing up
FLAT = "1 0 0 0 0 -1 0 1 0"  # gear axis along Y


def model(*lines, extra=""):
    body = "".join(f"1 {line}\n" for line in lines)
    return f"0 FILE main.ldr\n0 test\n{body}0 NOFILE\n{extra}"


def real(slug):
    return (ROOT / "models" / slug / "model.mpd").read_text(encoding="utf-8")


def kinds(report, kind):
    return [w for w in report if w[0] == kind]


def trains(slug, port, part, text=None):
    """The trains of a port whose shaft holds a part with this id."""
    report = joints.gear_report(joints.load(text or real(slug), SHAPES))
    return [t for t in report.trains
            if t.port == port and any(m.split("/")[-1].startswith(part + "#") for m in t.members)]


def test_every_pin_has_its_lengths_and_every_gear_turns_on_an_axle():
    assert set(PIN_SEGMENTS) == PIN_LIKE - AXLES
    assert set(TOOTHED) - {"18938"} <= GEARS  # the turntable top turns on its base, not on an axle


# Two 5L beams stacked, holes along Y at z -40..40; pins standing up join them.
BEAMS = [f"0 0 0 0 {I} 32316.dat", f"0 0 -20 0 {I} 32316.dat"]


def pin(z):
    return f"0 0 -10 {z} {UP} 61332.dat"


def test_two_pins_in_different_holes_hold_two_beams_rigidly():
    report = joints.joint_report(joints.load(model(*BEAMS, pin(-20), pin(20)), SHAPES))
    assert kinds(report, "hinge") == [] and kinds(report, "floating") == [] and kinds(report, "single-joint") == []


def test_one_pin_between_two_beams_is_a_hinge_held_by_a_single_joint():
    report = joints.joint_report(joints.load(model(*BEAMS, pin(20)), SHAPES))
    [hinge] = kinds(report, "hinge")
    assert "Y" in hinge[3] and "61332#2" in hinge[4]
    assert len(kinds(report, "single-joint")) == 1


def test_beam_without_pins_is_floating():
    report = joints.joint_report(joints.load(model(*BEAMS), SHAPES))
    assert [w[1] for w in kinds(report, "floating")] == ["32316#1"]


def gears_on_a_beam(distance):
    # A 12- and a 20-tooth gear on axles standing in a 9L beam; 12 + 20 teeth mesh at 40 LDU.
    return model(f"0 0 0 0 {I} 40490.dat", f"0 0 -30 -40 {UP} 4519.dat", f"0 0 -30 {distance - 40} {UP} 4519.dat",
                 f"0 0 -30 -40 {FLAT} 32270.dat", f"0 0 -30 {distance - 40} {FLAT} 18575.dat")


def test_gears_at_the_book_distance_mesh():
    report = joints.gear_report(joints.load(gears_on_a_beam(40), SHAPES))
    assert [(m[0], m[1], m[2]) for m in report.meshes] == [("32270#3", "18575#4", "parallel")]
    assert report.idle == [] and report.jammed == []


def test_gears_too_close_are_jammed_and_too_far_mesh_nothing():
    close = joints.gear_report(joints.load(gears_on_a_beam(35), SHAPES))
    assert close.meshes == [] and [j[1:3] for j in close.jammed] == [("32270#3", "18575#4")]
    far = joints.gear_report(joints.load(gears_on_a_beam(60), SHAPES))
    assert far.meshes == [] and far.idle == ["32270#3", "18575#4"]


# Known answers from the models' specs.

def test_plane_1_fans_turn_9_to_7_both_the_same_way():
    # spec.md (plane-1): "at its rear a 36-tooth gear drives a 28-tooth gear on each fan axle ...
    # The fans turn 1.29 times as fast as the motor, both the same way."
    fans = trains("plane-1", "B", "4185a")
    assert len(fans) == 2
    assert {t.ratio for t in fans} == {Fraction(36, 28)}
    assert fans[0].omega == fans[1].omega


def test_plane_1_gun_turns_one_to_one_through_the_bevel_pair():
    # spec.md (plane-1): "The lower bevel gear turns the gun axle ... Ratio 1:1."
    [gun] = trains("plane-1", "A", "4185a")
    assert gun.ratio == 1
    report = joints.gear_report(joints.load(real("plane-1"), SHAPES))
    crossed = [m for m in report.meshes if m[2] == "crossed"]
    assert len(crossed) == 2 and all("32270" in m[0] and "32270" in m[1] for m in crossed)


@pytest.mark.parametrize("slug", ["tank-2", "tank-3"])
def test_turret_turns_once_for_each_motor_turn(slug):
    # spec.md (tank-2): "The gear's four pin holes carry the turret, so the motor turns the turret directly ...
    # One motor rotation is one turret turn." The gun (15L beam) is pinned to the gear.
    [turret] = trains(slug, "C", "32278")
    assert turret.ratio == 1 and turret.sense == "same"


@pytest.mark.parametrize("slug", ["tank-1", "tank-2", "tank-3", "tank-4"])
def test_drive_sprockets_turn_with_their_motors(slug):
    # spec.md (tank-1): "Each motor turns a sprocket directly through a 7L axle"; tank-4: the motors'
    # "outputs on the rear axles".
    for port in "AB":
        [drive] = trains(slug, port, "57519")
        assert drive.ratio == 1 and drive.sense == "same"


# Mutations of real models, written to a temporary copy.

def mutated(tmp_path, slug, old, new=""):
    text = real(slug)
    assert text.count(old) == 1
    path = tmp_path / f"{slug}.mpd"
    path.write_text(text.replace(old, new), encoding="utf-8")
    return path.read_text(encoding="utf-8")


def test_moving_a_fan_gear_5_ldu_loses_its_mesh(tmp_path):
    text = mutated(tmp_path, "plane-1", "1 71 80 -110 320 1 0 0 0 1 0 0 0 1 46372.dat",
                   "1 71 85 -110 320 1 0 0 0 1 0 0 0 1 46372.dat")
    report = joints.gear_report(joints.load(text, SHAPES))
    assert [g for g in report.idle if "46372" in g] == ["46372#205"]
    assert len(trains("plane-1", "B", "46372", text)) == 1


TURRET_PINS = ("1 0 60 -50 20 0 -1 0 1 0 0 0 0 1 61332.dat\n", "1 0 -60 -50 20 0 -1 0 1 0 0 0 0 1 61332.dat\n")


def test_deleting_one_of_two_pins_between_two_beams_leaves_a_hinge(tmp_path):
    # tank-1's turret beam sits on the hull beam on two pins.
    assert kinds(joints.joint_report(joints.load(real("tank-1"), SHAPES)), "hinge") == []
    text = mutated(tmp_path, "tank-1", TURRET_PINS[0])
    [hinge] = kinds(joints.joint_report(joints.load(text, SHAPES)), "hinge")
    assert hinge[2].startswith("turret.ldr#55/32524#0") and hinge[3] == "Y at x -60 z 20"


def test_deleting_every_pin_of_a_part_leaves_it_floating(tmp_path):
    text = real("tank-1")
    for line in TURRET_PINS:
        text = text.replace(line, "")
    path = tmp_path / "tank-1.mpd"
    path.write_text(text, encoding="utf-8")
    floating = kinds(joints.joint_report(joints.load(path.read_text(encoding="utf-8"), SHAPES)), "floating")
    assert [w[1].split()[0] for w in floating] == ["turret.ldr#55/32524#0"]


# Hardening: edges of the tolerances, every orientation, deep and mirrored sub-assemblies, odd input.

def parallel_pair(distance):
    """A 12- and a 20-tooth gear standing free, `distance` apart along Z: they mesh at 40, their tips (one module
    beyond the pitch circle) meet at 45."""
    return model(f"0 0 -30 0 {FLAT} 32270.dat", f"0 0 -30 {distance} {FLAT} 18575.dat")


@pytest.mark.parametrize("distance, state", [(40, "mesh"), (41.0, "mesh"), (39.0, "mesh"), (41.1, "loose"),
                                             (38.9, "jammed"), (44.9, "loose"), (45, None)])
def test_parallel_mesh_tolerance_edges(distance, state):
    r = joints.gear_report(joints.load(parallel_pair(distance), SHAPES))
    got = "mesh" if r.meshes else "loose" if r.loose else "jammed" if r.jammed else None
    assert got == state


CROSSED = "0 0 -1 0 1 0 1 0 0"  # gear axis along X


@pytest.mark.parametrize("offset, state", [(20, "mesh"), (21.0, "mesh"), (19.0, "mesh"), (21.1, "loose"),
                                           (18.9, "jammed")])
def test_crossed_mesh_tolerance_edges(offset, state):
    # Two 12-tooth gears on axes along Y and X that meet at the origin; each sits 1.25 * 12 + 5 = 20 from it.
    text = model(f"0 0 -{offset} 0 {FLAT} 32270.dat", f"0 20 0 0 {CROSSED} 32270.dat")
    r = joints.gear_report(joints.load(text, SHAPES))
    got = "mesh" if r.meshes else "loose" if r.loose else "jammed" if r.jammed else None
    assert got == state and (state != "mesh" or r.meshes[0][2] == "crossed")


@pytest.mark.parametrize("off, joined", [(0, True), (1.0, True), (1.1, False)])
def test_pin_off_the_hole_line(off, joined):
    found, _ = joints.find_joints(joints.load(model(BEAMS[0], f"0 {off} -10 20 {UP} 61332.dat"), SHAPES))
    assert bool(found) == joined


@pytest.mark.parametrize("depth, joined", [(2, False), (3, True)])
def test_pin_that_only_touches_a_part_is_no_joint(depth, joined):
    # The beam spans y -10..10; the pin's lower end reaches `depth` into it.
    found, _ = joints.find_joints(joints.load(model(BEAMS[0], f"0 0 {-30 + depth} 20 {UP} 61332.dat"), SHAPES))
    assert [(j.b, round(j.length)) for j in found] == ([("32316#0", depth)] if joined else [])


TABLE = ["1 0 0 0 1 0 0 0 1", "0 0 1 0 1 0 -1 0 0", "0 0 -1 0 1 0 1 0 0", "-1 0 0 0 1 0 0 0 -1", "1 0 0 0 0 -1 0 1 0",
         "1 0 0 0 0 1 0 -1 0", "1 0 0 0 -1 0 0 0 -1", "0 -1 0 1 0 0 0 0 1", "0 1 0 -1 0 0 0 0 1", "0 1 0 0 0 -1 -1 0 0",
         "0 0 1 1 0 0 0 1 0", "0 1 0 0 0 1 1 0 0", "0 -1 0 0 0 -1 1 0 0", "0 0 -1 -1 0 0 0 1 0"]


def placed(matrix, *lines, at="30 -40 70"):
    """`lines` as a sub-assembly placed with `matrix`."""
    sub = "0 FILE unit.ldr\n" + "".join(f"1 {line}\n" for line in lines) + "0 NOFILE\n"
    return model(f"16 {at} {matrix} unit.ldr", extra=sub)


@pytest.mark.parametrize("matrix", TABLE)
def test_every_table_rotation_keeps_joints_and_meshes(matrix):
    hinge = joints.joint_report(joints.load(placed(matrix, *BEAMS, pin(20)), SHAPES))
    assert len(kinds(hinge, "hinge")) == 1 and len(kinds(hinge, "single-joint")) == 1
    rigid = joints.joint_report(joints.load(placed(matrix, *BEAMS, pin(-20), pin(20)), SHAPES))
    assert kinds(rigid, "hinge") == [] and kinds(rigid, "floating") == []
    gears = joints.gear_report(joints.load(placed(matrix, f"0 0 -30 0 {FLAT} 32270.dat",
                                                  f"0 0 -30 40 {FLAT} 18575.dat"), SHAPES))
    assert len(gears.meshes) == 1


# A large motor driving a 12-tooth gear on a 3L axle in its output; a 20-tooth gear beside it meshes.
DRIVE = [f"0 0 0 0 {I} 54675.dat", f"0 0 -60 0 {UP} 4519.dat", f"0 0 -80 0 {FLAT} 32270.dat",
         f"0 40 -80 0 {FLAT} 18575.dat"]


def test_mirrored_copies_drive_the_same_way_as_their_own_motors():
    sub = "0 FILE drive.ldr\n" + "".join(f"1 {line}\n" for line in DRIVE) + "0 NOFILE\n"
    text = model("16 200 0 0 0 1 0 -1 0 0 0 0 1 drive.ldr", "16 -200 0 0 0 -1 0 1 0 0 0 0 1 drive.ldr", extra=sub)
    r = joints.gear_report(joints.load(text, SHAPES))
    driven = [t for t in r.trains if any("18575" in w for w in t.wheels)]
    assert [(t.ratio, t.sense) for t in driven] == [(Fraction(3, 5), "opposite")] * 2
    assert driven[0].omega == tuple(-c for c in driven[1].omega)
    direct = [t for t in r.trains if not any("18575" in w for w in t.wheels)]
    assert [(t.ratio, t.sense, t.port) for t in direct] == [(1, "same", "?")] * 2


def nested(l4, l3=()):
    """Raw lines `l4` four submodels down, each placed 20 further along Z; `l3` beside it one level up."""
    subs = {"l1.ldr": [f"1 16 0 0 20 {I} l2.ldr"], "l2.ldr": [f"1 16 0 0 20 {I} l3.ldr"],
            "l3.ldr": [f"1 16 0 0 20 {I} l4.ldr", *l3], "l4.ldr": l4}
    extra = "".join(f"0 FILE {name}\n" + "".join(x + "\n" for x in lines) + "0 NOFILE\n"
                    for name, lines in subs.items())
    return model(f"16 0 0 0 {I} l1.ldr", extra=extra)


def test_parts_nested_several_levels_deep():
    text = nested([f"1 {line}" for line in (*BEAMS, pin(20))])
    [hinge] = kinds(joints.joint_report(joints.load(text, SHAPES)), "hinge")
    assert hinge[1] == "l1.ldr#0/l2.ldr#0/l3.ldr#0/l4.ldr#0/32316#0"


def test_a_turn_declared_deep_down_covers_its_hinge():
    lid = ["0 !LC TURN 0 1 0 0 0 20 0 360 lid", f"1 {BEAMS[1]}", f"1 {pin(20)}"]
    report = joints.joint_report(joints.load(nested(lid, [f"1 {BEAMS[0]}"]), SHAPES))
    assert kinds(report, "hinge") == [] and "1 hinge(s) declared" in report[-1][1]
    off_axis = [line.replace("0 0 20 0 360", "0 0 60 0 360") for line in lid]
    report = joints.joint_report(joints.load(nested(off_axis, [f"1 {BEAMS[0]}"]), SHAPES))
    assert len(kinds(report, "hinge")) == 1


def test_unknown_parts_are_reported_not_fatal():
    text = model(*BEAMS, pin(20), f"0 0 -60 0 {I} zz9999.dat", f"0 0 -30 60 {FLAT} 6589.dat")
    report = joints.joint_report(joints.load(text, SHAPES))
    assert ("not-checked", "unknown part", "1 part(s): zz9999#3") in report
    gears = joints.gear_report(joints.load(text, SHAPES))
    assert gears.unknown == ["6589#4"] and gears.meshes == []


def test_a_model_without_gears_or_hub():
    text = model(*BEAMS, pin(-20), pin(20))
    gears = joints.gear_report(joints.load(text, SHAPES))
    assert (gears.meshes, gears.idle, gears.jammed, gears.trains) == ([], [], [], [])
    assert joints.joint_report(joints.load(text, SHAPES))[-1][0] == "summary"


def test_an_axle_through_several_beams_joins_each_on_one_line():
    beams = [f"0 0 {y} 0 {I} 32316.dat" for y in (0, -20, -40)]
    found, _ = joints.find_joints(joints.load(model(*beams, f"0 0 -20 0 {UP} 3705.dat"), SHAPES))
    assert sorted((j.b, j.kind) for j in found) == [(f"32316#{n}", "axle-in-round-hole") for n in range(3)]
    hinges = kinds(joints.joint_report(joints.load(model(*beams, f"0 0 -20 0 {UP} 3705.dat"), SHAPES)), "hinge")
    assert hinges and {h[3] for h in hinges} == {"Y at x 0 z 0"}


@pytest.mark.parametrize("reach, held", [(5, True), (2, False)])
def test_gear_on_the_end_of_an_axle(reach, held):
    # The axle stands in the beam and ends at y -50, `reach` into the gear (20 thick) above it.
    text = model(BEAMS[0], f"0 0 -20 0 {UP} 4519.dat", f"0 0 {-60 + reach} 0 {FLAT} 32270.dat")
    found, _ = joints.find_joints(joints.load(text, SHAPES))
    on_gear = [(j.kind, j.length) for j in found if j.b == "32270#2"]
    assert [kind for kind, _ in on_gear] == (["axle-locked"] if held else [])
    assert all(reach - 1 <= length <= reach for _, length in on_gear)  # the axle's end is rounded 0.5 in
    floating = kinds(joints.joint_report(joints.load(text, SHAPES)), "floating")
    assert [w[1] for w in floating] == ([] if held else ["32270#2"])


def test_three_gears_meshing_in_a_ring_are_jammed():
    # Three 12-tooth gears 30 apart in a triangle: each pair must turn opposite ways, which a ring of three cannot.
    h = 30 * 3 ** 0.5 / 2
    text = model(f"0 0 -30 0 {FLAT} 32270.dat", f"0 30 -30 0 {FLAT} 32270.dat", f"0 15 -30 {h} {FLAT} 32270.dat")
    r = joints.gear_report(joints.load(text, SHAPES))
    assert len(r.meshes) == 3 and [j[0] for j in r.jammed] == ["cycle"]


# A gear in a `0 !LC TURN` sub-assembly meshing a gear held outside it: a swing drive.

def test_excavator_swing_motor_walks_the_upper_body_around_the_fixed_ring():
    # spec (excavator-1): the swing motor's 20-tooth gear meshes the 60-tooth turntable ring fixed to the
    # undercarriage, so the motor turns the whole upper body, a third of a turn for each motor turn.
    if not (ROOT / "models" / "excavator-1" / "model.mpd").exists():
        pytest.skip("excavator-1 is not on this branch")
    r = joints.gear_report(joints.load(real("excavator-1"), SHAPES))
    assert r.jammed == []
    [swing] = [t for t in r.trains if t.port == "C" and t.wheels == ("upper.ldr#62",)]
    assert swing.ratio == Fraction(1, 3) and swing.sense == "same"


# The frame: a large motor with a 36-tooth gear pinned on its top through two pin holes, axis Y at x -40 z 100.
FRAME = [f"0 0 0 0 {I} 54675.dat", f"0 -40 -30 80 {UP} 61332.dat", f"0 -40 -30 120 {UP} 61332.dat",
         "0 -40 -40 100 0 1 0 0 0 1 1 0 0 32498.dat"]
# A second large motor whose 12-tooth output gear meshes the 36-tooth one, 1.25 * (12 + 36) = 60 away at x 20.
SWING = [f"0 20 40 100 {I} 54675.dat", f"0 20 -20 100 {UP} 4519.dat", f"0 20 -40 100 {FLAT} 32270.dat"]
ON_RING = "0 !LC TURN 0 1 0 -40 0 100 -180 180 arm"  # about the 36-tooth gear's axis
ARM = f"16 0 0 0 {I} arm.ldr"


def swing(*subs, main=(ARM,), frame=FRAME):
    """`frame` and `main` in the main model, then `subs` as (name, lines) submodels."""
    extra = "".join(f"0 FILE {name}\n" + "".join(x + "\n" for x in lines) + "0 NOFILE\n" for name, lines in subs)
    return joints.gear_report(joints.load(model(*frame, *main, extra=extra), SHAPES))


def arm(turn=ON_RING):
    return ("arm.ldr", [turn, *(f"1 {line}" for line in SWING)])


def test_a_motor_in_a_turn_walks_its_gear_around_a_held_gear_on_the_turn_axis():
    r = swing(arm())
    assert r.jammed == []
    [walk] = [t for t in r.trains if t.wheels == ("arm.ldr#4",)]
    # The held gear stays still, so the arm turns as the 12-tooth gear walks around 36 teeth: 12/36 of a turn,
    # the same way as the motor turns its gear.
    assert walk.ratio == Fraction(1, 3) and walk.sense == "same"
    assert abs(walk.omega[1] + 1 / 3) < 1e-9 and walk.omega[0] == walk.omega[2] == 0
    assert "arm.ldr#4/54675#0" in walk.members and not any(m.startswith("54675") for m in walk.members)
    [gear] = [t for t in r.trains if t.wheels == ("arm.ldr#4/32270#2",)]
    assert gear.ratio == 1 and gear.sense == "same"


def turned(report):
    """Labels of the sub-assemblies the trains turn."""
    return [t.wheels[0] for t in report.trains if t.wheels and t.wheels[0].split("/")[-1].startswith(("arm", "out"))]


@pytest.mark.parametrize("offset, drives", [(0, True), (1.0, True), (1.5, False), (10, False)])
def test_a_turn_off_the_held_gears_axis_cannot_walk_around_it(offset, drives):
    # Turning about another line would carry the 12-tooth gear away from the 36-tooth one: nothing can move.
    r = swing(arm(ON_RING.replace("-40 0 100", f"-40 0 {100 + offset}")))
    assert turned(r) == (["arm.ldr#4"] if drives else [])
    assert [j[:3] for j in r.jammed] == ([] if drives else [("held", "arm.ldr#4/32270#2", "32498#3")])


@pytest.mark.parametrize("frame, main, lines", [
    # No 0 !LC TURN: the gear is held by the frame, as before.
    (FRAME, (ARM,), SWING),
    # The motor stands outside the sub-assembly and turns its gear against the frame, so the gear cannot walk.
    (FRAME, (SWING[0], ARM), [ON_RING, *SWING[1:]]),
    # The motor that holds the 36-tooth gear rides in the sub-assembly: the sub-assembly is held by it.
    (FRAME[1:], (ARM,), [ON_RING, FRAME[0], *SWING]),
])
def test_a_gear_held_by_the_frame_without_a_turn_around_it_is_jammed(frame, main, lines):
    sub = ("arm.ldr", [line if line.startswith("0 !") else f"1 {line}" for line in lines])
    r = swing(sub, main=main, frame=frame)
    assert turned(r) == [] and [j[0] for j in r.jammed] == ["held"]
    assert [(t.ratio, t.sense) for t in r.trains if any("32270" in w for w in t.wheels)] == [(1, "same")]


def test_an_idler_in_a_turn_between_a_motor_outside_and_a_held_gear_is_jammed():
    # The motor's own 12-tooth gear stands outside, 30 beside a 12-tooth idler in the sub-assembly; the idler meshes
    # the 36-tooth gear. Listed first, the idler alone could walk; driven from outside, it cannot.
    idler = ("arm.ldr", [ON_RING, f"1 0 20 -40 100 {FLAT} 32270.dat"])
    motor = [f"0 20 40 130 {I} 54675.dat", f"0 20 -20 130 {UP} 4519.dat", f"0 20 -40 130 {FLAT} 32270.dat"]
    r = swing(idler, main=(ARM, *motor))
    assert len(r.meshes) == 2 and turned(r) == []
    assert [j[:3] for j in r.jammed] == [("held", "arm.ldr#4/32270#0", "32498#3")]


@pytest.mark.parametrize("outer, inner, walks", [
    ("0 !LC TURN 1 0 0 0 -40 100 -30 30 boom", ON_RING, "outer.ldr#4/arm.ldr#0"),
    (ON_RING, "0 !LC TURN 1 0 0 0 -40 100 -30 30 boom", "outer.ldr#4"),
    (ON_RING, ON_RING, "outer.ldr#4/arm.ldr#0"),  # the innermost: what holds it to the outer one is not known
])
def test_nested_turns_the_one_on_the_held_gears_axis_walks(outer, inner, walks):
    r = swing(("outer.ldr", [outer, f"1 {ARM}"]), arm(inner), main=(f"16 0 0 0 {I} outer.ldr",))
    assert r.jammed == [] and turned(r) == [walks]
    [walk] = [t for t in r.trains if t.wheels == (walks,)]
    assert walk.ratio == Fraction(1, 3) and walk.sense == "same"
