"""Rigid bodies, the motions their joints leave free and the play of wheels (lego_creator.structure). Skipped until
`lc fetch-ldraw`."""

import math
import subprocess
from pathlib import Path

import pytest

from lego_creator import joints, structure
from lego_creator.geometry import Shapes

ROOT = Path(__file__).resolve().parents[1]
SHAPES = Shapes((ROOT / "ldraw", ROOT / "custom"))

pytestmark = pytest.mark.skipif(SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
UP = "0 -1 0 1 0 0 0 0 1"  # a pin's or axle's local X along Y
ALONG_Z = "0 0 -1 0 1 0 1 0 0"  # a pin's or axle's local X along Z


def model(*lines, extra=""):
    body = "".join(f"1 {line}\n" for line in lines)
    return f"0 FILE main.ldr\n0 test\n{body}0 NOFILE\n{extra}"


def submodel(name, *lines):
    return f"0 FILE {name}\n" + "".join(f"{line}\n" for line in lines) + "0 NOFILE\n"


def analyse(text):
    m = joints.load(text, SHAPES)
    return structure.mechanisms(structure.bodies(m, *joints.find_joints(m)))


def groups(text):
    """Each free motion's bodies, sorted, with how many independent motions it has."""
    return sorted((tuple(sorted(f.bodies)), f.count) for f in analyse(text).free)


def blocked(m):
    return [(d.label, b) for d, b in m.declared]


# Four beams pinned at the corners of a 60 x 80 rectangle: 5L beams along Z at x 0 and 60 (holes z 0..80), 7L beams
# along X at z 0 and 80 (holes x 0..120). A planar four-bar has 3 x 3 - 2 x 4 = 1 degree of freedom. With no hub the
# frame is the first of the largest bodies, the beam at x 0.
RECTANGLE = [f"0 0 0 40 {I} 32316.dat", f"0 60 0 40 {I} 32316.dat",
             "0 60 -20 0 0 0 1 0 1 0 -1 0 0 32524.dat", "0 60 -20 80 0 0 1 0 1 0 -1 0 0 32524.dat"]


def corner(x, z, pin="3673", y=-10):
    return f"0 {x} {y} {z} {UP} {pin}.dat"


def test_four_beams_pinned_in_a_rectangle_have_one_free_motion():
    corners = [corner(x, z) for x in (0, 60) for z in (0, 80)]
    assert groups(model(*RECTANGLE, *corners)) == [(("32316#1", "32524#2", "32524#3"), 1)]


def test_a_diagonal_makes_the_rectangle_two_triangles_and_rigid():
    # A 7L beam along (0.6 0 0.8) at y -40, its holes 100 apart on corners (0, 0) and (60, 80), long pins there.
    diagonal = "0 36 -40 48 0.8 0 0.6 0 1 0 -0.6 0 0.8 32524.dat"
    corners = [corner(0, 0, "6558", -20), corner(60, 0), corner(0, 80), corner(60, 80, "6558", -20)]
    assert groups(model(*RECTANGLE, *corners, diagonal)) == []


# Two 5L beams stacked, holes along Y at z -40..40; pins standing up join them.
BEAMS = [f"0 0 0 0 {I} 32316.dat", f"0 0 -20 0 {I} 32316.dat"]


def pin(z):
    return f"0 0 -10 {z} {UP} 61332.dat"


def test_a_beam_on_a_single_pin_turns_about_it():
    [free] = analyse(model(*BEAMS, pin(20))).free
    assert (free.bodies, free.count, free.turns, str(free.line)) == (("32316#1",), 1, True, "Y at x 0 z 20")


def test_a_chain_of_two_beams_each_on_one_pin_has_two_motions():
    # The second beam turns on a pin at z 20 in the first, the third on a pin at z -20 in the second: two hinges
    # in series, one group joined by the second pin, which the second beam carries round.
    chain = model(*BEAMS, f"0 0 -40 0 {I} 32316.dat", pin(20), f"0 0 -30 -20 {UP} 61332.dat")
    assert groups(chain) == [(("32316#1", "32316#2"), 2)]


def test_two_pins_on_two_lines_hold_two_beams():
    assert analyse(model(*BEAMS, pin(-20), pin(20))).free == []


def test_a_one_hole_beam_and_a_pin_joiner_between_two_beams_turn_on_their_pin_like_a_bush():
    # Two 5L beams 80 apart, holes along X, tied on two lines: from the first a 3L pin runs through a 1L beam into
    # a pin joiner, and a 2L pin joins the joiner to the second. Each spacer can only spin on its own pin.
    across = "0 -1 0 1 0 0 0 0 1"
    ties = [line for z in (-20, 20) for line in (f"0 20 0 {z} {I} 6558.dat", f"0 20 0 {z} {across} 18654.dat",
                                                 f"0 50 0 {z} {I} 62462.dat", f"0 70 0 {z} {I} 61332.dat")]
    assert analyse(model(f"0 0 0 0 {across} 32316.dat", f"0 80 0 0 {across} 32316.dat", *ties)).free == []


def test_two_beams_on_one_axle_each_turn_about_it_alone():
    # The axle turns in all three beams; the two beams are joined only through it, and it stands still.
    beams = [f"0 0 {y} 0 {I} 32316.dat" for y in (0, -20, -40)]
    free = analyse(model(*beams, f"0 0 -20 0 {UP} 3705.dat")).free
    assert sorted((f.bodies, f.count, str(f.line)) for f in free) == [
        (("32316#1",), 1, "Y at x 0 z 0"), (("32316#2",), 1, "Y at x 0 z 0")]


def test_parts_nested_several_levels_deep_are_named_by_their_path():
    lines = [f"1 {line}" for line in (*BEAMS, pin(20))]
    nest = [("l1.ldr", [f"1 16 0 0 20 {I} l2.ldr"]), ("l2.ldr", [f"1 16 0 0 20 {I} l3.ldr"]),
            ("l3.ldr", [f"1 16 0 0 20 {I} l4.ldr"]), ("l4.ldr", lines)]
    [free] = analyse(model(f"16 0 0 0 {I} l1.ldr", extra="".join(submodel(n, *ls) for n, ls in nest))).free
    assert free.bodies == ("l1.ldr#0/l2.ldr#0/l3.ldr#0/l4.ldr#0/32316#1",)
    assert str(free.line) == "Y at x 0 z 80"


def lid(turn):
    """The second beam and its pin in a submodel `lid.ldr` that declares `turn`."""
    return model(BEAMS[0], f"16 0 0 0 {I} lid.ldr", extra=submodel("lid.ldr", turn, f"1 {BEAMS[1]}", f"1 {pin(20)}"))


def test_a_declared_turn_about_the_pin_moves_and_leaves_nothing_free():
    m = analyse(lid("0 !LC TURN 0 1 0 0 0 20 0 360 lid"))
    assert m.free == [] and blocked(m) == [("lid.ldr#1", False)]
    [(turn, _)] = m.declared
    assert (turn.kind, turn.role, str(turn.line)) == ("turn", "lid", "Y at x 0 z 20")


def test_a_declared_turn_that_cannot_turn_is_blocked():
    # About a line 40 LDU from the pin: the lid's pin hole would leave the pin. The lid still turns about its pin.
    m = analyse(lid("0 !LC TURN 0 1 0 0 0 60 0 360 lid"))
    assert blocked(m) == [("lid.ldr#1", True)]
    assert [(f.bodies, str(f.line)) for f in m.free] == [(("lid.ldr#1/32316#0",), "Y at x 0 z 20")]


# A frame: two cross blocks 6536 locked on one 4L axle along X (axle holes at x -40 and 40, y 0, z 0). Their pin
# holes stand along Z at x -40 and 40, y 20, z 0, and hold two 4L guide axles along Z (z -10..70).
FRAME = [f"0 -40 0 0 {I} 6536.dat", f"0 40 0 0 {I} 6536.dat", f"0 0 0 0 {I} 3705.dat"]
GUIDES = [f"0 -40 20 30 {ALONG_Z} 3705.dat", f"0 40 20 30 {ALONG_Z} 3705.dat"]
SLIDE = "0 !LC SLIDE 0 0 1 -40 20 carriage"


def test_a_gear_turning_on_its_axle_is_meant():
    # A 12-tooth gear locked on a 3L axle along Z that turns in the frame's pin hole at x -40, y 20.
    gear = model(*FRAME, f"0 -40 20 20 {ALONG_Z} 4519.dat", f"0 -40 20 40 {I} 32270.dat")
    assert analyse(gear).free == []


def carriage(*metas):
    """A 5L beam, its holes along Z at x -40..40, y 20, z 40..60, on both guide axles, in a submodel."""
    beam = "1 0 0 0 0 0 0 1 1 0 0 0 1 0 32316.dat"
    return model(*FRAME, *GUIDES, f"16 0 20 50 {I} cart.ldr", extra=submodel("cart.ldr", *metas, beam))


def test_a_carriage_on_two_parallel_guides_slides_where_declared():
    m = analyse(carriage(SLIDE))
    assert m.free == [] and blocked(m) == [("cart.ldr#5", False)]
    assert (m.declared[0][0].kind, m.declared[0][0].role) == ("slide", "carriage")


def test_a_carriage_without_a_declared_slide_is_held():
    m = analyse(carriage())
    assert m.free == [] and m.declared == []


def test_a_slide_on_guides_that_are_not_parallel_is_blocked():
    # The second cross block is turned so its pin hole stands along Y at x -20, z 20. The carriage is a cross block
    # whose pin hole rides on the guide along Z at x -40 and whose axle hole holds an axle along Y in that pin hole.
    frame = [FRAME[0], f"0 -20 0 0 1 0 0 0 0 -1 0 1 0 6536.dat", FRAME[2]]
    block = "1 0 0 0 0 0 -1 0 1 0 0 0 0 1 6536.dat"
    text = model(*frame, GUIDES[0], f"0 -20 10 20 {UP} 3705.dat", f"16 -20 20 20 {I} cart.ldr",
                 extra=submodel("cart.ldr", SLIDE, block))
    m = analyse(text)
    assert m.free == [] and blocked(m) == [("cart.ldr#5", True)]


# The real models.

def real(slug):
    return (ROOT / "models" / slug / "model.mpd").read_text(encoding="utf-8")


def test_tank_5s_bearing_beams_and_slide_blocks_are_held():
    # `joints` reported 22 hinges here; each beam or block is held on a second line. Only the rubber bands' rear hooks
    # turn, with the guide axle each is locked on (tank-5 findings.yaml).
    assert sorted((len(f.bodies), f.bodies[0].split("/")[-1].split("#")[0], f.count, f.line.point[:2])
                  for f in analyse(real("tank-5")).free) == [(1, "6536", 1, (-100.0, -20.0)), (1, "6536", 1, (100.0, -20.0))]


def test_tank_5_without_a_horn_tie_axle_lets_that_bearing_beam_turn_about_the_horn_axle():
    # Revision 7, whose idler beams hung on tie axles; from revision 8 they are pinned through connector blocks.
    tie_axle = "1 71 130 -120 120 1 0 0 0 1 0 0 0 1 60485.dat\n"
    text = history("07c4bbe", "tank-5")
    if text is None:
        pytest.skip("07c4bbe is not in this checkout")
    assert text.count(tie_axle) == 1
    [free] = analyse(text.replace(tie_axle, "")).free
    assert [b.split("#")[0] for b in free.bodies] == ["32525"]
    assert (free.count, free.turns, str(free.line)) == (1, True, "X at y -120 z -60")


def test_plane_1s_fin_fillers_each_turn_on_their_one_long_pin():
    # spec.md (plane-1), Fin fillers: each H-beam hangs on one long pin on the fore-and-aft line at x ±140, y -110.
    m = analyse(real("plane-1"))
    assert sorted((f.bodies[0].rsplit("/", 1)[-1].split("#")[0], f.count, str(f.line)) for f in m.free) == [
        ("14720", 1, "Z at x -140 y -110"), ("14720", 1, "Z at x 140 y -110")]
    assert [b for _, b in m.declared] == [False] * 3  # the gun and both fans turn


def test_excavator_1s_upper_body_and_boom_turn_and_nothing_else_does():
    # The upper body holds the hub, so the undercarriage turns the other way against it.
    m = analyse(real("excavator-1"))
    assert m.free == [] and [(d.role, b) for d, b in m.declared] == [("upper_body", False), ("boom", False)]


def test_deleting_one_of_tank_1s_turret_pins_leaves_its_beam_turning_on_the_other():
    # tank-1's turret beam sits on the hull beam on two pins at x -60 and 60, z 20.
    text = real("tank-1")
    assert analyse(text).free == []
    gone = "1 0 60 -50 20 0 -1 0 1 0 0 0 0 1 61332.dat\n"
    assert text.count(gone) == 1
    [free] = analyse(text.replace(gone, "")).free
    assert "turret.ldr#55/32524#0" in free.bodies and str(free.line) == "Y at x -60 z 20"


# Play. A hub with a 5 x 7 frame under it on two friction pins; the frame's pin holes along Y at x 20, z -60 and
# z -20, 20 span y 0..20. A wheel's lever is in multiples of the clearance c.

GEAR_Y = "1 0 0 0 0 -1 0 1 0"  # a gear's axle hole along Y
HUB = [f"0 0 0 0 {I} 45601.dat", f"0 -20 10 -40 {I} 64179.dat"]


def hub_pins(pin="61332"):
    return [f"0 {x} 0 -100 {UP} {pin}.dat" for x in (-60, 20)]


def overhung(y):
    """A 6L axle through the frame's hole at x 20, z -60 (y -9.5..109.5) and a 12-tooth gear on it at `y`."""
    return [f"0 20 50 -60 {UP} 3706.dat", f"0 20 {y} -60 {GEAR_Y} 32270.dat"]


def levers(text, *wheels):
    """The lever of each wheel `play` measures, by label, after checking that it measures exactly `wheels`."""
    m = joints.load(text, SHAPES)
    got = {lv.wheel: lv for lv in structure.play(structure.bodies(m, *joints.find_joints(m)))}
    assert sorted(got) == sorted(wheels)
    return got


@pytest.mark.parametrize("arm", [10, 60])
def test_a_wheel_overhung_beyond_one_bearing_reads_one_plus_twice_its_arm_over_the_bearing(arm):
    # The axle can tilt in its one bearing (y 0..20) by c at each end: at the gear, arm beyond the bearing's face,
    # the centre moves c x (1 + 2 x arm / 20).
    lv = levers(model(*HUB, *hub_pins(), *overhung(20 + arm)), "32270#5")["32270#5"]
    assert lv.lever == pytest.approx(1 + 2 * arm / 20) and lv.total == pytest.approx(lv.lever)
    assert (lv.wheel, lv.joint.a, lv.joint.b, lv.joint.kind) == ("32270#5", "3706#4", "64179#1", "axle-in-round-hole")


def test_a_second_bearing_beyond_the_wheel_brings_the_lever_below_one():
    # A 7L beam at y 40..60 on two long friction pins carries the axle's lower end: bearings y 0..20 and 40..60, the
    # gear at y 30. With one bearing at c, the other at SNUG c holds the axle alone, the gear 10 beyond its face:
    # SNUG x (1 + 2 x 10 / 20) = 0.2. The bearing at c does not bind while SNUG x (1 + 2 x 40 / 20) <= 1, the move
    # that line makes at the loose bearing's far end (y 0 or 60). With every joint at c the gear moves at most c.
    beam = [f"0 20 50 -40 {I} 32524.dat", *(f"0 20 30 {z} {UP} 6558.dat" for z in (-20, 20))]
    axle = [f"0 20 30 -60 {UP} 3705.dat", f"0 20 30 -60 {GEAR_Y} 32270.dat"]
    lv = levers(model(*HUB, *hub_pins(), *beam, *axle), "32270#8")["32270#8"]
    assert lv.lever == pytest.approx(structure.SNUG * (1 + 2 * 10 / 20)) and lv.total == pytest.approx(1.0)


def test_a_frame_on_friction_pins_adds_nothing_to_the_lever_and_on_free_pins_it_does():
    tight = levers(model(*HUB, *hub_pins("61332"), *overhung(80)), "32270#5")["32270#5"]
    loose = levers(model(*HUB, *hub_pins("3673"), *overhung(80)), "32270#5")["32270#5"]
    assert tight.lever == pytest.approx(7.0)
    assert loose.lever > tight.lever + 1 and loose.joint.a == "3706#4"


def test_a_wheel_on_a_motor_output_reads_zero():
    # A medium motor on two friction pins in the hub's left face; a 12-tooth gear on a 6L axle in its output.
    motor = [f"0 -100 -30 60 {I} 54696p01.dat", *(f"0 -70 -10 {z} {I} 61332.dat" for z in (40, 80)),
             f"0 -100 -120 60 {UP} 3706.dat", f"0 -100 -140 60 {GEAR_Y} 32270.dat"]
    got = levers(model(*HUB, *hub_pins(), *overhung(80), *motor), "32270#5", "32270#10")
    assert got["32270#10"].lever == 0 and got["32270#10"].joint is None and got["32270#10"].total == 0
    assert got["32270#5"].lever == pytest.approx(7.0)


def test_a_wheel_on_a_frame_that_turns_on_one_pin_moves_without_bound():
    lv = levers(model(*HUB, hub_pins()[0], *overhung(80)), "32270#4")["32270#4"]
    assert math.isinf(lv.lever) and lv.joint is None


# Bearings. The 12-tooth gear turns on a 4L axle in the frame's hole at x 20, z -60 (y 0..20) and, beyond the gear, in
# a 7L beam along Z at y 40..60 (holes z -100..20). The frame holds its hole both ways across the axle.

GEARED = [f"0 20 30 -60 {UP} 3705.dat", f"0 20 30 -60 {GEAR_Y} 32270.dat"]
OUTER = f"0 20 50 -40 {I} 32524.dat"


def tie(z):
    """A 3L axle from the frame's hole at x 20, `z` to the outer beam's."""
    return f"0 20 30 {z} {UP} 4519.dat"


def one_way(text):
    """`bearings` on `text`: each side held one way as (wheel, side, bearings, along, free), and the counts."""
    m = joints.load(text, SHAPES)
    got = structure.bearings(structure.bodies(m, *joints.find_joints(m)))

    def r(v):
        return tuple(round(x, 6) + 0.0 for x in v)

    return [(w.wheel, r(w.side), w.bearings, r(w.along), r(w.free)) for w in got.one_way], got.wheels, got.bearings


def test_a_beam_on_the_wheel_axle_and_one_tie_axle_holds_it_only_along_the_line_between_them():
    # Without the wheel's axle the outer beam turns about the tie axle at z -20, so its hole at z -60 moves along X.
    assert one_way(model(*HUB, *hub_pins(), *GEARED, OUTER, tie(-20))) == (
        [("32270#5", (0.0, 1.0, 0.0), ("32524#6",), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))], 1, 2)


