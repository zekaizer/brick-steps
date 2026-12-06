"""Tread loops read back from models (lego_creator.tracks through scripts/ldraw_measure.py).

Skipped until `lc fetch-ldraw` has run.
"""

import importlib.util
import math
import sys
from pathlib import Path

import pytest

from lego_creator.tracks import tracks

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ldraw_measure", ROOT / "scripts" / "ldraw_measure.py")
assert spec and spec.loader
measure = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = measure
spec.loader.exec_module(measure)

pytestmark = pytest.mark.skipif(measure.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
WHEEL = "0 0 1 0 1 0 -1 0 0"  # Ry+90: a wheel's axis (local Z) along X
RY180 = "-1 0 0 0 1 0 0 0 -1"
MIRROR = "-1 0 0 0 1 0 0 0 1"


def read(text: str):
    return tracks([(p.levels[-1][0], p) for p in measure.placements(text)])


def model_tracks(slug: str, edit=lambda text: text):
    return read(edit((ROOT / "models" / slug / "model.mpd").read_text(encoding="utf-8")))


def right(found):
    return next(t for t in found if t.centre[0] > 0)


def belt(wheels: list[tuple[float, float, float]], count: int) -> list[str]:
    """Link lines (57518, as the track generators write them) evenly along the convex outline of circles
    (y, z, r) in the plane x = 0, traced by the support point of the circles in each direction."""
    outline = []
    for k in range(7200):
        a = 2 * math.pi * k / 7200
        u = (math.cos(a), math.sin(a))
        y, z, r = max(wheels, key=lambda w: w[0] * u[0] + w[1] * u[1] + w[2])
        p = (y + r * u[0], z + r * u[1])
        if not outline or math.dist(outline[-1], p) > 1e-9:
            outline.append(p)
    lengths = [math.dist(outline[i], outline[(i + 1) % len(outline)]) for i in range(len(outline))]
    total = sum(lengths)
    hinges, i, walked = [], 0, 0.0
    for n in range(count):
        s = n * total / count
        while walked + lengths[i] < s:
            walked, i = walked + lengths[i], i + 1
        t = (s - walked) / lengths[i]
        (y0, z0), (y1, z1) = outline[i], outline[(i + 1) % len(outline)]
        hinges.append((y0 + (y1 - y0) * t, z0 + (z1 - z0) * t))
    lines = []
    for n, (y0, z0) in enumerate(hinges):
        y1, z1 = hinges[(n + 1) % count]
        d = math.hypot(y1 - y0, z1 - z0)
        dy, dz = (y1 - y0) / d, (z1 - z0) / d
        # The outline runs with y down, z forward and angle growing, so (dz, -dy) points out of the loop.
        yy, yz, zy, zz = -dz, dy, -dy, -dz
        x = yy * zz - yz * zy
        lines.append(f"0 0 {y0:.3f} {z0:.3f} {x:.5f} 0 0 0 {yy:.5f} {zy:.5f} 0 {yz:.5f} {zz:.5f} 57518.dat")
    return lines


def track_model(wheels, count, *, placement=f"150 0 0 {I}", parts=(), wheel_part="57519", drop=()):
    """A main model with wheels on X axles at x 150 and a GROUND track submodel placed with `placement`."""
    links = [line for n, line in enumerate(belt(wheels, count)) if n not in drop]
    track = "0 FILE track.ldr\n0 !LC GROUND\n" + "".join(f"1 {line}\n" for line in links) + "0 NOFILE\n"
    names = wheel_part if isinstance(wheel_part, tuple) else (wheel_part,) * len(wheels)
    main = [f"0 150 {y} {z} {WHEEL} {name}.dat" for (y, z, _), name in zip(wheels, names)]
    main += [f"16 {placement} track.ldr", *parts]
    return "0 FILE main.ldr\n" + "".join(f"1 {line}\n" for line in main) + "0 NOFILE\n" + track


# Known answers from the models' specs.

def test_tank1_loop_links_and_slack():
    # models/tank-1/spec.md: "The loop is 864.7 LDU and 29 links of 30 LDU are 870".
    found = model_tracks("tank-1")
    assert len(found) == 2
    for t in found:
        assert t.loop == pytest.approx(864.7, abs=0.05)
        assert t.links == 29 and t.pitch == 30
        assert t.slack == pytest.approx(5.3, abs=0.05)
        assert [w.labels[0].split("#")[0] for w in t.wheels] == ["57519", "57519"]
        assert t.gaps == () and t.intruders == ()


def test_tank4_loop_links_and_slack():
    # models/tank-4/spec.md: "The loop is 1094.4 LDU, so 37 links of 30 leave about 16 LDU of slack".
    found = model_tracks("tank-4")
    assert len(found) == 2
    for t in found:
        assert t.loop == pytest.approx(1094.4, abs=0.05)
        assert t.links == 37
        assert t.slack == pytest.approx(15.6, abs=0.1)
        assert sorted(w.labels[0].split("#")[0] for w in t.wheels) == ["32498", "32498", "57519", "57519"]
        assert all(w.on_loop for w in t.wheels)


def test_tank4_rear_sprocket_and_road_wheel_are_15_apart():
    # models/tank-4/spec.md, last open question: "the rear sprocket against the road wheel ... rims 15.1 LDU apart".
    t = right(model_tracks("tank-4"))
    [clash] = [c for c in t.clashes if {c.a.split("#")[0], c.b.split("#")[0]} == {"57519", "32498"}
               and abs(c.gap) < 20]
    assert clash.gap == pytest.approx(math.hypot(80, 80) - 51 - 47, abs=0.1)


# Mutations of real models.

def test_one_link_less_leaves_negative_slack_and_a_gap():
    def drop_first_link(text):
        start = text.index("0 FILE track.ldr")
        first = text.index("57518.dat\n", start)
        line_start = text.rindex("\n", 0, first) + 1
        return text[:line_start] + text[first + len("57518.dat\n"):]

    t = model_tracks("tank-1", drop_first_link)[0]
    assert t.links == 28
    assert t.slack == pytest.approx(28 * 30 - 864.73, abs=0.05)
    assert len(t.gaps) == 1 and t.gaps[0][2] == pytest.approx(2 * 864.73 / 29, abs=2)  # a chord where the run meets the arc


def test_road_wheel_moved_into_the_sprocket_clashes():
    t = right(model_tracks("tank-4", lambda s: s.replace("1 0 150 0 200 0 0 1 0 1 0 -1 0 0 32498.dat",
                                                         "1 0 150 0 250 0 0 1 0 1 0 -1 0 0 32498.dat")))
    [clash] = [c for c in t.clashes if c.gap < 0]
    assert {clash.a.split("#")[0], clash.b.split("#")[0]} == {"57519", "32498"}
    assert clash.gap == pytest.approx(math.hypot(80, 30) - 51 - 47, abs=0.2)


def test_gear_in_the_tread_band_is_reported():
    # A 12-tooth gear between the frame and the track (axis 30 off the links' middle), reaching the ground run.
    gear = f"1 0 120 30 140 {WHEEL} 32270.dat\n"
    t = right(model_tracks("tank-1", lambda s: s.replace("0 STEP\n0 NOFILE\n0 FILE turret.ldr",
                                                         gear + "0 STEP\n0 NOFILE\n0 FILE turret.ldr")))
    assert [i.label.split("#")[0] for i in t.intruders] == ["32270"]
    assert all(w.labels[0].split("#")[0] == "57519" for w in t.wheels)


# Hardening.

TWO = [(0, 0, 48.5), (0, 280, 48.5)]


def test_track_turned_or_mirrored_for_the_other_side_reads_the_same():
    plain = read(track_model(TWO, 29))[0]
    for placement in (f"150 0 280 {RY180}", f"150 0 0 {MIRROR}"):
        text = track_model(TWO, 29, placement=placement)
        [t] = read(text)
        assert t.loop == pytest.approx(plain.loop, abs=0.01) and t.links == 29
        assert len(t.wheels) == 2 and t.gaps == () and t.intruders == ()


def test_links_that_do_not_close_a_loop_leave_a_gap():
    [t] = read(track_model(TWO, 29, drop=range(3, 8)))
    assert t.links == 24
    [(a, b, gap)] = t.gaps
    assert gap == pytest.approx(6 * 864.73 / 29, abs=2)


@pytest.mark.parametrize("centres", [
    [(0, 0), (0, 280), (-120, 140)],
    [(-120, -60), (-80, 280), (0, 220), (0, 0)],
])
def test_loop_around_three_and_four_wheels(centres):
    # Equal radii: the loop is the outline of the centres plus one full circle.
    expected = sum(math.dist(centres[i - 1], centres[i]) for i in range(len(centres))) + 2 * math.pi * 48.5
    [t] = read(track_model([(y, z, 48.5) for y, z in centres], round(expected / 30)))
    assert len(t.wheels) == len(centres) and all(w.on_loop for w in t.wheels)
    assert t.loop == pytest.approx(expected, abs=0.05)


def test_loop_around_wheels_of_different_radii():
    # A sprocket (wrap 48.5) and a wedge belt wheel 4185a (rim 30) with the links at 38 around it.
    r1, r2, d = 48.5, 38.0, 200.0
    theta = math.asin((r1 - r2) / d)
    expected = 2 * math.sqrt(d * d - (r1 - r2) ** 2) + r1 * (math.pi + 2 * theta) + r2 * (math.pi - 2 * theta)
    [t] = read(track_model([(0, 0, r1), (0, d, r2)], 22, wheel_part=("57519", "4185a")))
    small = next(w for w in t.wheels if w.labels[0].startswith("4185a"))
    assert small.wrap_from == "links" and small.wrap == pytest.approx(r2, abs=0.01)
    assert t.loop == pytest.approx(expected, abs=0.05)


def test_model_without_links_has_no_track():
    assert read("0 FILE main.ldr\n1 0 0 0 0 1 0 0 0 1 0 0 0 1 57519.dat\n0 NOFILE\n") == []
