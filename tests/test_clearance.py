"""Room under a model, from real part geometry. Skipped until `lc fetch-ldraw` has run."""

import math
from pathlib import Path

import pytest

from lego_creator import clearance
from lego_creator.clearance import Region
from lego_creator.geometry import Shapes
from lego_creator.ldraw import parse

ROOT = Path(__file__).resolve().parents[1]
SHAPES = Shapes((ROOT / "ldraw", ROOT / "custom"))

pytestmark = pytest.mark.skipif(SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
# Brick 3001: x ±40, body y 0..24, z ±20. Beam 32316: x ±9, y ±10, z ±49.
BLOCK = "0 FILE block.ldr\n0 !LC GROUND\n1 15 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n0 NOFILE\n"
# Every matrix in the ldraw-spike skill's rotation tables.
TABLE = ["1 0 0 0 1 0 0 0 1", "0 0 1 0 1 0 -1 0 0", "0 0 -1 0 1 0 1 0 0", "-1 0 0 0 1 0 0 0 -1",
         "1 0 0 0 0 -1 0 1 0", "1 0 0 0 0 1 0 -1 0", "1 0 0 0 -1 0 0 0 -1", "0 -1 0 1 0 0 0 0 1",
         "0 1 0 -1 0 0 0 0 1", "0 1 0 0 0 -1 -1 0 0", "0 0 1 1 0 0 0 1 0", "0 1 0 0 0 1 1 0 0",
         "0 -1 0 0 0 -1 1 0 0", "0 0 -1 -1 0 0 0 1 0"]


def model(*lines, extra=BLOCK):
    body = "".join(f"1 {line}\n" for line in lines)
    return f"0 FILE main.ldr\n{body}0 NOFILE\n{extra}"


def parts_of(text):
    return clearance.placed(parse(text), SHAPES)


def heights(text, region=clearance.EVERYWHERE):
    parts = parts_of(text)
    at = clearance.floor(parts)
    return {p.label: round(at - y, 1) for p, y in clearance.clearance(parts, region)}


def test_floor_is_the_bottom_of_the_grounded_parts():
    # The block's body reaches y 24 below its origin.
    assert clearance.floor(parts_of(model(f"16 0 30 0 {I} block.ldr"))) == 54


def test_part_lowered_towards_the_floor_is_reported_with_its_height():
    high = heights(model(f"16 0 0 0 {I} block.ldr", f"1 0 -50 0 {I} 32316.dat"))
    low = heights(model(f"16 0 0 0 {I} block.ldr", f"1 0 10 0 {I} 32316.dat"))
    assert high == {"32316#1": 64.0}  # beam bottom at y -40, floor at y 24
    assert low == {"32316#1": 4.0}


def test_grounded_parts_are_not_listed():
    assert heights(model(f"16 0 0 0 {I} block.ldr")) == {}


def test_region_takes_the_lowest_point_of_the_geometry_inside_it():
    # A beam turned 30 degrees about X: its bottom face slopes down towards -Z.
    c, s = math.cos(math.radians(30)), math.sin(math.radians(30))
    tilted = f"1 0 0 0 1 0 0 0 {c:.6f} {-s:.6f} 0 {s:.6f} {c:.6f} 32316.dat"
    parts = parts_of(model(f"16 0 200 0 {I} block.ldr", tilted))
    [(_, whole)] = clearance.clearance(parts, clearance.EVERYWHERE)
    [(_, half)] = clearance.clearance(parts, Region((-100, 100), (0, 100)))
    # The lowest corner is the bottom edge at the -Z end; at z 0 the bottom face is at y 10 / cos 30.
    assert whole == pytest.approx(10 * c + 49 * s, abs=0.01)
    assert half == pytest.approx(10 / c, abs=0.01)


def test_part_outside_the_region_or_with_only_its_box_in_it_is_not_listed():
    # The 11 x 7 frame's open centre (x ±50, z ±90) has no geometry.
    text = model(f"16 0 200 0 {I} block.ldr", f"1 0 0 0 {I} 39794.dat", f"1 0 0 300 {I} 32316.dat")
    assert heights(text, Region((-40, 40), (-80, 80))) == {}
    assert set(heights(text, Region((-80, 80), (-80, 80)))) == {"39794#1"}


def test_empty_region_lists_nothing():
    assert heights(model(f"16 0 0 0 {I} block.ldr", f"1 0 -50 0 {I} 32316.dat"), Region((500, 600), (0, 10))) == {}


@pytest.mark.parametrize("matrix", TABLE)
def test_lowest_point_follows_every_table_rotation(matrix):
    # A quarter-turned beam's lowest point is the lowest corner of its own box, turned.
    rows = [float(v) for v in matrix.split()][3:6]
    lo, hi = SHAPES.box("32316.dat")
    expected = -30 + max(sum(r * c for r, c in zip(rows, (x, y, z)))
                         for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2]))
    [(_, y)] = clearance.clearance(parts_of(model(f"16 0 100 0 {I} block.ldr", f"1 0 -30 0 {matrix} 32316.dat")),
                                   Region((-200, 200), (-200, 200)))
    assert y == pytest.approx(expected, abs=0.01)