def test_a_second_tie_axle_on_another_line_holds_the_outer_beam_both_ways():
    assert one_way(model(*HUB, *hub_pins(), *GEARED, OUTER, tie(-20), tie(20))) == ([], 1, 2)


def test_a_bearing_held_one_way_beside_one_held_both_ways_on_the_same_side_is_no_finding():
    # The gear hangs at y 80, beyond the outer beam: the frame and the outer beam are both on its -Y side.
    assert one_way(model(*HUB, *hub_pins(), *overhung(80), OUTER, tie(-20))) == ([], 1, 2)


def test_a_sloping_outer_beam_holds_along_the_line_to_its_tie_axle_and_is_free_square_to_it():
    # A 7L along X at y 20..40, z 20 (holes x -80..40), pinned to the frame at x -60 and 20, holds a 2L tie axle at
    # x -40. The outer 7L slopes from the wheel's axle (x 20, z -60) to that tie axle (x -40, z 20): holes 0 and 5,
    # 100 LDU apart along (-0.6 0 0.8). Turning about the tie axle, its hole at the wheel moves along (0.8 0 0.6).
    base = ["0 -20 30 20 0 0 1 0 1 0 -1 0 0 32524.dat", *(f"0 {x} 20 20 {UP} 61332.dat" for x in (-60, 20))]
    outer = ["0 -16 50 -12 0.8 0 -0.6 0 1 0 0.6 0 0.8 32524.dat", f"0 -40 40 20 {UP} 32062.dat"]
    assert one_way(model(*HUB, *hub_pins(), *base, *GEARED, *outer)) == (
        [("32270#8", (0.0, 1.0, 0.0), ("32524#9",), (-0.6, 0.0, 0.8), (0.8, 0.0, 0.6))], 1, 2)


