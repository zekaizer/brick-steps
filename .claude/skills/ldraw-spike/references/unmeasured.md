# Assumed, not measured

Values the tools and tables take on trust: nobody has measured them on real parts. A model's open question that
depends on one names it here instead of restating it, and one measurement answers it for every model.

When one is measured: write the value, the date and how it was measured in its row, change the constant or table
it names in the same change, and run `uv run pytest` and `uv run lc check` on every model, since a threshold or a
loop length may move.

1 LDU is 0.4 mm.

| unknown | taken as | used by | how to measure |
|---|---|---|---|
| Play c of an axle or a pin without friction ridges in a round hole | a symbol: `play` reports multiples of c. A lever of 2.5 c is a finding and every other joint keeps 0.1 c (`structure.py` `LEVER`, `SNUG`), both fitted on four rejected drawings (ADR 0008) | `lc check --only play`; every `play/lever` finding accepted as an open question | Put a long axle through one hole of a beam held flat and nothing else. `play` reads 1 + 2 x arm / 20 for a point `arm` LDU beyond the beam's face, so half the side-to-side travel of the axle there, divided by that reading, is c. Then build one rejected and one accepted wheel mount (`tests/test_structure.py`) and note which rocks too much |
| Tread link pitch (57518, 88323) | 30 LDU, 12 mm (`tracks.py` `TREAD_PITCH`) | `lc check --only tracks` (loop, slack), `scripts/gen_tank_*track.py`, every track's link count | Join ten links, pull them straight, measure hinge to hinge over all ten and divide by ten |
| Hinge circle of the links around a sprocket 57519 | radius 48.5 LDU, ten links around (`tracks.py`) | the same | Wrap links around a sprocket and count the links of a full turn |
| How the links ride on the 36-tooth gear 32498 | as on the sprocket, radius 48.5 (`tracks.py`, `gen_tank_rhombus_track.py`) | tank 4's idlers and road wheels | Run a track over the gear: do the links seat on its teeth, and at what radius |
| Depth of a hole drawn open at one end only (a face ring and no far end) | one module, 20 LDU (`placement.py` `MODULE`); `holes` prints "depth 20 assumed" | `ldraw_measure.py holes` and `place` only; `lc check` does not read it | Push a pin in and measure what stays outside. The LDCad Shadow Library gives 8 LDU for the tread link 57518's two pin holes and 10 for the four of the toggle joint 87408, the only two such parts it differs on (compared 2026-12-10) |
| Whether the large motor's through holes are open between their two 18 LDU bores | two joints per line, one from each face (`spike-parts.md`, Hub devices) | pins and axles placed through a motor | Push a 3L pin or an axle through from one side |
| Depth of the medium motor's output hole, and of both motors' holes in the back face | 20 LDU, then a wall. Measured on the large motor's output on 2026-12-13: an axle goes in one bush's length (20 LDU). The part files agree: the subfile of both motors (`s/u9363s01.dat`) narrows each end's axle hole to radius 3.5 at 20 | `lc check --only joints` (`blocked-hole`); plane 1's gun motor axle (medium, output) and excavator 1's swing axle (medium, back face, 18 deep) | Push an axle into the medium motor's output and into the back face of both motors, and measure how deep it goes |
| Whether a 2L pin end (20 LDU) seats in the 18 LDU deep side holes of the connector block 39793 | it does (`spike-parts.md`) | tank 5's idler bearing beams | Push a pin in and check that the block sits flush and holds |
| Length of the LMS-ESP32's LPUP cable | unknown (`cable_reach.py` `CABLE_MM`): `cables` reports `length-unknown` and the reach it needs | every model with the board | Measure the cable between its plugs |
| Room a fingertip and a plug need at the hub | 40 LDU above a button, 50 LDU out of a socket; plug sizes around the measured openings (`clearance.py` `FINGER`, `PLUG`, `ACCESS`) | `lc check --only access` | Measure a plug with its cable bent away, and the height of a fingertip pressing a button beside a wall |
| Weights | a rough table in grams; other parts by their box, beams by their holes (`balance.py` `GRAMS`) | `lc check --only balance,balance-motion` | Weigh the hub with its battery, each motor and a handful of beams on a kitchen scale |
| Size of the LMS-ESP32's components, and the grip of a bush on the 16 LDU axle stub of its mount | boxes from photos, ±3 mm; the grip is not checked (`spike-parts.md`) | `overlap` and `access` around the board; `templates/lms-esp32v2-mount.mpd` | Measure the board's tallest parts; build the mount and pull on the board |
| Which way the SPIKE App's "clockwise" turns each motor as mounted | not known until a real motor runs | missions that name a direction | Run a one-block program on the built model and watch the output |
