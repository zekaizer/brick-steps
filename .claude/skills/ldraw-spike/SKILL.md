---
name: ldraw-spike
description: LDraw geometry and SPIKE Prime part reference for this repo. Use whenever writing, editing or reviewing a models/*/model.mpd (type 1 placement lines, rotation matrices, submodels, STEP), choosing part ids for a 45678/45681 build, placing Technic beams, pins, axles or gears, declaring hub ports with `0 !LC PORT`, or adding rows to inventory/id-map.csv.
---

# LDraw for SPIKE Prime builds

Every number below was measured from the official library in `ldraw/` (fetched 2026-11-21) or computed and checked by script. Anything not listed here is unknown: measure it from `ldraw/parts` before using it, never guess.

## Ground rules

- `models/<slug>/model.mpd` is the source of truth. After every edit run `uv run lc validate <slug>`, the quick gate; the model is done only when `uv run lc check <slug>` exits 0 (CLAUDE.md).
- Never reference an alias file (title `~Moved to ...`). The validator rejects it and names the target.
- Electronics use the cabled shortcuts so the BOM matches the kit: `45601c01` (hub, includes battery), `54675c01`, `54696p01c01`, `37308c01`, `37316c01`, `37312c01`. Details in [references/spike-parts.md](references/spike-parts.md).
- Parts must be in the kits listed in `model.yaml`. `uv run lc bom <slug>` shows what the model uses.
- A new row in `inventory/id-map.csv` needs the LDraw title (`head -1 ldraw/parts/<id>.dat`) and the Rebrickable name (`inventory/<kit>.csv`) to describe the same part. Mark anything inferred from names alone in the `note` column.

## Units and axes

- 1 LDU = 0.4 mm. Stud pitch and Technic hole pitch are 20, brick height is 24, plate height is 8.
- **-Y is up.** Stacking a brick on top of another subtracts 24 from y.
- Type 1 line: `1 <color> x y z a b c d e f g h i <file>`. A local point (u,v,w) lands at `x + a·u + b·v + c·w`, `y + d·u + e·v + f·w`, `z + g·u + h·v + i·w`. Read each column of the matrix as "where this local axis points".
- Color `16` inherits the parent's color. Use it for submodel contents and electronics.

## Placing a part: computed, never by hand

Every type 1 line that joins a part to another is printed by `scripts/ldraw_measure.py place` (or by a generator script for repetitive geometry such as tread loops). Do not work out a position or a matrix by reasoning: name the connection and let the command compute it.

```bash
uv run python scripts/ldraw_measure.py holes 54675           # numbered joints: holes, or the shaft of a pin or axle
uv run python scripts/ldraw_measure.py place tank-1 54675 --hole 31 --to 32524#0:0 --flush - --color 322
uv run python scripts/ldraw_measure.py place tank-1 54675 --hole 31 --to 32524#0:0 --flush - --rot Rz-90 --color 322
uv run python scripts/ldraw_measure.py place plane-1 61332 --at 60 20 -20 --axis Y --rot Rz+90
```

- A joint is one hole (its hole primitives from `lego_creator.geometry` on one line merged, `npeghol` left out) or the shaft of a pin or axle along its local X. `holes PART` lists them with index, kind (pin or axle), centre, axis and span. A one-sided hole (`connhol3`, the large motor's) is as deep as its bore and says where it is open; a hole drawn as a bare face ring is assumed 20 deep and says so. An angle connector's sockets (drawn with `axl2hol2`..`9`) are axle holes 19 deep and are listed as open at both ends, though the inner end is closed. An axle moulded onto a part (22961, 6553, the rod of 32005) is neither a hole nor a shaft: nothing joins to it. The centre of a hole open at one end, the reference for `--along`, is half a module in from the opening, so a joint centred on it seats flush at the face. `line SLUG X Y Z AXIS` lists the same joints as `LABEL:J`, ready for `--to`.
- `--to LABEL:J` names joint J of a placed part, labelled as the other reports label it (`54675#7`, `turret.ldr#55/32524#0`; the number counts type 1 lines in its submodel, and an unknown label lists the labels that part has in the model). A pin or axle has one joint, so `:J` may be left out, and so may `--hole`. The line comes out in the coordinates of the submodel the target sits in; write it into that submodel. `--at X Y Z --axis A [--in SUB]` targets a point instead.
- Along the line: `--along D` puts the joint's centre D past the target's centre (default 0), `--face +|-` puts it on the target's high or low end (a pin half in a frame), `--flush +|-` puts the joint's span right after the target's on that side (a beam or a bush against a face). Signs follow the submodel's axis.
- Without `--rot` it lists every rotation of the tables below that lays the joint on the target's axis, with its line, the rotations it skipped and why, and what is already on that line in the model. Pick by what else the part must meet (its other holes, which way its body points), then print the one line with `--rot NAME`.
- It warns on stderr when a position comes out off the 10 LDU grid along the joint's axis. A half bush or a part with a half-module origin sits there on purpose; anything else points at a wrong joint or offset.
- It refuses, with the reason: a joint index that does not exist, a pin into an axle hole, two shafts end to end, a rotation that does not line the axes up, a flush end that is only assumed, a target not along an axis of its frame, and a label that names a submodel instead of a part. An axle in a round hole, an axle pin (only its axle end fits an axle hole) and two coaxial holes of different kinds are allowed with a note.
- It does not know studs, gear meshing (use the gear table, then `place` each gear on its axle), turns outside the tables, which end of an axle pin goes where, or parts that collide elsewhere: check every result with the `verify-model` skill.

## Rotation table

These are the only turns `place` uses (`ROTATIONS` in `src/lego_creator/placement.py`; `tests/test_place.py` fails when the two disagree). A turn missing here goes into both in the same change. Every entry has determinant 1. `lc validate` rejects any other kind of matrix with `bad-matrix`, whether it is mirrored (det -1), scaled or sheared, or singular.

| name | a b c d e f g h i | local X → | local Y → | local Z → |
|---|---|---|---|---|
| identity | `1 0 0 0 1 0 0 0 1` | +X | +Y (down) | +Z |
| Ry+90 | `0 0 1 0 1 0 -1 0 0` | -Z | +Y (down) | +X |
| Ry-90 | `0 0 -1 0 1 0 1 0 0` | +Z | +Y (down) | -X |
| Ry180 | `-1 0 0 0 1 0 0 0 -1` | -X | +Y (down) | -Z |
| Rx+90 | `1 0 0 0 0 -1 0 1 0` | +X | +Z | -Y (up) |
| Rx-90 | `1 0 0 0 0 1 0 -1 0` | +X | -Z | +Y (down) |
| Rx180 | `1 0 0 0 -1 0 0 0 -1` | +X | -Y (up) | -Z |
| Rz+90 | `0 -1 0 1 0 0 0 0 1` | +Y (down) | -X | +Z |
| Rz-90 | `0 1 0 -1 0 0 0 0 1` | -Y (up) | +X | +Z |

Parts turned onto a side as well as around, or sloped, need two turns at once. These were checked by script (determinant 1, axes as listed) and placed in plane-1, the last in tank-5:

| name | a b c d e f g h i | local X → | local Y → | local Z → | use |
|---|---|---|---|---|---|
| upright beam | `0 1 0 0 0 -1 -1 0 0` | -Z | +X | -Y (up) | a beam standing up, holes along X (32523 in plane-1's gun mount) |
| beam along X, holes along Z | `0 0 1 1 0 0 0 1 0` | +Y (down) | +Z | +X | a beam lying across the model with holes front to back (wing spars 41239, 32278) |
| beam along X, holes along Z, turned over | `0 0 -1 1 0 0 0 -1 0` | +Y (down) | -Z | -X | the same line of holes from behind, for a part whose two faces differ: the rear cross blocks 6536 under tank-2's turret |
| upside down, a quarter turn | `0 0 1 0 -1 0 1 0 0` | +Z | -Y (up) | +X | a turntable half lying upside down with its side holes along Z (18939 in excavator-1), cross blocks 42003 on guides along Z (tank-5) |
| frame on edge | `0 1 0 0 0 1 1 0 0` | +Z | +X | +Y (down) | a frame or Technic plate (64179, 14720, 15458) standing as a side wall: thickness along X, local Z vertical |
| T or L beam on edge | `0 -1 0 0 0 -1 1 0 0` | +Z | -X | -Y (up) | 60484 or 32526 in the side (YZ) plane, holes along X, local Z arm pointing up |
| curved panel as a leading edge | `0 0 -1 -1 0 0 0 1 0` | -Y (up) | +Z | -X | 11954 lengthwise along X, rounded edge forward and down (plane-1's wings) |
| beam 4 down 3 back | `0 -1 0 0.6 0 0.8 -0.8 0 0.6` | (0, 0.6, -0.8) | -X | (0, 0.8, 0.6): 4 down, 3 back | a diagonal brace in the side (YZ) plane, holes along X. A beam's holes 5 apart land 80 down and 60 back of each other, both on the 20 LDU grid (a 3-4-5 triangle); its other holes fall between grid points. Tank 5's horn braces |
| beam 3 down 4 forward | `0 -1 0 -0.8 0 0.6 -0.6 0 -0.8` | (0, -0.8, -0.6) | -X | (0, 0.6, -0.8): 3 down, 4 forward | a beam sloping forward and down in the side (YZ) plane, holes along X, square to `beam 4 down 3 back`. Excavator 1's arm, which hangs straight down when its boom is lowered 53.13° |
| L beam down, arm forward | `0 -1 0 0 0 1 -1 0 0` | -Z | -X | +Y (down) | 32526 or 60484 in the side (YZ) plane, holes along X: the long arm (local Z) hangs down to the corner, the short arm (local X) points forward. Tank 5's outer rail mount on the drive axle |

## Part frames (measured bounding boxes)

| part | origin and axes |
|---|---|
| brick 3001 (2x4) | top center. Body spans y 0..24 and studs reach y -4. Long side on X |
| plate 3020 (2x4) | top center. Body spans y 0..8 |
| Technic beam 1xN thick (32523 3L, 32316 5L, 32524 7L, 40490 9L, 32525 11L, 41239 13L, 32278 15L) | center. Length along **Z**, hole axis along **Y** (vertical), 18 wide (X) by 20 deep (Y). Hole i (0-based) sits at z = (i − (N−1)/2)·20. Use Rz+90 for holes along X, Ry+90 for a beam along X with vertical holes |
| axle N (3705 = 4L) | center. Along **X**, length N·20 |
| pin 61332 / plain pin 3673 / axle pin 3749 / long pin 6558 / long axle pin 11214 | center. Along **X**, length 40 / 40 / 40 / 60 / 60. The long axle pin 11214 has a 2L friction pin towards local -X (x -30..10), which goes through two beams, and a 1L axle end towards +X (x 10..30). The kit's 2L friction pin is 61332, not 2780. The axle pin's pin end is towards local -X, its axle end towards +X (`joints` reports the other way round as pin-in-axle-hole) |
| bush 3713 / half bush 32123b | center. Axis along **Z**, 20 / 10 long |
| smooth axle connector 59443 | center. Axis along **Z**, 40 long (2L), 18 across, with a wall in the middle: an axle goes 20 deep into each end and never through, so on an axle end it reaches 20 past the end. `holes` and `place` show it as one hole 40 long. To fill a length that an axle runs through, use bushes 3713 |
| cross blocks for a slide: 42003, 6536, 48989 | 42003 (1 x 3): an axle hole along X at local y -20 and pin holes along Z at y 0 and 20, so it rides on two guide axles and is fixed to a beam by an axle pin. 6536 (1 x 2): an axle hole along X at y 0 and a pin hole along Z at y 20, one guide axle. 48989 (1 x 3 with 4 pins): round holes both ways, but its pins stand 20 out along Z. Turned Rx180 the guide holes sit above the axle pin. Tank 5's rear wheel slide |
| thin triangle beam 99773 | 10 thick (local Y). Base row along local X: axle holes at x ±40, pin holes at x -20, 0, 20; apex pin holes at (0, 0, 20) and (0, 0, 40). With the `T or L beam on edge` turn it stands in the YZ plane, base along +Z, apex up. The only 10 LDU beam in the kits: it fits between a large motor's output face and a track's links, and lifts a part half a module off a deck (excavator 1's swing motor) |
| gears 32270, 18575, 46372, 32498 | center. Axis along **Z**, so a gear on an X axle needs Ry+90 or Ry-90 |
| any wheel, gear or sprocket | its box width is not its hub width: sprocket 57519 is 36 wide at the rim and 20 at the hub. Space bushes from the hub (`ldraw_measure.py profile PART`), never from the box |
| wheels 39367p01, 56903 | center. Axis along **Z** |
| hub 45601c01 | bottom center. Body spans y -80..0, 140 on X (7 studs), 220 on Z (11 studs) |
| 19x11 frame 39369 | center. Spans 220 on X, 380 on Z, 20 thick (Y) |

A beam on identity has vertical holes, so a pin needs Rz+90 to go through it. A pin on identity goes through a beam placed with Rz+90.

Measure parts with these commands, and place them with `place` (above):

```bash
uv run python scripts/ldraw_measure.py bbox 39794 54675
uv run python scripts/ldraw_measure.py holes 54675
uv run python scripts/ldraw_measure.py slice 54675 Z 60 150
uv run python scripts/ldraw_measure.py profile 57519        # width ring by ring and the hub a bush meets
uv run python scripts/ldraw_measure.py gap tank-5 side-r.ldr#12/85546-hooked#13   # parts within 20 LDU, by the distance between faces
uv run python scripts/ldraw_measure.py sweep tank-5 horn.ldr#42/ --dir -Z          # how far parts go before a part is in the way
uv run python scripts/ldraw_measure.py diff tank-5 .verify/model-proof/tank-5-main.mpd   # exit 0: same parts in the same places
uv run python scripts/ldraw_measure.py reframe --at -100 0 290 --rot Ry-90 --mirror < lines.txt
uv run lc check <slug> --only overlap,pins,tracks   # box overlaps, pins drawn in one hole, each track's loop, links and slack
```

- Never read a clearance off box numbers, or move or mirror lines into a sub-assembly by hand: `gap` measures between the drawn faces, and `reframe` turns type 1 lines of the parent into the lines of a submodel placed at `--at` with a rotation of the tables above, and prints the line that places it on stderr. `--mirror` takes the lines across the parent's X = 0 first, which makes the left side from the right one. It refuses a part that is not symmetric about one of its own planes (the slopes 41749 and 41750 are a pair) and a submodel, whose lines are mirrored by themselves. The axes in a `0 !LC` line are not changed.
- `sweep` takes labels as the reports print them, and `LABEL/` for a whole sub-assembly. Every other part of the finished model is in place, also those of later steps, and each part in the way is listed, nearest first; `--built` takes only what is placed by the step the parts go in, which answers whether they can be put in (sweep them out again, towards the side they come from). Include what moves along (the wheel's axle in a carriage's beam), or it stops at 0. An axle slides out of its hole; a pin's lip meets the edge of its own hole, 12 to 22 LDU².
- After a change that should only move lines between submodels, `diff` against the version before it. A part turned so that it looks the same counts as unchanged.

Hub, motor, frame and track holes are in [references/spike-parts.md](references/spike-parts.md). What these tables and the checks take on trust, with how to measure each on real parts, is in [references/unmeasured.md](references/unmeasured.md).

## Gears (module 1 mm)

Two parallel gears mesh when their axle centers are 1.25·(T1+T2) LDU apart:

| pair | distance (LDU) | studs |
|---|---|---|
| 12+12 | 30 | 1.5 |
| 12+20 | 40 | 2 |
| 12+28 | 50 | 2.5 |
| 12+36 | 60 | 3 |
| 20+20 | 50 | 2.5 |
| 20+28 | 60 | 3 |
| 20+36 | 70 | 3.5 |
| 28+28 | 70 | 3.5 |
| 28+36 | 80 | 4 |
| 36+36 | 90 | 4.5 |

Half-stud distances cannot sit on a straight beam. They need diagonal placement or offset beams. Perpendicular (bevel) meshing is in [references/spike-parts.md](references/spike-parts.md) (12-tooth double bevels). `lc check SLUG --only gears` checks every pair of gears in a model against both rules (tooth counts in `geometry.TOOTHED`) and gives each motor's ratio and turning sense to every shaft it drives.

## Hub ports

Declare ports in the `.mpd` with one line per device, written in the submodel that contains the device:

```
0 !LC PORT A 54675c01 drive_left
```

The n-th `PORT` line naming a part belongs to the n-th placement of that part in the same submodel, in file order, so write the port lines and place the devices in the same order. The manual's cable card uses this pairing, and names two identical devices by side: +X is the model's right, so keep the model's front towards -Z.

Rules: ports go from A to F, each port is used once, the part must be a hub device, and the model must contain at least as many of that device as it has assignments. A device without a port is reported as a warning. The `role` (snake_case) documents what the device does; missions use the port letter in their blocks, and `lc validate` checks that every port a mission uses is declared here.

## Moving parts and the floor

A part group that turns (a turret, an arm, a gate) is its own submodel, and that submodel declares how it turns:

```
0 !LC TURN 0 -1 0 0 -70 20 0 360 turret
```

Axis (x y z), pivot (x y z) in the submodel's own coordinates, the range in degrees (from to), then a snake_case role. Declare only the range it should really turn: `-30 90` for an arm that stops against a beam. `lc validate` turns the submodel through the range in 15° steps and warns `turn-interference` for each part it newly runs into, with the first angle. Parts already touching at 0° (an axle in its hole) are joints and are skipped. Tracks and chains moving with a wheel are not modelled, so do not declare drive wheels.

A part group that slides (a carriage on guide axles) is its own submodel too, and declares the axis it slides along:

```
0 !LC SLIDE 0 0 1 -20 20 carriage
```

Axis (x y z) in the submodel's own coordinates, the travel in LDU (from to), then a snake_case role; one slide per placed instance, so a submodel placed on both sides slides on each. `lc validate` checks only its form. `lc check SLUG --only mechanisms` lets the joints that cross the submodel's boundary along that axis slide, an axle locked in an axle hole there included; everywhere else sliding along a pin or axle is held, so an undeclared slide reads as held. A declared turn or slide that its joints do not allow is reported `blocked`.

Submodels whose parts touch the floor (tracks, wheels) declare `0 !LC GROUND`. Every other part must stay a plate (8 LDU) above the lowest of them, or `lc validate` warns `ground-clearance`. `ldraw_measure.py clearance SLUG [between | X0 X1 Z0 Z1]` gives every other part's height above that floor from its triangles, over the whole model or a region.

`lc check SLUG --only balance-motion` turns each declared submodel through its range and reports where the centre of gravity comes closest to the edge of the floor contacts. Both `lc validate` checks compare oriented bounding boxes, so they over-report around round parts. Treat a warning as a place to look in a viewer, not as proof.

## How a part comes in

The 3D step view moves each new part to its place from one side, in the submodel's own axes. The side is worked out from the geometry (`src/lego_creator/insertion.py`):

- A pin or axle goes in along its own axis from the side it sticks out on; an axle with a stop only from the side of its stop, and a pin only from the side its ridge stays on.
- A pin's ridge (`RIDGES` in `geometry.py`: in the middle of a 2L pin, 1L from local -X on a 6558) lies in the recess between two parts and goes through no hole. So the pin goes into one part first and the other part goes onto it; a pin between two parts already in place is blocked. The stop of an axle counts the same way, so nothing slides on over it.
- A part slides onto an axle only from a side where no bush, beam or wheel is on that axle already, and a part held by pins along two axes goes on before the pins along one of them.
- A part going onto pins or axles that are already in place (a beam, the hub, a gear, a bush) slides along them from their free tips. Within a step, pins go in before what goes onto them, whatever the file order.
- Tread links (57518) and rubber bands go on from above.
- Anything else takes the first clear side: from above, then the horizontal sides that point away from what is built, then from below. A track loop around its sprockets comes in from the side.
- A part goes on before a part of its step that would shut it in, while that leaves fewer parts blocked.
- When every side is blocked, the part drops from above.

A part starts just beyond what it has to clear: along its axis, the span of the part and what it goes into or onto plus 20 LDU, and at least 40 LDU. A part with less room than that, but enough to clear its pins, starts only that far out (`little room` in the note). Parts of one wave that come from the same side travel the same distance, so bushes and a sprocket on one axle slide on as a train.

`uv run lc insertions <slug>` lists every reference in build order with its side, rule, wave and travel, what it goes into or onto, and what is in its way. Read it after a model change. When a guess is wrong, put one line directly above the reference, in the same step:

```
0 !LC INSERT FROM +X
1 16 150 0 0 1 0 0 0 1 0 0 0 1 track.ldr
```

The side is `+X`, `-X`, `+Y`, `-Y`, `+Z` or `-Z` in the submodel's axes (`-Y` is above): the part starts on that side of its place and moves in. Only comments and other metas may stand between the line and its reference. `lc validate` reports a malformed line (`insert-malformed`), a line with no reference after it in its step (`insert-dangling`) and a second line for one reference (`insert-twice`) as errors. It warns `insert-blocked` when the path from that side runs into an earlier part, or when a joint on another axis holds the part (a pin cannot leave its hole sideways), and `insert-unneeded` when the view brings the part in from that side anyway. The path check casts rays, so treat `insert-blocked` like `turn-interference`: a place to look.

## Instruction structure

- The first `0 FILE` is the main model. Make each subassembly (drivebase, arm, sensor mount) its own `0 FILE` so that it becomes an instruction callout.
- End each build step with `0 STEP`. Aim for 2–6 parts per step, and always start a new step when the view would need to rotate.
- A sub-assembly copied from another model says so with `0 !LC SAME <slug>` after its title line: it is the submodel of the same name in `models/<slug>`. `lc new SERIES --from SLUG` writes the line into every submodel but the main one. `lc validate` compares every other line of the two, spacing aside, and warns `same-differs` when they differ: make the change in both models, or take the line out of a submodel that is meant to differ. A copy of a copy names the model it was copied from.
- `lc validate` also catches malformed lines (`malformed-line`) and color codes that are not in LDConfig (`unknown-color`). It does not check physical connectivity, collisions or grid alignment. When placement is uncertain, say so in `spec.md` under "Open questions".
