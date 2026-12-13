"""Room in front of the hub's buttons and sockets, from real part geometry. Skipped until `lc fetch-ldraw` has run."""

from pathlib import Path

import pytest

from lego_creator import clearance
from lego_creator.geometry import Shapes
from lego_creator.ldraw import parse
from lego_creator.ports import parse_ports

ROOT = Path(__file__).resolve().parents[1]
SHAPES = Shapes((ROOT / "ldraw", ROOT / "custom"))

pytestmark = pytest.mark.skipif(SHAPES.find("3001.dat") is None, reason="LDraw library not fetched")

I = "1 0 0 0 1 0 0 0 1"
HUB = f"1 14 0 0 0 {I} 45601c01.dat"  # bottom centre origin, top face at y -80
TABLE = ["1 0 0 0 1 0 0 0 1", "0 0 1 0 1 0 -1 0 0", "0 0 -1 0 1 0 1 0 0", "-1 0 0 0 1 0 0 0 -1",
         "1 0 0 0 0 -1 0 1 0", "1 0 0 0 0 1 0 -1 0", "1 0 0 0 -1 0 0 0 -1", "0 -1 0 1 0 0 0 0 1",
         "0 1 0 -1 0 0 0 0 1", "0 1 0 0 0 -1 -1 0 0", "0 0 1 1 0 0 0 1 0", "0 1 0 0 0 1 1 0 0",
         "0 -1 0 0 0 -1 1 0 0", "0 0 -1 -1 0 0 0 1 0"]


def report(*lines, ports=""):
    doc = parse(f"0 FILE main.ldr\n{ports}" + "".join(f"{line}\n" for line in lines))
    used = {a.port for a in parse_ports(doc)[0]}
    return {(r.hub, r.feature.name): r for r in clearance.access(clearance.placed(doc, SHAPES), used)}


def beam_over_bluetooth(height, matrix=I, hub=HUB, at=(40, 80)):
    """A 5L beam lying along Z with its bottom `height` above the hub's top, over the Bluetooth button
    (40, 80) and between two of its holes."""
    return report(hub, f"1 0 {at[0]} {-80 - height - 10} {at[1] + 10} {matrix} 32316.dat")


def test_the_table_has_the_buttons_usb_and_six_sockets():
    names = [f.name for f in clearance.ACCESS]
    assert names[:5] == ["centre button", "left button", "right button", "Bluetooth button", "USB port"]
    assert sorted(f.port for f in clearance.ACCESS if f.port) == list("ABCDEF")


def test_a_beam_over_a_button_blocks_it_by_how_deep_it_reaches_in():
    # The button's room reaches 40 LDU above the top face.
    r = beam_over_bluetooth(30)[("45601c01#0", "Bluetooth button")]
    [(label, depth)] = r.blocked
    assert label == "32316#1" and depth == pytest.approx(10, abs=0.01)


def test_a_beam_above_the_room_leaves_the_button_clear_and_is_the_nearest():
    r = beam_over_bluetooth(50)[("45601c01#0", "Bluetooth button")]
    assert r.blocked == []
    [(label, gap)] = r.near
    assert label == "32316#1" and gap == pytest.approx(10, abs=0.01)


def test_nothing_near_a_feature_has_no_nearest():
    r = report(HUB)[("45601c01#0", "centre button")]
    assert r.blocked == [] and r.near == []


def test_an_upside_down_hub_has_its_buttons_underneath():
    # Turned half about X the top face is at y 80 and the Bluetooth button at (40, 80, -80); room reaches down.
    hub = "1 14 0 0 0 1 0 0 0 -1 0 0 0 -1 45601c01.dat"
    r = report(hub, f"1 0 40 {80 + 30 + 10} -90 {I} 32316.dat")[("45601c01#0", "Bluetooth button")]
    [(label, depth)] = r.blocked
    assert label == "32316#1" and depth == pytest.approx(10, abs=0.01)
    assert report(hub, f"1 0 40 {-80 - 30 - 10} 90 {I} 32316.dat")[("45601c01#0", "Bluetooth button")].blocked == []


