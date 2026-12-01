"""Cable reach from hub ports to devices (lego_creator.cable_reach through scripts/ldraw_measure.py).

Skipped until `lc fetch-ldraw` has run.
"""

import importlib.util
import math
import sys
from pathlib import Path

import pytest

from lego_creator.cable_reach import cable_reach

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ldraw_measure", ROOT / "scripts" / "ldraw_measure.py")
assert spec and spec.loader
measure = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = measure
spec.loader.exec_module(measure)

pytestmark = pytest.mark.skipif(measure.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
HUB = f"1 14 0 0 0 {I} 45601c01.dat"
CABLE = 250 * 2.5  # LDU


def read(text: str):
    return cable_reach(text, [(p.levels[-1][0], p) for p in measure.placements(text)])


def motor_at(x: float) -> str:
    # 54675's cable leaves at (0, 14, 150), so this puts the exit at (x, -68, 40), level with ports A and B.
    return f"1 0 {x} -82 -110 {I} 54675.dat"


def mpd(*files: tuple[str, list[str]]) -> str:
    return "".join(f"0 FILE {name}\n" + "".join(f"{line}\n" for line in lines) + "0 NOFILE\n" for name, lines in files)


def test_cable_straight_out_of_the_port():
    [r] = read(mpd(("main.ldr", ["0 !LC PORT B 54675 drive", HUB, motor_at(200)]))).reaches
    assert (r.port, r.kind, r.device) == ("B", "large_motor", "54675#1")
    assert r.exit_known and r.straight == pytest.approx(130) and r.path == pytest.approx(130)
    assert r.length == CABLE and r.margin == pytest.approx(CABLE - 130)


def test_device_moved_away_needs_that_much_more_cable():
    near, far = (read(mpd(("main.ldr", ["0 !LC PORT B 54675 drive", HUB, motor_at(x)]))).reaches[0]
                 for x in (200, 400))
    assert far.path - near.path == pytest.approx(200)
    assert near.margin - far.margin == pytest.approx(200)


def test_cable_to_the_far_side_goes_around_the_hub():
    # Port A is on -X at (-70, -68, 40): up 12 to the top edge, 140 across the top, then down to the exit.
    [r] = read(mpd(("main.ldr", ["0 !LC PORT A 54675 drive", HUB, motor_at(200)]))).reaches
    assert r.straight == pytest.approx(270)
    assert r.path == pytest.approx(12 + 140 + math.hypot(130, 12), abs=0.01)


def test_tank1_motors_reach_ports_a_and_b():
    cables = read((ROOT / "models" / "tank-1" / "model.mpd").read_text(encoding="utf-8"))
    assert cables.hub == "45601c01#52"
    assert [(r.port, r.kind, r.length) for r in cables.reaches] == [("A", "large_motor", CABLE),
                                                                    ("B", "large_motor", CABLE)]
    assert all(r.straight <= r.path < r.length for r in cables.reaches)


def test_tank1_motor_moved_back_needs_more_cable():
    text = (ROOT / "models" / "tank-1" / "model.mpd").read_text(encoding="utf-8")
    moved = text.replace("1 322 40 0 0 0 -1 0 1 0 0 0 0 1 54675.dat", "1 322 40 0 400 0 -1 0 1 0 0 0 0 1 54675.dat")
    before, after = read(text).reaches[1], read(moved).reaches[1]
    # Rz-90 turns the exit (0, 14, 150) to (-14, 0, 150): (26, 0, 550). Port B on the hub at (0, -110, 160).
    assert after.straight == pytest.approx(math.dist((26, 0, 550), (70, -178, 200)))
    assert after.path >= after.straight and after.path > before.path + 150
    assert after.margin == pytest.approx(before.margin - (after.path - before.path))


# Hardening.

def test_device_in_a_nested_submodel():
    files = (("main.ldr", [HUB, f"1 16 100 0 0 {I} body.ldr"]),
             ("body.ldr", [f"1 16 100 0 0 {I} mount.ldr"]),
             ("mount.ldr", ["0 !LC PORT B 54675 drive", motor_at(0)]))
    [r] = read(mpd(*files)).reaches
    assert r.device == "body.ldr#1/mount.ldr#0/54675#0"
    assert r.straight == pytest.approx(130) and r.path == pytest.approx(130)


def test_model_without_ports():
    cables = read(mpd(("main.ldr", [HUB, motor_at(200)])))
    assert cables.hub == "45601c01#0" and cables.reaches == ()


def test_unknown_device_kind_has_unknown_length():
    [r] = read(mpd(("main.ldr", ["0 !LC PORT C 3001 lamp", HUB, f"1 4 0 -200 0 {I} 3001.dat"]))).reaches
    assert r.kind is None and r.length is None and r.margin is None
    assert not r.exit_known and r.path is not None


def test_board_cable_length_is_unknown():
    [r] = read(mpd(("main.ldr", ["0 !LC PORT D lms-esp32v2 remote", HUB, f"1 16 200 -68 0 {I} lms-esp32v2.dat"]))).reaches
    assert r.kind == "lms_esp32" and r.length is None and r.margin is None
    assert r.straight == pytest.approx(130) and r.path == pytest.approx(130)


def test_port_without_its_device():
    [r] = read(mpd(("main.ldr", ["0 !LC PORT A 54675 drive", HUB]))).reaches
    assert r.device is None and r.path is None


def test_device_that_turns_away_from_the_hub():
    files = (("main.ldr", [HUB, f"1 16 0 0 0 {I} turret.ldr"]),
             ("turret.ldr", ["0 !LC TURN 0 -1 0 0 0 0 0 360 turret", "0 !LC PORT B 54675 aim", motor_at(200)]))
    [r] = read(mpd(*files)).reaches
    assert r.turns == ("turret.ldr",)


def test_model_without_a_hub():
    cables = read(mpd(("main.ldr", ["0 !LC PORT B 54675 drive", motor_at(200)])))
    assert cables.hub is None
    [r] = cables.reaches
    assert r.device == "54675#0" and r.path is None and r.length == CABLE