# The bearings each real model holds one way, as `bearings` found them when it came in. tank-5 at 07c4bbe: each outer
# bearing beam of the front and the horn idler sits on its wheel's axle and one tie axle (spec.md, Bearing beams).
# plane-1: the rear gun T-beam hangs on one friction pin besides the gun axle (spec.md, Rear gun T-beam).
ONE_WAY = {
    "tank-5": [("57519#84", (1.0, 0.0, 0.0), ("32524#133",)), ("57519#88", (-1.0, 0.0, 0.0), ("32524#134",)),
               ("57519#113", (1.0, 0.0, 0.0), ("32525#131",)), ("57519#116", (-1.0, 0.0, 0.0), ("32525#132",))],
    "plane-1": [("32270#62", (0.0, 0.0, 1.0), ("60484#59",))],
    "tank-1": [], "tank-2": [], "tank-3": [], "tank-4": [], "excavator-1": [],
}
WAYS = {"tank-5": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)), "plane-1": ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0))}


@pytest.mark.parametrize("slug", ONE_WAY)
def test_the_real_models_hold_these_bearings_one_way(slug):
    text = history("07c4bbe", slug) if slug == "tank-5" else real(slug)
    if text is None:
        pytest.skip("07c4bbe is not in this checkout")
    got, _, _ = one_way(text)
    assert sorted(w[:3] for w in got) == sorted(ONE_WAY[slug])
    assert all(w[3:] == WAYS[slug] for w in got)


