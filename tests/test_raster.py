"""Faces sampled along parallel lines (lego_creator.raster)."""

import re
from pathlib import Path

import numpy as np
import pytest

from lego_creator import raster
from lego_creator.assembly import placements
from lego_creator.geometry import Shapes

ROOT = Path(__file__).resolve().parents[1]
SHAPES = Shapes((ROOT / "ldraw", ROOT / "custom"))
needs_ldraw = pytest.mark.skipif(SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
UP = "0 -1 0 1 0 0 0 0 1"  # a pin's or axle's local X along Y


def test_a_face_is_crossed_once_by_every_line_over_it_at_its_own_depth():
    # A 10 x 10 square across X, drawn as two triangles on the plane x = 5 + y, seen along +X and along -X.
    a, b, c, d = (5, 0, 0), (15, 10, 0), (15, 10, 10), (5, 0, 10)
    faces = np.array([(a, b, c), (a, c, d)], dtype=float)
    ahead, back = raster.crossings(faces, (1, 0, 0), 0.5), raster.crossings(faces, (-1, 0, 0), 0.5)
    assert len(ahead.depth) == pytest.approx(400, abs=20) and len(np.unique(ahead.line, axis=0)) == len(ahead.depth)
    assert 5 <= ahead.depth.min() < 5.5 and 14.5 < ahead.depth.max() <= 15
    assert -15 <= back.depth.min() < -14.5 and -5.5 < back.depth.max() <= -5
    assert set(ahead.face) == {0, 1}


def test_a_face_along_the_lines_is_not_crossed():
    wall = np.array([((0, 0, 0), (10, 0, 0), (10, 10, 0))], dtype=float)
    assert len(raster.crossings(wall, (1, 0, 0), 0.5).depth) == 0
    assert len(raster.crossings(wall, (0, 0, 1), 0.5).depth) > 0


def test_the_3d_views_direction_is_the_one_viewer3d_opens_with():
    script = (ROOT / "src" / "lego_creator" / "site_assets" / "viewer3d.js").read_text(encoding="utf-8")
    x, y, z = map(float, re.search(r"VIEW_DIR = new THREE\.Vector3\(([^)]*)\)", script).group(1).split(","))
    assert raster.VIEWER_VIEW == (x, -y, -z)  # three.js turns the model half round X


def swept(lines, axis, sign, moving=1):
    """What is in the way of the first `moving` lines: (label, travel, area)."""
    ps = placements("0 FILE main.ldr\n" + "".join(f"1 {line}\n" for line in lines) + "0 NOFILE\n", SHAPES)
    return [(c.label, round(c.travel), c.area) for c in raster.sweep(ps[:moving], ps[moving:], axis, sign)]


def met(*args, **kwargs):
    return [(label, travel) for label, travel, _ in swept(*args, **kwargs)]


def beam(x, y=0):
    """A 3L beam: x -9..9, y -10..10, z -29..29, three holes along Y."""
    return f"4 {x} {y} 0 {I} 32523.dat"


@needs_ldraw
def test_a_part_goes_as_far_as_the_first_face_ahead_of_it():
    assert met([beam(0), beam(100), beam(60)], 0, 1) == [("32523#2", 42), ("32523#1", 82)]  # 60 less half of each
    assert met([beam(0), beam(100), beam(60)], 0, -1) == []  # both are behind it
    assert met([beam(0), beam(60, y=21)], 0, 1) == []  # passes under it
    brick = [f"4 0 0 {z} {I} 3001.dat" for z in (0, 100)]  # 80 x 24 from the front, 40 deep
    assert swept(brick, 2, 1) == [("3001#1", 60, pytest.approx(80 * 24, rel=0.05))]


@needs_ldraw
def test_a_face_already_touched_stops_a_part_that_moves_into_it_only():
    assert met([beam(0), beam(0, y=-20)], 1, -1) == [("32523#1", 0)]
    assert met([beam(0), beam(0, y=-20)], 1, 1) == []


@needs_ldraw
def test_an_axle_leaves_its_own_hole_until_something_closes_the_line():
    axle = f"0 0 0 0 {UP} 3705.dat"  # y -40..40
    assert met([axle, beam(0)], 1, 1) == [] and met([axle, beam(0)], 1, -1) == []
    assert met([axle, beam(0), f"4 0 80 0 {I} 3001.dat"], 1, 1) == [("3001#2", 40)]
    assert met([beam(0), axle], 0, 1) == [("3705#1", 0)]  # across the axle the hole's wall meets it


@needs_ldraw
def test_parts_that_move_together_are_not_in_each_others_way():
    assert met([beam(0), beam(20), beam(60)], 0, 1, moving=2) == [("32523#2", 22)]