def test_parts_inside_submodels_are_placed_and_labelled():
    sub = "0 FILE sub.ldr\n1 0 0 0 20 1 0 0 0 1 0 0 0 1 32316.dat\n0 NOFILE\n"
    assert heights(model(f"16 0 0 0 {I} block.ldr", f"16 40 -24 0 {I} sub.ldr", extra=BLOCK + sub)) == {
        "sub.ldr#1/32316#0": 38.0}


def test_between_the_ground_is_inside_the_inner_faces():
    # Blocks at x ±100 span x 60..140; their inner faces are at ±60.
    text = model(f"16 -100 0 0 {I} block.ldr", f"16 100 0 0 {I} block.ldr",
                 f"1 0 -20 0 {I} 32316.dat", f"1 100 -50 0 {I} 32316.dat")
    region = clearance.between_ground(parts_of(text))
    assert region == Region((-60, 60), (-20, 20))
    assert heights(text, region) == {"32316#2": 34.0}


def test_between_needs_ground_on_both_sides():
    with pytest.raises(ValueError, match="both sides"):
        clearance.between_ground(parts_of(model(f"16 100 0 0 {I} block.ldr")))


def test_without_ground_there_is_no_floor():
    assert clearance.floor(parts_of(model(f"1 0 0 0 {I} 32316.dat", extra=""))) is None


def test_ground_at_several_heights_takes_the_lowest_and_tells_the_others():
    parts = parts_of(model(f"16 -100 0 0 {I} block.ldr", f"16 100 -20 0 {I} block.ldr"))
    at = clearance.floor(parts)
    assert at == 24
    assert clearance.ground_heights(parts, at) == {"block.ldr#0": 0, "block.ldr#1": 20}


def test_unknown_parts_are_placed_without_geometry():
    parts = parts_of(model(f"16 0 0 0 {I} block.ldr", f"1 0 -50 0 {I} nosuch.dat"))
    assert [p.label for p in parts if not p.shaped] == ["nosuch#1"]
    assert clearance.clearance(parts, clearance.EVERYWHERE) == []


MODELS = ROOT / "models"


def real(slug):
    return parts_of((MODELS / slug / "model.mpd").read_text(encoding="utf-8"))


def lowest_height(parts, region):
    at = clearance.floor(parts)
    part, y = clearance.clearance(parts, region)[0]
    return part.label, at - y


def test_tank_4_clearance_matches_its_spec():
    parts = real("tank-4")
    assert clearance.floor(parts) == pytest.approx(62.5)  # the bottom of the track links
    # Between the frames (inner faces x ±70, z 30..250) nothing comes below the motors' bottom at y -30 but the
    # road wheel axles' bushes against the frames' inner faces (x ±50..70), no lower than the frames.
    label, h = lowest_height(parts, Region((-50, 50), (30, 250)))
    assert h == pytest.approx(92.5) and "54675" in label
    label, h = lowest_height(parts, Region((-70, 70), (30, 250)))
    assert h == pytest.approx(53.5) and "3713" in label
    # Between the tracks the frames come lowest, at y 10.
    label, h = lowest_height(parts, clearance.between_ground(parts))
    assert h == pytest.approx(52.5) and "39794" in label


def test_tank_1_sprockets_clear_the_floor():
    parts = real("tank-1")
    at = clearance.floor(parts)
    found = {p.label: at - y for p, y in clearance.clearance(parts, clearance.EVERYWHERE)}
    sprockets = [h for label, h in found.items() if label.startswith("57519")]
    assert len(sprockets) == 4 and all(h == pytest.approx(11.93, abs=0.01) for h in sprockets)  # tooth tips
    assert found["54675#6"] == pytest.approx(12.5)  # the motors' bottom, y 50
