---
name: verify-model
description: Check a Brick Steps model (models/<slug>/model.mpd, or any .mpd file) the way a builder would meet it, and keep the reports and pictures as evidence. Runs lc check, which is lc validate and the geometry checks (shared pin holes, overlaps, loose axles and gears, build order and insertion, balance as drawn and as its turning parts move, step sizes, new parts hidden in a step's picture and 3D view, ground clearance, room at the hub's buttons and sockets, joints, parts left free to move, how far each wheel moves on its axle for the play in its holes, bearings that hold a wheel's axle one way only, gear meshes and trains, track loops, cable reach), then renders fixed views and close-ups with LeoCAD. Use before showing a model draft, after every model change, before setting status ready, and when asked whether a model can really be put together.
---

# Verify a model

This skill answers two questions about an `.mpd` before anyone builds it:
- **Is it put together right?** No two pins share a hole, no axle stops short of its hole, no gear can slide off.
- **Can it be built in the order of the steps?** No part floats, every pin can still be pushed in, and every beam can still slide onto its pins.

Every check reads real part geometry from `ldraw/` and `custom/`, but none knows friction, flex, gravity on a part that is being held, or where fingers fit. A finding is a place to look at, and a clean report is not proof that the model works. What only a real build can tell goes into the model's `spec.md` under "Open questions".

All commands run from the repository root. Below, `M=.claude/skills/verify-model/scripts`. They need `ldraw/` (`uv run lc fetch-ldraw`); the pictures also need LeoCAD and Xvfb (ADR 0001).

## Run

```bash
M=.claude/skills/verify-model/scripts
uv run lc check plane-1                   # a model by slug
uv run lc check path/to/variant.mpd       # any .mpd file; validate is skipped, it needs a slug
uv run lc check plane-1 --only pins,axles # some of the checks
uv run python $M/views.py plane-1 --out .verify/model-plane-1/views
```

`lc check` runs `validate`, `insertions`, `pins`, `overlap`, `axles`, `assembly`, `balance`, `balance-motion`, `steps`, `visible`, `clearance`, `access`, `joints`, `mechanisms`, `play`, `bearings`, `gears`, `tracks` and `cables` in one process, which parses the model and finds its joints once. It prints one summary line per check:

```
validate  plane-1: 0 error(s), 0 warning(s)
insertions 436 reference(s): 232 from above, 204 from the side, 1 blocked, 0 set by 0 !LC INSERT
pins      0 pin or axle pair(s) sharing a hole
overlap   65 candidate overlap(s) deeper than 2 LDU among 146 parts
axles     0 axle finding(s)
assembly  0 assembly finding(s)
balance   centre of gravity is inside the contacts, 65 LDU from the nearest edge
balance-motion worst of 13824 pose(s), 15° apart, at as drawn: centre of gravity x 0 z 6, inside the contacts, 65 LDU from the nearest edge
steps     87 steps, 0 above 10 parts
visible   19 kind(s) of new part hidden in their step, 14 of them pins, axles or bushes
clearance lowest over the model: 60484#25 20.6 LDU above the floor at y 119.6, 453 part(s)
access    1 of 7 hub feature(s) blocked (USB port); port(s) C D E F not used, not checked
joints    0 joint finding(s); 12 rigid group(s)
mechanisms 2 free motion(s) in 2 group(s), 0 of 3 declared motion(s) blocked; 426 bodies, 9 turning on their own line (wheels, gears, motor outputs, shafts)
play      13 wheel(s) measured, 3 with a lever of 2.5 c or more; largest 5.14 c at wheel.ldr#35/56903#0 (4519#33 in 60484#25)
bearings  13 wheel(s), 11 bearing(s), 1 side(s) held one way only
gears     4 mesh(es), 0 idle, 0 jammed, 0 loose, 6 train(s)
tracks    no track: the model has no tread links (57518, 88323)
cables    2 port(s): 0 short, 0 of unknown cable length
not accepted  insertions/blocked main.ldr 32123b 60484
              main.ldr    step 13  line 87   32123b       from +Z  joint    wave 0  travel 119   onto 32073 (line 83)  BLOCKED by 60484 (line 78)
...
0 accepted finding(s), 0 note(s)
evidence: .../.verify/model-plane-1
```

After the summaries come the findings that are not accepted, each as its key and below it the report line it came from, then the count of accepted findings and notes, then a `no longer found KEY (accepted N, found M)` line for each accepted key that occurs fewer times than accepted.

- **Exit code:** 1 on an `error` (a `validate` error), on any finding that `models/<slug>/findings.yaml` does not accept, or on a malformed `findings.yaml`; otherwise 0. A model change is done only at 0 (CLAUDE.md). An `.mpd` file target has no accepted list, so all its findings count as not accepted.
- **Severity:** an `error` can never be accepted. A finding is something to fix or to accept with a reason. A note (parts not checked, parts without geometry, a `close` wheel pair, a cable measured from a part's origin) never fails a run. Plain information (the clearance list, balance inside, a closing track loop, a gear `mesh` or `train`) is no finding; read it in the reports.
- **Keys:** `<check>/<kind> <part> <part>`, the part labels without their `#<n>`, so a key stays the same when parts are added or moved elsewhere in the model. A `validate` warning's parts are the names in its message, without line numbers or angles; a balance `outside` names no part.
- **Time:** plane-1 (456 parts) takes about 5 s, tank-5 about 3.5 s.
- **Six views:** `views.py` renders `front-left.png`, `front.png`, `side.png`, `top.png`, `rear.png` and `below.png` in about 20 s for plane-1. In `side.png` the model's front (-Z) points right; in `top.png` it points down.

## Look at a finding

Each finding names parts by label: `fender.ldr#70/61332#2` is part 61332, line 2 of submodel `fender.ldr`, which is placed on line 70 of the main model. Turn a label into a picture:

```bash
uv run python scripts/ldraw_measure.py where plane-1 gun.ldr#67/4185a#0
# gun.ldr#67/4185a#0  at 0 50 -385  box X-30..30 Y20..80 Z-390..-380
uv run python $M/views.py plane-1 --out .verify/model-plane-1/views --at 0 50 -385 --from -200 -120 -260 --name gun-wheel
```

- `--at` is the point to look at. `--from` is the camera's offset from it in LDU; the default (-350 -250 -450) looks from front-left above, and a smaller offset gets closer.
- `uv run python $M/views.py PART --part --out DIR` renders one part on its own, to see its shape before placing it.
- `uv run python scripts/ldraw_measure.py line SLUG X Y Z AXIS` lists every hole and pin on a line, to see what a pin or axle passes through.

## Accept a finding

A finding that you looked at and that is fine goes into `models/<slug>/findings.yaml` with the reason:

```yaml
# Findings of `lc check` that were looked at and are fine, each with the reason (ADR 0008).
- reason: The turret's turntable is drawn through the hub's top; the turret sits in the hub's holes.
  findings:
    overlap/candidate 45601c01 18938: 2
    validate/turn-interference turret 18938.dat turret.ldr 45601c01.dat main.ldr: 1
```

- Copy the key as `lc check` printed it; it is already quoted where YAML needs it. The count is how many findings with that key the reason covers: more findings than that are not accepted, and fewer are reported as `no longer found` (a stale entry, which does not fail the run; take it out or lower the count).
- A reason is a fact you checked, not a wish: a measurement (`ldraw_measure.py where`, `slice`, `line`), a close-up, or what `spec.md` or `docs/design-lessons.md` already established. "Should be fine" is not a reason.
- A finding that only the real build can settle (does one pin's friction hold a part, where a rubber band hooks, how a child gets a sub-assembly on) is accepted once `spec.md` lists it under "Open questions"; its reason starts "Not shown to be fine" and names that question.
- A defect the drawing itself shows (an axle with no stop on one side, a part with nothing to go onto, a pin in the wrong hole) is never accepted: fix the model. Until then `lc check` exits 1, and that is the right answer.
- `tests/test_real_data.py` runs `lc check` on every model. When a defect's fix cannot be part of the same change (a new check that finds an old defect), waive its findings in that file's `WAIVED` with why the fix waits. A waiver changes the test only: `lc check` keeps exiting 1. The test fails on a finding that is not waived and on a waiver the model no longer needs.
- Each entry needs a non-empty `reason` and `findings`; a key appears in one entry only; a count is at least 1. Anything else fails the run with the entry named.
- `.verify/model-NAME/findings.txt` lists every finding with its status (`error`, `not accepted`, `accepted`, `note`), key and report line.
- `lc new SERIES --from SLUG` copies `findings.yaml`; check every entry still holds for the new model. It also declares each copied submodel `0 !LC SAME SLUG` (ldraw-spike skill, Instruction structure).

## What each check finds

A key's kind is the word in the finding column, in lower case: `insertions/blocked`, `pins/shared-hole`, `overlap/candidate`, `axles/` `touches-only` `gear-free` `gear-play` `axle-free` `axle-play`, `assembly/` `floating` `pin-blocked` `no-slide`, `balance/outside`, `balance-motion/outside`, `steps/big-step`, `visible/hidden`, `access/blocked`, `joints/` `floating` `pin-in-axle-hole` `blocked-hole`, `mechanisms/` `free-motion` `blocked`, `play/lever`, `bearings/one-way`, `gears/` `idle` `jammed` `loose`, `tracks/` `short` `loose` `open` `interfere` `in-band` `outside`, `cables/` `short` `length-unknown` `twists`, and for `validate` the issue code. The notes are `visible/hidden` of a pin, axle or bush, `joints/not-checked`, `clearance/no-geometry`, `access/no-geometry`, `gears/unknown`, `tracks/close`, `tracks/loop-unknown` and `cables/from-origin`.

| check | finding | what it means | what to do |
|---|---|---|---|
| validate | `error` lines | syntax, matrix, colour, part, kit, port, catalog or mission problem | fix; an error cannot be accepted |
| validate | `warning` lines (kind is the code) | `turn-interference`, `ground-clearance`: a turning submodel hits a part, or a part is within a plate of the floor (boxes); `quantity-unknown`, `insert-blocked` and the others | look at a close-up; fix, or accept with the measured reason |
| validate | `warning same-differs  SUB: differs from the one in SLUG` | the submodel is declared `0 !LC SAME SLUG` and no longer has the lines of that model's submodel: one of the two was changed | make the same change in the other model; take the line out when this one is meant to differ. When the other model's change has to wait, waive the finding ("Accept a finding"), never accept it |
| insertions | `BLOCKED by PART` | no clear way in for this part: earlier parts are in its path along its pins, or on every side, or a pin's ridge would have to go through a hole | put a pin into the part that comes first and in that part's step, and the other part onto it later. A 3L pin whose ridge lies between two parts already in place is often drawn the wrong way round: turn it so that the ridge is outside both. Between two parts that are both fixed (a block inside a rigid frame, a motor between two frames) no order works: push a 3L pin in from outside, its third module sticking out. Otherwise reorder the step so the part goes in before what closes it in, or set the side with `0 !LC INSERT FROM <side>` (ldraw-spike skill) |
| insertions | a side that is not how the part really goes in | the guess is wrong (rays and hole walls, no fingers) | add `0 !LC INSERT FROM <side>` above the reference; `lc validate` checks it |
| pins | `A x B along X at (…)` | two pins or axles drawn in the same hole | always real: use one long pin (6558) or move one to another hole |
| overlap | `A x B overlap X… Y… Z…` | two part boxes intersect | candidates only: curved panels, frames and parts nested in a frame overlap on purpose. Run `slice` on the larger part or take a close-up for each new one |
| axles | `touches-only` | an axle end meets a part's face and does not go into its hole | real: lengthen the axle or move the part |
| axles | `gear-free GEAR -Z AXLE` | nothing on the axle stops the gear or wheel on that side, so it can come off the axle's end | real: add a bush or half bush, or a beam beside it |
| axles | `gear-play GEAR -Z AXLE 8 LDU to PART` | the gear can slide that far before PART stops it | fill the gap: no gear, sprocket or track wheel keeps play. Space the bushes from the hub that `ldraw_measure.py profile PART` reports, not from the box; when the parts around cannot close the gap on the 10 LDU grid, move the wheel (and its track) onto that grid. Play is not an open question for `spec.md` |
| axles | `axle-free AXLE +X BEARINGS` | the axle turns in round holes, and nothing stops it, with the bushes, gears and wheels locked on it, from sliding out of those bearings on that side; a track or a rubber band is no stop | real: put a bush or half bush against the bearing's other face, lengthening or shifting the axle to reach it. When a wall leaves no room there, move the axle to a hole that has a second bearing beyond the wall |
| axles | `axle-play AXLE +X BEARINGS 8 LDU to PART` | the axle and what is locked on it can slide that far before PART stops it | fill the gap as for `gear-play` |
| assembly | `floating` | a part touches nothing placed in an earlier or the same step | move it to a later step, or add what holds it first |
| assembly | `pin-blocked` | earlier parts cover both ends of a pin, so it cannot be pushed in | put the pin in an earlier step, before the parts that close it in |
| assembly | `no-slide` | a part goes onto earlier pins but earlier parts block both ways along them | reorder: fit this part before what blocks it, or put the pins in with it |
| balance | `OUTSIDE` or a small margin | the centre of gravity is outside or near the edge of the floor contacts | move weight (the hub, motors) or widen the stance; the masses are a rough table |
| balance-motion | `worst of N pose(s) … at SUB 90°: … OUTSIDE` | the same estimate with each `0 !LC TURN` sub-assembly at both ends of its range and every 15° inside it, alone (one line each) and in every combination; a turn inside a turn moves with it, and GROUND parts that turn move the contacts. The step widens when the combinations pass 20000 | narrow the declared range to what the sub-assembly can really reach, or add counterweight or stance; a moving part that touches the floor is not modelled |
| clearance | `lowest over the model: PART H LDU above the floor` | the lowest part that is not in a `0 !LC GROUND` submodel, from its real triangles; every part is listed above the summary, lowest first, and a GROUND submodel that does not reach the floor is named | for a region, run `ldraw_measure.py clearance SLUG between` (between the GROUND submodels left and right of x 0) or `clearance SLUG X0 X1 Z0 Z1`, and quote that report in `spec.md` instead of a hand-added height |
| access | `HUB FEATURE  BLOCKED by PART D deep` | a part's deepest face is D LDU inside the room a button needs for a fingertip (40 LDU above it), or the USB port or a used port socket needs for a plug (50 LDU out); the rooms are prisms in the hub's frame (`clearance.ACCESS`), checked against real triangles at the drawn pose. A clear feature names its nearest parts and how far the room could grow before each | move the part off the hub's face, or turn the hub; plug sizes are estimates, so a part a few LDU in front of a socket is a question for the real build |
| steps | `step N: K parts` | a step above 10 parts | split it; children's steps hold 2 to 6 parts (model-design skill) |
| visible | `SUB  step N  PART  K of K hidden in the step picture and in the 3D view as it opens` | no copy of a part or sub-assembly that is new in the step shows in either view a builder first sees the step in: less than 5 percent of each copy is in view. A pin, axle or bush is a note, as a child finds it by the hole it goes into | open the step's picture. Put the part in an earlier step, before what covers it, or build the group in a sub-assembly that is turned towards the front. Accept it when something in the same views shows where it goes (its pins' ends, the axle it goes onto, a clear part over it), and say what |
| joints | `floating PARTS` | these parts are joined, through holes, studs or a fit, to nothing that leads to the hub | real unless they are held only by being pressed between others (the tool cannot see that): pin them on |
| joints | `pin-in-axle-hole PIN PART` | a round pin end is drawn in an axle hole | real: turn the pin round or use another part |
| joints | `blocked-hole AXLE PART  N LDU past the wall` | a pin or axle is drawn through a wall inside the part, which closes its hole all around: the connector 59443 has one in the middle, and a motor's output has one 20 LDU behind each of its two openings | always real: end the axle at the wall, or use bushes 3713, which an axle runs through |
| joints | `not-checked` | flexible parts, unknown parts and parts with no holes or studs are left out | look at them yourself |
| mechanisms | `free-motion BODIES  turns about LINE` (or `slides along`, or `N independent motions, the first ...`) | these bodies, joined to each other, can still move against the hub: BODIES are the up to three that move most, LINE what the leading motion turns about | real when the parts should be rigid: add a joint on another line. A part meant to turn or slide gets `0 !LC TURN` or `0 !LC SLIDE` (ldraw-spike skill) |
| mechanisms | `blocked  turn SUB#N (ROLE) about LINE` (or `slide ... along`) | the joints do not let the declared submodel turn or slide as declared | move the axis or pivot onto the joints it really turns or slides on, or free the joint that holds it |
| play | `WHEEL  lever L c across AXIS, PIN in PART (KIND, S LDU engaged)` | with that pin or axle at its clearance c in PART's hole and every other joint with play at a tenth of c, the wheel's centre moves L times c across its axle; L is the largest over the joints and the two directions. A wheel overhung beyond a single bearing reads 1 + 2 x arm / S, the arm measured from the bearing's face to the wheel's centre (an idler 60 LDU beyond a 20 LDU hole reads 7.0); a wheel between two bearings reads under 1. 2.5 or more is a finding | give the wheel a second bearing beyond it, or widen the span its axle turns in. When the drawing cannot, list the wheel, its arm and bearing (`ldraw_measure.py line`) and the lever under "Open questions" in `spec.md` and accept the finding with that question: c is not measured, so only the real build tells whether the wheel rocks too much |
| bearings | `WHEEL  +X side held along Z only by BEARINGS; free along Y` | on that side of the wheel every bearing (a part the wheel's axle turns in, or on) holds the axle along one line across it only: without the axle, each one's hole can move along the free direction. A beam on the wheel's axle and one tie axle is such a bearing, as it can swing about the tie axle; tank 5's front idler beams hold along Z, not Y. A side whose bearings include one held both ways, and a side with no bearing (`play`'s lever), are no finding | give the beam a second hold to the frame on another line (a second tie axle, a pin). When the drawing cannot, list the wheel and the free direction under "Open questions" in `spec.md` and accept the finding with that question |
| gears | `mesh A B parallel/crossed, E LDU` | the gears are at the book distance within 1 LDU | none |
| gears | `idle GEAR` | the gear meshes nothing | expected for a gear used as a coupler or a roller; otherwise move it onto its partner's distance |
| gears | `jammed`, `loose` | too close (teeth cut into each other), a loop that turns a gear both ways, a gear held by the frame that no `0 !LC TURN` lets it walk around; or too far, so the tips only touch | real: move a gear to the book distance. For a swing drive, put the `0 !LC TURN` pivot on the held gear's axis (within 1 LDU) and its motor in the turning submodel |
| gears | `train PORT MOTOR -> WHEELS ratio R sense, turns about AXIS` | how a shaft turns for one turn of the motor; `same` or `opposite` to the motor when the axes are parallel, else `crossed`. `-> SUBMODEL#N` instead of wheels: a swing drive, where the motor rides in that `0 !LC TURN` submodel and its gear walks around a gear held outside it on the turn's axis; the submodel turns T_walking / T_held for each turn of the walking gear, the same way | compare with the model's `spec.md` and missions |

`axles` counts a gear pinned to a neighbour through its own pin holes as held, and a rubber band as no stop.

`joints` merges parts that cannot turn against each other: an axle in an axle hole, a tyre on its rim, two parts joined on two or more lines, three parts hinged to each other in a triangle; a group joined to nothing that leads to the hub is `floating`. `mechanisms` takes the parts as rigid bodies (an axle in an axle hole, a tyre on its rim lock parts into one) with a small turn and shift each, and each joint as a hinge on its line: a pin or axle in a round hole, a pin in an axle hole, a motor's output, a turntable and a stud. Sliding along a pin or axle is held, except across the boundary of a `0 !LC SLIDE` submodel along its axis; that an axle can slide out is the `axles` check's. Whatever the joints still let move is a free motion, less what is meant: a wheel, gear, motor output or shaft (pins, axles, bushes, axle and pin joiners, a one-hole beam) turning alone on its own line, and each declared turn or slide (with the hub inside the submodel, the rest of the model turns against it). Bodies joined to the hub through no joint are left to `floating`. `gears` meshes parallel gears 1.25 (T1 + T2) apart and crossed ones with each centre 1.25 T_other + 5 from where the axes meet (ldraw-spike skill); a train's ratio is the turns of the shaft for one turn of the motor about its output's outward direction. None of them knows friction (a friction pin is still a hinge), play in a hole, flex, a part held by being pressed between others, or whether a gear slips, and `mechanisms` does not count meshing gears as joints.

`play` takes the bodies and joints of `mechanisms` with every declared turn and slide held where it is drawn. An axle or a pin without friction ridges in a round hole has a clearance c across its line at both ends of the length it is engaged over; a friction pin, a motor's output and every other joint are tight. c is a symbol, not a measured size, so every result is a multiple of c. Each wheel, gear and sprocket whose body turns on joints of one direction is measured; its line also gives the play with every joint at c, which has no threshold until c is measured. A wheel on a part that turns freely is listed as moving without bound, which is `mechanisms`' finding. The threshold of 2.5 and the tenth of c were fitted on the four tank 4 and tank 5 versions the maintainer rejected (ADR 0008). Parts are rigid: bending, wear and how hard a child pushes are left to the real build.

`bearings` takes the same wheels as `play`. A bearing is a body joined to the wheel's body by an axle or free pin in a round hole. With the wheel's body taken away, every other joint held as `mechanisms` holds it and every declared turn and slide held where it is drawn, linear programs find which ways the middle of each bearing's hole can still move across the axle: nowhere (held both ways, as is every hole in the hub's body), along one line (held square to it), or both ways (carried on the axle; not a bearing). On each side of the wheel's centre along the axle, the bearings together must hold both ways across it. Like `mechanisms` it takes the holes as tight and friction pins as hinges, so a beam on one friction pin is free to swing; whether friction or a nearby part holds it is for the real build.
| tracks | `slack S LDU: SHORT` | the links placed are shorter than the loop around the wheels' hinge circles | add a link, or move a wheel in; the loop is `2 x wheelbase + 10 links` for two sprockets |
| tracks | `loose by more than a link` | one link fewer would still close the loop | take a link out, or let a sprung wheel take up the slack |
| tracks | `OPEN between A and B` | two neighbouring links are further apart than one link reaches | regenerate the track (`scripts/gen_tank_*track.py`) for the wheels as they are now |
| tracks | `INTERFERE A x B` (`close` when under 20 LDU apart) | two wheels of one track overlap at their rims | move one wheel; regenerate the track for the new place |
| tracks | `IN BAND PART` | a part that is not a wheel of the track has vertices inside a link | move it out of the tread's width, or drive the sprocket's own axle instead of a gear beside it |
| tracks | `OUTSIDE PART: D LDU past the links' outer face` | a part reaches past the face of a track's links that is away from the other track; one line per kind of part on each side, naming the one that reaches furthest | move it inside the track's width. What has to stand out (a guide beside the track, an axle's end) is accepted with how far it reaches (`ldraw_measure.py where`) and why |
| cables | `SHORT by N LDU` | the way from the device's cable exit to its port, around the hub, is longer than the cable | move the device or the hub closer, or choose another port on the device's side |
| cables | `cable length unknown: needs at least N LDU` | no published length for this cable (the LMS-ESP32's LPUP cable) | measure the real cable; write the result in the model's `spec.md` |
| cables | `cable from the part's origin` | `cables.py` has no exit point for this part | the distance is measured from the part's centre; find where its cable leaves before trusting a small margin |
| cables | `turns with SUB, so the cable twists` | the device turns with a `0 !LC TURN` submodel that the hub does not | limit the turn, or give the cable slack for the whole range |

`axles` counts a gear pinned to a neighbour through its own pin holes as held, and a rubber band as no stop.

`tracks` groups the tread links by the submodel that places them. A wheel of a track is a gear, sprocket or wheel whose axis is parallel to the hinges, whose centre is inside the loop within 20 LDU of the links' middle plane, and whose rim reaches the links. The loop runs around each wheel at the link hinges' radius: 48.5 for the sprocket 57519 and, as tank 4 assumes, the 36-tooth gear 32498; any other wheel takes the distance to its nearest hinge (`links`). The pitch is 30 LDU, inferred and not checked on real links. A round part further than 20 LDU from the middle plane that reaches the links is in the band, as is any other part with a vertex inside a link's own box; faces that cross a link with no vertex inside it are missed. With two or more tracks, a part is outside a track when a vertex of it lies more than 0.5 LDU past the links' face away from the middle of the tracks; parts in a `0 !LC TURN` submodel are left out, as a turret or an upper body sweeps past the tracks anyway, and a model with one track has no outer face.

`cables` pairs each `0 !LC PORT` line with its device as `lc validate` does, in any submodel at any depth, and the first hub holds the sockets. The path is the shortest way from the device's cable exit to the socket that stays outside the hub's bounding box; every other part (motor bodies, frames, the turret) is ignored, so a real cable needs more. The plug counts as cable. Cable lengths come from LEGO Education's specification sheets (ldraw-spike skill, `references/spike-parts.md`).

`visible` looks from LeoCAD's home viewpoint and from where `viewer3d.js` starts, both in perspective, at the parts placed up to and including the step, along lines 3 LDU apart. A face 0.5 LDU behind another still counts as in view. A clear part covers like any other. It works out where LeoCAD's camera stands; for seven kinds of part, the pixels LeoCAD draws agreed on which are out of the picture.

`assembly` follows the instruction steps and checks only straight pushes along the axes: a pin is pushed in along its own axis, and a part slides onto pins of strictly earlier steps. It cannot tell whether fingers reach, whether a part can be tilted in, or whether a beam flexes enough to snap over a pin.

## Compare with the last version

A model that already has many overlap candidates is reviewed by what changed. Labels carry line numbers, which shift when parts are added, so compare them without numbers:

```bash
mkdir -p .verify/model-proof
git show main:models/plane-1/model.mpd > .verify/model-proof/plane-1-main.mpd
uv run lc check .verify/model-proof/plane-1-main.mpd
f() { grep '  x  ' "$1" | sed 's/#[0-9]*//g' | sort; }
diff <(f .verify/model-plane-1-main/overlap.txt) <(f .verify/model-plane-1/overlap.txt)   # only new or gone pairs
```

The same `f` works on `pins.txt`.

## Then the step pictures

The checks and views look at the finished model. Wrong-looking steps (a part floating mid-air because its support comes later, a view that hides the new parts) show only in the manual:

```bash
uv run lc instructions plane-1 --no-pdf     # pictures in models/plane-1/out/manual/img/, about 1 s per 2 steps
```

Open the pictures of the steps an `assembly` finding names, and of every sub-assembly's first and last step. To see the manual in the site itself (3D view, cable card, missions), use the `verify-brick-steps` skill.

## Evidence

- `lc check` writes `.verify/model-NAME/<check>.txt`, or into `--out DIR`. Each file holds the command (`$ lc check TARGET --only CHECK`) and the check's full report, whose last line is the summary. NAME is the slug, or the file name without `.mpd`.
- Pictures go where `--out` says. Keep them next to the reports, in `.verify/model-NAME/views/`.
- `.verify/` is ignored by git. To show a result to the maintainer, send the pictures and quote the summary lines.

A proof that a model is ready shows these four things:
- `lc check SLUG` exiting 0: no error, and every finding accepted in `findings.yaml` with a checked reason.
- No stale entry in `findings.yaml`.
- `pins` at 0 and the `gears` trains matching `spec.md`.
- The six views looked at for the model's signature features.

## Cleanup

Nothing keeps running: LeoCAD and Xvfb exit after each picture. Delete only what you created, by exact name: a variant file you wrote into `.verify/model-proof/`, or a `.verify/model-NAME/` folder that is no longer needed. `models/<slug>/out/` is generated and ignored.

## Proven

On 2026-11-27:
- `views.py` rendered six views in 20 s.
- The `gear-free` finding on plane-1's gun is visible in a close-up: the wheel 4185a ends flush with its axle's end.

On 2026-12-07:
- `lc check plane-1` ran in 14 s, `lc check tank-5` in 7.2 to 8.0 s (5 runs).
- With `play` added, `lc check plane-1` ran in 12.6 s and `lc check tank-5` in 7.8 to 7.9 s (3 runs each), `play` itself in 0.38 s and 0.27 s. The four versions the maintainer rejected read 5.10, 3.42, 7.64 and 4.26 at the wheel he named, and tank 5 as published at most 1.84 (`tests/test_structure.py`).
- The tank-2 before its pin fix (`git show 09dfdcd:models/tank-2/model.mpd`) reports `6 pin or axle pair(s) sharing a hole` with `lc check FILE --only pins`, and today's tank-2 reports 0.

On 2026-12-10:
- With `bearings` added, `lc check plane-1` ran in 13.4 to 13.5 s and `lc check tank-5` in 8.1 to 8.2 s (3 runs each; without it 13.3 to 13.4 s and 8.0 s), `bearings` itself in 0.23 s and 0.11 s. Its findings are tank-5's front and horn idler beams and plane-1's rear gun T-beam; the other five models have none (`tests/test_structure.py`).

On 2026-12-11:
- With part geometry as numpy arrays (ADR 0009) and the `tracks` check's `OUTSIDE`, `lc check plane-1` ran in 3.21 to 3.23 s and `lc check tank-5` in 2.12 to 2.13 s (3 runs each).
- `tests/test_real_data.py` ran `lc check` on the seven models, each exiting 0.

On 2026-12-13:
- tank-5 version 10 (`git show 8322256:models/tank-5/model.mpd`) reports `visible/hidden main.ldr 85543`, the rubber band the maintainer could not find in step 15, and LeoCAD's picture of that step holds no pixel of it. Today's tank-5 has no `visible` finding.
- With `visible` added, `lc check plane-1` ran in 4.7 to 5.2 s and `lc check tank-5` in 3.4 to 3.5 s (3 runs each; without it 3.6 s and 2.4 to 2.5 s, on the same loaded machine).
