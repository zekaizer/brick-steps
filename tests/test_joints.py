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
    assert [g for g in report.idle if "46372" in g] == ["46372#201"]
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
