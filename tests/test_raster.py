"""Faces sampled along parallel lines (lego_creator.raster)."""

import re
from pathlib import Path

import numpy as np
import pytest

from lego_creator import raster

ROOT = Path(__file__).resolve().parents[1]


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