def test_tank_5_with_its_idler_beams_pinned_through_connector_blocks_holds_every_bearing_both_ways():
    assert one_way(real("tank-5"))[0] == []


def history(rev, slug):
    """models/<slug>/model.mpd at `rev`, or None outside a git checkout that has it (a shallow clone)."""
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:models/{slug}/model.mpd"],
                           capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.stdout if r.returncode == 0 else None


# ADR 0008: the versions the maintainer rejected read 2.5 or more at the wheel he named, each version that fixed
# it less; tank 5 when play came in (86e26df) reads less everywhere. (revision, slug, wheel part, its y and z on
# the right, lever, the pin or axle and the part it turns in).
HISTORY = [
    ("b744523^", "tank-4", "32498", (0, 220), 5.10, ("32073", "41239")),
    ("b744523", "tank-4", "32498", (0, 200), 0.70, None),
    ("dc7cf32", "tank-5", "57519", (-120, -60), 3.42, ("3707", "40490")),
    ("7942419", "tank-5", "57519", (-120, -60), 1.45, None),
    ("26becc8", "tank-5", "57519", (0, 360), 7.64, ("3707", "42003")),
    ("21d7550", "tank-5", "57519", (0, 360), 4.26, ("3749", "32316")),
    ("86e26df", "tank-5", "57519", (0, 360), 1.84, None),
    ("86e26df", "tank-5", "57519", (-120, -60), 1.45, None),
    ("86e26df", "tank-5", "57519", (0, 0), 0.77, None),
    ("86e26df", "tank-5", "57519", (-80, 280), 0.0, None),
]


@pytest.mark.parametrize("rev, slug, part, at, lever, joint", HISTORY, ids=[f"{h[1]}@{h[0]}-y{h[3][0]}z{h[3][1]}"
                                                                          for h in HISTORY])
def test_the_rejected_versions_read_a_lever_of_2_5_or_more_and_their_fixes_less(rev, slug, part, at, lever, joint):
    text = history(rev, slug)
    if text is None:
        pytest.skip(f"{rev} is not in this checkout")
    m = joints.load(text, SHAPES)
    got = structure.play(structure.bodies(m, *joints.find_joints(m)))
    named = [lv for lv in got if m.parts[lv.wheel].part == part and m.parts[lv.wheel].pos[0] > 0
             and m.parts[lv.wheel].pos[1:] == at]
    assert len(named) == 1
    lv = named[0]
    assert lv.lever == pytest.approx(lever, abs=0.005)
    assert (lv.lever >= structure.LEVER) == (joint is not None)
    if joint is not None:
        assert (m.parts[lv.joint.a].part, m.parts[lv.joint.b].part) == joint
    if rev == "86e26df":
        assert max(lv.lever for lv in got) < structure.LEVER
