"""A model as it is built (lego_creator.assembly): loose axles and gears, step sizes, build order. Skipped until
`lc fetch-ldraw` has run."""

from pathlib import Path

import pytest

from lego_creator import assembly
from lego_creator.check import Model
from lego_creator.geometry import Shapes

ROOT = Path(__file__).resolve().parents[1]
SHAPES = Shapes((ROOT / "ldraw", ROOT / "custom"))

pytestmark = pytest.mark.skipif(SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
UP = "0 -1 0 1 0 0 0 0 1"  # local X along Y: pins and axles standing up
FLAT = "1 0 0 0 0 -1 0 1 0"  # gear axis along Y
ALONG_X = "0 0 1 0 1 0 -1 0 0"  # beam lying along X, holes vertical


def model(*steps, extra=""):
    body = "".join("".join(f"1 {line}\n" for line in step) + "0 STEP\n" for step in steps)
    return f"0 FILE main.ldr\n0 test\n{body}0 NOFILE\n{extra}"


def kinds(report, kind):
    return [w for w in report if w[0] == kind]


def axle_report(text):
    m = Model(text, SHAPES)
    return assembly.axle_report(m.placements, m.structure)


def assembly_report(text):
    return assembly.assembly_report(assembly.placements(text, SHAPES))


def test_axle_that_stops_at_a_beam_face_is_reported():
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -40 0 {UP} 4519.dat", f"0 0 -30 40 {UP} 4519.dat"])
    report = axle_report(text)
    touching = kinds(report, "touches-only")
    assert [w[1] for w in touching] == ["4519#1"]
    assert "32316#0" in touching[0][2]


def test_gear_that_can_slide_off_the_axle_end_is_free():
    # flush with the axle's top end, a half bush under it
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -30 40 {UP} 4519.dat",
                  f"0 0 -50 40 {FLAT} 32270.dat", f"0 0 -35 40 {FLAT} 32123b.dat"])
    report = axle_report(text)
    assert [(w[1], w[2]) for w in kinds(report, "gear-free")] == [("32270#2", "-Y")]
    assert kinds(report, "gear-play") == []


def test_gear_with_a_gap_to_the_next_part_has_play():
    band = "15 0 -20 61 0 0 1 0 1 0 -1 0 0 85543.dat"  # a rubber band across the gap is no stop
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -30 40 {UP} 4519.dat",
                  f"0 0 -40 40 {FLAT} 32270.dat", f"0 0 -55 40 {FLAT} 32123b.dat", band])
    report = axle_report(text)
    assert [w[1:3] + (w[4],) for w in kinds(report, "gear-play")] == [("32270#2", "+Y", "20 LDU to 32316#0")]
    assert kinds(report, "gear-free") == []


def test_axle_turning_in_a_beam_with_nothing_on_one_side_is_free():
    # a bush on top of the beam; the axle ends flush with the beam's bottom face (tank-4's idlers, 2026-12-06)
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -20 40 {UP} 4519.dat", f"0 0 -20 40 {FLAT} 3713.dat"])
    report = axle_report(text)
    assert [w[1:4] for w in kinds(report, "axle-free")] == [("4519#1", "-Y", "32316#0")]
    assert kinds(report, "axle-play") == []


def test_axle_with_a_bush_on_each_side_of_its_beam_is_held():
    bushes = [f"0 0 {y} 40 {FLAT} 3713.dat" for y in (-20, 20)]
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 0 40 {UP} 4519.dat", *bushes])
    report = axle_report(text)
    assert kinds(report, "axle-free") == [] and kinds(report, "axle-play") == []


def test_axle_with_a_gap_between_its_bush_and_the_beam_has_play():
    bushes = [f"0 0 -25 40 {FLAT} 3713.dat", f"0 0 20 40 {FLAT} 3713.dat"]
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 0 40 {UP} 4519.dat", *bushes])
    report = axle_report(text)
    assert [w[1:3] + (w[4],) for w in kinds(report, "axle-play")] == [("4519#1", "+Y", "5 LDU to 32316#0")]
    assert kinds(report, "axle-free") == []


def test_axle_stop_under_the_beam_holds_the_axle():
    # 87083's stop is its local +X end, here the bottom; a bush on top holds the other way
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -28 40 {UP} 87083.dat", f"0 0 -20 40 {FLAT} 3713.dat"])
    report = axle_report(text)
    assert kinds(report, "axle-free") == [] and kinds(report, "axle-play") == []


def test_gear_pinned_to_the_beam_beside_it_is_held():
    # pins through the gear's own pin holes into the beam above; nothing under the gear on its axle
    pins = [f"0 0 10 {z} {UP} 61332.dat" for z in (-20, 20)]
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 40 0 {UP} 4519.dat", f"0 0 20 0 {FLAT} 46372.dat", *pins])
    report = axle_report(text)
    assert kinds(report, "gear-free") == [] and kinds(report, "gear-play") == []


def test_step_sizes_count_parts_per_step():
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -40 0 {UP} 4519.dat"], [f"0 0 20 0 {I} 32316.dat"])
    assert assembly.step_sizes(text) == [("main.ldr", 1, 2), ("main.ldr", 2, 1)]


def test_part_with_nothing_to_hold_it_yet_is_floating():
    text = model([f"0 0 0 0 {I} 32316.dat"], [f"0 0 0 400 {I} 32316.dat"])
    assert [w[1] for w in kinds(assembly_report(text), "floating")] == ["32316#1"]


@pytest.mark.parametrize("axle", ["3707", "55013", "15462", "87083"])
def test_a_beam_slides_onto_an_axle_with_a_stop_like_any_axle(axle):
    # Two axles stand up through the first beam and past where the second beam goes; the second slides on from above.
    text = model([f"0 0 0 0 {I} 32316.dat", f"0 0 -30 -20 {UP} 3707.dat", f"0 0 -30 20 {UP} {axle}.dat"],
                 [f"0 0 -20 0 {I} 32316.dat"])
    assert kinds(assembly_report(text), "no-slide") == []


def test_pin_shut_in_on_both_sides_cannot_be_inserted():
    # 3L beams across, shifted half a hole, so their solid web sits on the pin's line
    above, below = f"14 10 -20 0 {ALONG_X} 32523.dat", f"14 10 20 0 {ALONG_X} 32523.dat"
    shut = model([f"0 0 0 0 {I} 32316.dat", above, below], [f"0 0 0 0 {UP} 61332.dat"])
    open_below = model([f"0 0 0 0 {I} 32316.dat", above], [f"0 0 0 0 {UP} 61332.dat"])
    assert [w[1] for w in kinds(assembly_report(shut), "pin-blocked")] == ["61332#3"]
    assert kinds(assembly_report(open_below), "pin-blocked") == []


def test_a_pin_on_the_line_of_a_hole_but_beside_the_part_is_not_gone_onto():
    # The second beam lies between two others, 10 above a pin that stands on the line of its middle hole.
    pin, above, below = f"0 0 60 0 {UP} 61332.dat", f"14 10 -20 0 {ALONG_X} 32523.dat", f"14 10 20 0 {ALONG_X} 32523.dat"
    assert kinds(assembly_report(model([pin, above, below], [f"0 0 0 0 {I} 32316.dat"])), "no-slide") == []
    onto = f"0 0 10 0 {UP} 61332.dat"
    assert [w[1] for w in kinds(assembly_report(model([onto, above, below], [f"0 0 0 0 {I} 32316.dat"])),
                                "no-slide")] == ["32316#3"]