@pytest.mark.parametrize("matrix", TABLE)
def test_a_part_turned_by_any_table_matrix_is_measured_by_its_geometry(matrix):
    # Centre the beam's turned box over the Bluetooth button with its bottom some height above the top face.
    m = [float(v) for v in matrix.split()]
    rows = [m[0:3], m[3:6], m[6:9]]
    lo, hi = SHAPES.box("32316.dat")
    corners = [[sum(r * c for r, c in zip(row, (x, y, z))) for row in rows]
               for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    box_lo, box_hi = [min(c[i] for c in corners) for i in range(3)], [max(c[i] for c in corners) for i in range(3)]

    def bluetooth(height):
        at = (40 - (box_lo[0] + box_hi[0]) / 2, -80 - height - box_hi[1], 80 - (box_lo[2] + box_hi[2]) / 2)
        return report(HUB, f"1 0 {at[0]} {at[1]} {at[2]} {matrix} 32316.dat")[("45601c01#0", "Bluetooth button")]

    assert [label for label, _ in bluetooth(30).blocked] == ["32316#1"]
    [(_, gap)] = bluetooth(50).near
    assert gap == pytest.approx(10, abs=0.01)


def test_a_hub_turned_and_moved_carries_its_features():
    # Turned a quarter about Y (Ry+90: local Z goes to +X) and moved: the button at local (40, 80) is at x 80, z -40.
    hub = "1 14 200 -24 100 0 0 1 0 1 0 -1 0 0 45601c01.dat"
    beam = f"1 0 {200 + 80 + 10} {-24 - 80 - 30 - 10} {100 - 40} 0 0 1 0 1 0 -1 0 0 32316.dat"
    [(_, depth)] = report(hub, beam)[("45601c01#0", "Bluetooth button")].blocked
    assert depth == pytest.approx(10, abs=0.01)


def test_only_the_sockets_of_used_ports_are_checked():
    # A beam standing against port A's socket (-70, -68, 40), 20 LDU out from the side.
    wall = "1 0 -100 -68 40 0 -1 0 1 0 0 0 0 1 32316.dat"
    found = report(HUB, wall, "1 16 0 0 400 1 0 0 0 1 0 0 0 1 54675c01.dat", ports="0 !LC PORT A 54675c01 drive\n")
    assert [label for label, _ in found[("45601c01#0", "port A")].blocked] == ["32316#1"]
    assert not any(name.startswith("port ") and name != "port A" for _, name in found)


def test_a_part_behind_the_usb_port_blocks_it():
    found = report(HUB, "1 0 0 -70 135 0 -1 0 1 0 0 0 0 1 32316.dat")
    assert [label for label, _ in found[("45601c01#0", "USB port")].blocked] == ["32316#1"]


def test_unknown_parts_are_not_checked_and_do_not_stop_the_check():
    r = report(HUB, f"1 0 40 -100 80 {I} nosuch.dat")[("45601c01#0", "Bluetooth button")]
    assert r.blocked == [] and r.near == []


def test_a_model_without_a_hub_has_nothing_to_check():
    assert report(f"1 0 0 0 0 {I} 32316.dat") == {}


def test_plane_1_buttons():
    doc = parse((ROOT / "models" / "plane-1" / "model.mpd").read_text(encoding="utf-8"))
    found = {r.feature.name: r for r in clearance.access(clearance.placed(doc, SHAPES), set())}
    buttons = [found[name] for name in ("centre button", "left button", "right button", "Bluetooth button")]
    assert all(r.blocked == [] for r in buttons)
    # The canopy stops 10 LDU in front of the hub's front face (z -110); the centre button's ring reaches to
    # z -99.2, 10.8 behind that face.
    label, gap = found["centre button"].near[0]
    assert label.startswith("cockpit.ldr") and gap == pytest.approx(10 + 10.8, abs=0.1)
    # The right fan intake's tyre starts at z 121, 11 behind the hub's rear face (z 110), which is 17.5 behind the
    # Bluetooth button's ring (z 92.5). The spec's "12 above the rear edge, 5 behind the button" is not the drawing.
    near = {label.split("#")[0]: gap for label, gap in found["Bluetooth button"].near}
    assert near["fan.ldr"] == pytest.approx(11 + 17.5, abs=0.1)
