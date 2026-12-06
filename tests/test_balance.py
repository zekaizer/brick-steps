"""Balance as drawn and while turning sub-assemblies move. Skipped until `lc fetch-ldraw` has run."""

from pathlib import Path

import pytest

from lego_creator import assembly, clearance
from lego_creator.balance import Stance, balance_report, part_mass
from lego_creator.check import Model
from lego_creator.geometry import Shapes
from lego_creator.ldraw import parse

ROOT = Path(__file__).resolve().parents[1]
SHAPES = Shapes((ROOT / "ldraw", ROOT / "custom"))

pytestmark = pytest.mark.skipif(SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
GRAMS = {"3001": 50.0, "45601c01": 100.0}
# Four 2 x 4 bricks (x ±40, z ±20, bottom at y 24) at (±100, ±100) stand on the floor: their contacts reach
# x ±140 and z ±120, so a centre of gravity at the middle is 120 LDU inside the nearest edge.
BLOCK = "0 FILE block.ldr\n0 !LC GROUND\n1 15 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n0 NOFILE\n"
CORNERS = [f"1 16 {x} 0 {z} {I} block.ldr" for x in (-100, 100) for z in (-100, 100)]
# A boom turning about X at the origin, with the hub 600 above the pivot: 100 g against the bricks' 200 g, so
# when it lies flat the centre of gravity moves 200 LDU.
BOOM = ("0 FILE boom.ldr\n0 !LC TURN 1 0 0 0 0 0 {start} {end} boom\n"
        "1 14 0 -600 0 1 0 0 0 1 0 0 0 1 45601c01.dat\n0 NOFILE\n")


def stance(*lines, extra=""):
    doc = parse("0 FILE main.ldr\n" + "".join(f"{line}\n" for line in lines) + "0 NOFILE\n" + BLOCK + extra)
    return Stance(clearance.placed(doc, SHAPES), clearance.turnings(doc), lambda p: GRAMS.get(p.part, 0.0))


def boom(start, end):
    return stance(*CORNERS, f"1 16 0 0 0 {I} boom.ldr", extra=BOOM.format(start=start, end=end))


def test_as_drawn_the_centre_of_gravity_is_over_the_middle():
    rest = boom(0, 30).sweep().rest
    assert rest.cg == pytest.approx((0, 0), abs=1e-6) and rest.margin == pytest.approx(120)


def test_a_boom_within_its_range_keeps_the_model_standing():
    # At 30 degrees the hub is 300 out, the centre of gravity 100: 20 inside the edge at z -120 or 120.
    s = boom(0, 30).sweep()
    assert s.worst.margin == pytest.approx(20) and s.worst.angles == {"boom.ldr#4": 30}


def test_a_boom_whose_range_lays_it_flat_tips_the_model():
    s = boom(0, 90).sweep()
    assert s.worst.margin == pytest.approx(-80) and s.worst.angles == {"boom.ldr#4": 90}
    assert s.alone["boom.ldr#4"] == s.worst


def test_a_range_across_zero_is_tried_at_both_ends():
    s = boom(-90, 30).sweep()
    assert s.worst.margin == pytest.approx(-80) and s.worst.angles == {"boom.ldr#4": -90}


def test_a_full_turn_is_tried_all_the_way_round():
    # The ends of 0..360 are the drawn pose; the boom lies flat at 90 and 270.
    s = boom(0, 360).sweep()
    assert s.worst.margin == pytest.approx(-80) and s.worst.angles["boom.ldr#4"] in (90, 270)


def test_a_turn_inside_a_turn_moves_with_it():
    # A turret about the vertical axis carries the boom: boom flat then turret a quarter turn puts the hub 600 out
    # along X, not along Z.
    turret = "0 FILE turret.ldr\n0 !LC TURN 0 -1 0 0 0 0 0 90 turret\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 boom.ldr\n0 NOFILE\n"
    st = stance(*CORNERS, f"1 16 0 0 0 {I} turret.ldr", extra=turret + BOOM.format(start=0, end=90))
    assert [t.label for t in st.turnings] == ["turret.ldr#4", "turret.ldr#4/boom.ldr#0"]
    pose = st.pose({"turret.ldr#4": 90, "turret.ldr#4/boom.ldr#0": 90})
    assert abs(pose.cg[0]) == pytest.approx(200) and pose.cg[1] == pytest.approx(0, abs=1e-6)
    assert pose.margin == pytest.approx(-60)
    assert st.sweep().worst.margin == pytest.approx(-80)


def test_too_many_combinations_widen_the_step_but_keep_the_ends():
    s = boom(0, 90).sweep(limit=3)
    assert s.step > 15 and s.worst.margin == pytest.approx(-80)


def test_ground_that_turns_moves_the_contacts():
    # The -X, +Z corner brick sits in a leg turning about the vertical through the origin. A half turn stands it
    # on the +X, -Z brick: the centre of gravity moves to (50, -50), 70 from the edge at z -120.
    leg = "0 FILE leg.ldr\n0 !LC TURN 0 -1 0 0 0 0 0 180 leg\n1 16 -100 0 100 1 0 0 0 1 0 0 0 1 block.ldr\n0 NOFILE\n"
    st = stance(*CORNERS[:1], *CORNERS[2:], f"1 16 0 0 0 {I} leg.ldr", extra=leg)
    assert st.pose({}).margin == pytest.approx(120)
    turned = st.pose({"leg.ldr#3": 180})
    assert turned.cg == pytest.approx((50, -50)) and turned.margin == pytest.approx(70)


def test_a_ground_part_above_the_floor_is_no_contact():
    # The +X, +Z brick raised 10: the contacts' nearest edge runs from (140, -80) to (-60, 120), x + z = 60.
    raised = [line.replace(" 0 100 ", " -10 100 ") if line.startswith("1 16 100 ") else line for line in CORNERS]
    assert stance(*raised).pose({}).margin == pytest.approx(60 / 2 ** 0.5)


def test_without_ground_there_is_no_support():
    doc = parse("0 FILE main.ldr\n1 14 0 0 0 1 0 0 0 1 0 0 0 1 45601c01.dat\n")
    rest = Stance(clearance.placed(doc, SHAPES), [], lambda p: 1.0).pose({})
    assert rest.margin == float("-inf")


def test_unknown_parts_weigh_what_the_table_says_and_do_not_stop_the_sweep():
    s = stance(*CORNERS, f"1 0 0 -50 0 {I} nosuch.dat").sweep()
    assert s.rest.margin == pytest.approx(120) and s.poses == 1


def test_balance_compares_the_centre_of_gravity_with_the_wheels():
    wheel = "0 FILE wheel.ldr\n0 !LC GROUND\n1 15 0 0 0 1 0 0 0 1 0 0 0 1 56903.dat\n0 NOFILE\n"
    wheels = [f"1 16 100 30 0 {I} wheel.ldr", f"1 16 -100 30 0 {I} wheel.ldr", f"1 16 0 30 150 {I} wheel.ldr"]

    def report(*lines):
        return balance_report(assembly.placements("0 FILE main.ldr\n" + "".join(f"{line}\n" for line in lines)
                                                  + "0 NOFILE\n" + wheel, SHAPES))

    inside = report(*wheels, f"1 14 0 0 60 {I} 45601c01.dat")
    outside = report(*wheels, f"1 14 0 0 -100 {I} 45601c01.dat")
    assert inside["inside"] and inside["margin"] > 0
    assert not outside["inside"] and outside["margin"] < 0


@pytest.mark.parametrize("slug", ["tank-1", "tank-2", "plane-1"])
def test_balance_motion_as_drawn_is_the_balance_check(slug):
    m = Model((ROOT / "models" / slug / "model.mpd").read_text(encoding="utf-8"), SHAPES)
    rest = Stance(m.parts, clearance.turnings(m.doc), part_mass).pose({})
    b = balance_report(m.placements)
    assert rest.cg == pytest.approx(b["cg"]) and rest.margin == pytest.approx(b["margin"])
