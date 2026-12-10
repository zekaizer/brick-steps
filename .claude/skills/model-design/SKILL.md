---
name: model-design
description: Workflow for designing a new Brick Steps model or changing an existing one, from idea to a published manual. Use when asked to create, extend or fix a build under models/, to show a draft or preview of a model, or to prepare a model for status ready.
---

# Designing a model

Work in this order. Each step has a tool; do not replace a tool with reasoning about geometry.

Before starting, read `docs/design-lessons.md`. It holds what earlier models taught us.

1. **Scaffold.** A new idea starts a series: `uv run lc new <series> --name "<Korean series name>"` makes `<series>-1`. The next model of a series starts from an existing one: `uv run lc new <series> --from <slug>`. Trim `kits` in `model.yaml` to the kits the build needs, and write `story.intro` (one short Korean sentence, 해요체).
2. **List what makes it recognisable.** For a model of a real thing (a tank, an aircraft), look at reference photos and write its five to eight signature features in `spec.md` before placing parts: outline, proportions, the shapes people remember (an A-10's engines high on the rear body, its straight wings with a rounded leading edge, its twin fins), and colours. Give each feature a part or a sub-assembly in the plan. A draft shown without them comes back as rounds of "more detail", "more realistic", "not like a board".
3. **Measure.** Load the `ldraw-spike` skill. For every part that is not in its tables, run `scripts/ldraw_measure.py bbox` and `holes` and work from those numbers. When a measurement would be needed again, add it to the skill's tables in the same change.
4. **Fix the frame of reference first.** Write the axes and the two or three key positions (axle heights, wheelbase) as a comment at the top of the main model. Put every other part on that grid.
5. **Write the `.mpd`.** Every placement line comes from `uv run python scripts/ldraw_measure.py place` (ldraw-spike skill, "Placing a part") or from a generator script; never compute a position or a matrix by reasoning. Name the connection (which joint of the new part goes on which joint of a placed part, and how far along: `--along`, `--face`, `--flush`), read the candidate rotations, and paste the line `--rot NAME` prints. Place the first part of a model or submodel on the grid from step 4, then each next part against one already placed, so that each pin, axle or bush has a named hole at both ends. When `place` refuses, change the connection, not the numbers. `uv run python scripts/ldraw_measure.py line <slug> X Y Z AXIS` lists every hole and pin on a line, and `place` prints the same for its target. `uv run lc bom <slug> --left` shows what the kits still hold, by part and colour, before you pick the next part. Generate repetitive geometry (tread loops, rows of links) with a script in `scripts/gen_<model>_<thing>.py` and paste its output as a `0 FILE` block; record the script in the block's Author line.
   Lay out the load-carrying structure first, as "Making the body rigid" below says, and show the maintainer the skeleton before adding the details.
6. **Check with the `verify-model` skill** after every change, and always before showing a draft. Declare each turning sub-assembly with `0 !LC TURN` and the floor contact with `0 !LC GROUND` (ldraw-spike skill) first.
   - `uv run lc check <slug>` runs `lc validate` and the geometry checks: shared pin holes, overlaps, loose axles and gears, build order and insertion, balance as drawn and through each `0 !LC TURN` range, step sizes, ground clearance, room at the hub's buttons and sockets, joints, parts left free to move, gear meshes and trains, track loops and cable reach. It exits 0 only with no error and every finding accepted in `models/<slug>/findings.yaml`. Never accept a `pins` finding, a `joints` `floating` or `pin-in-axle-hole`, an `access` blocked feature, or a `tracks` loop that does not close or wheels that interfere: fix them. Fix every other finding, or accept it with a reason you checked, as the skill's table and its "Accept a finding" section say. Then check that the `gears` trains match `spec.md`.
   - Its `views.py` renders six views in seconds. Check each signature feature from step 2 against them before showing anything.
   - `uv run lc instructions <slug> --no-pdf`: look at the step pictures in `models/<slug>/out/manual/img/`. A part that floats, pokes through another or faces the wrong way is visible here.
7. **Missions.** Write `missions.yaml` with one to three missions, easiest first: a goal sentence, the blocks, and a `try` question that changes one number. Use only blocks from `src/lego_creator/missions.py`; add a block there before using it, with its Korean wording, opcode and slots read from the SPIKE App 3 web version in Korean (spike.legoeducation.com, browser language ko-KR; `verify-brick-steps`, SPIKE App section), never from memory or an English screen. Then open each mission's project in that app with `spike-app.mjs open` and check that its blocks match the card. Prefer rotations or seconds over centimetres, since centimetres depend on the app's wheel setting. A mission that needs a value only a real build can tell (how far one rotation turns the robot) asks the child to find it.
8. **Write down what was not checked.** `spec.md` is short: purpose, mechanism, ports, and open questions. Numbers the checks give (clearance, gear ratios, track slack, cable margin) are quoted from their reports, never added up by hand. Everything that only a real build can confirm goes under open questions: fit of third-party parts, friction and flex, tension, axle depth, cable routing past parts other than the hub, and which way the app's "clockwise" turns a motor.
9. **Steps for children.** One sub-assembly per `0 FILE`, 2 to 6 parts per step, mirrored left and right parts in the same step. Give each sub-assembly a Korean title on the line after `0 FILE`; it is shown in the manual.
10. **Publish, and record the real build.** `status: ready` in `model.yaml` puts the model on the public site; the maintainer decides when, and a real build is not a condition. A model published before anyone built it says so under Purpose in `spec.md` ("Published in the gallery on DATE, before a real build, at the maintainer's request."), and its open questions stay open. Whether a version was built is recorded apart from the status ("Recording what was learned"); `uv run lc list` shows the latest version built, or `-`.

## Making the body rigid

Pins and axles in round holes turn, and pinned joints have play, so a Technic body is only as stiff as its shapes. Work this out in the side view on the 20 LDU grid before anything cosmetic, and show the maintainer a `views.py` side view of the skeleton first.

1. **Follow every load to the frame.** For each wheel, motor and part that is pushed (a horn that climbs a step, a boom), write in `spec.md` the path its force takes to the main frame: track tension between the idlers and the drive sprocket, the motor's reaction on its sprocket, the weight. Every part on that path follows the rules below.
2. **Triangles, not rectangles.** Parts pinned into a ring of four or more are a mechanism. Close every load-carrying ring with a diagonal. On the grid a diagonal fits only as a Pythagorean triangle: 60-80-100 LDU (holes 0 and 5 of a beam) or 120-160-200 (holes 0 and 10), turned `beam 4 down 3 back` (ldraw-spike rotation table); add the mirrored turn to the table when a brace slopes the other way. Off-grid angles put the load across the pins as shear.
3. **No loaded beam end hangs free.** A beam that reaches more than two holes (40 LDU) past its last joint, or carries a wheel near its end, gets a brace to a second point of the frame.
4. **Join on two lines.** Join two rigid groups with at least two pins on different lines, best at right angles to each other, so that the load presses across the pins (form-locking) instead of pulling them out. Pins on one line are a hinge, and so is an axle in round holes. `lc check SLUG --only mechanisms` reports every part that can still move (`free-motion`), unless it is a wheel, gear or shaft turning on its own line or a declared `0 !LC TURN` or `0 !LC SLIDE`.
5. **Every wheel between two bearings, and no gaps.** A wheel, sprocket or gear sits between two bearings. Fill every gap along a loaded axle so the stack is tight from bearing to bearing: an empty gap lets the parts slide and the axle bend. For tracks the outer bearing goes inside the track loop (`docs/design-lessons.md`, Frames). `lc check SLUG --only play` measures it: a wheel's `lever` is how far its centre moves for the play c of one hole, 1 + 2 x arm / bearing length for a wheel beyond a single bearing and under 1 between two; 2.5 or more is a finding. A bearing beam held only by the wheel's axle and one tie axle swings about the tie axle and holds the wheel only along the line between them: `lc check SLUG --only bearings` reports such a side as `one-way`.
6. **Axles that cannot walk out.** A half bush on an axle's end grips 10 LDU and pulls off. In order of preference:
   - capture the axle: its stack runs from a fixed face to a fixed face (beam, bush, wheel, bush, beam), so it cannot move either way;
   - end the axle in an axle hole of a part pinned to the frame (a cross block 32184 or 42003, a beam's axle hole), or against a solid wall;
   - use an axle with a stop, whose flange cannot pass a round hole: put the flange against a bearing on the side the load pushes towards, and a bush or the next fixed face on the other. The kits hold eight: 87083 4L (4), 15462 5L (2), 55013 8L (2), each with the flange at its local +X end (radius 8 against the axle's 6). Give them to the loaded axles first, the wheels' before the ties';
   - a full bush (20 LDU of grip) where there is room, never a half bush alone on a loaded axle.
   `lc check SLUG --only axles` reports an axle or gear that can slide (`axle-free`, `axle-play`, `gear-free`, `gear-play`).
7. **Moving parts are guided on both sides of what they carry.** A slide, swing arm or carriage is a bearing that moves, so the rule for wheels holds for it too: list in `spec.md` every guide it rides on and where its load sits across the model (x), and check in a top view, layer by layer, that the load lies between guides. A carriage that rides on guides on one side and carries a bearing on the far side of a wheel is a cantilever and rocks, however stiff its guides; tank 5's first rear wheel slide had guides only inside the track. `mechanisms` takes the guides as rigid and tight, so a one-sided carriage reads as held; `play` reads the lever at the wheel it carries (7.6 c on that slide, 4.3 c on the next one, whose blocks sat on axle pins without friction), but only once the parts are placed, so draw the top view first. Declare the carriage with `0 !LC SLIDE` (ldraw-spike skill): `mechanisms` then reports it `blocked` when its joints do not let it slide.
8. **Ladder frames twist.** Two side rails with cross members resist bending but not twisting. Tie the sides with crossed diagonals, a deep cross member (five holes or more), or a box of two parallel beams joined at two or more points.
9. **Stay inside the outline.** Nothing structural stands past the outer face of the tracks or wheels.
10. **Check.** With `verify-model`: no `free-motion` and no `blocked` declared turn or slide, no axle findings, no `lever` or `one-way` without an open question, `pins` 0. A diagonal's box is large, so `overlap` over-reports around it; `tracks` and the axle checks use real geometry. Rings without a diagonal and long free beam ends are not checked by a tool: read them off the side view.

Sources: the MIT 6.270 LEGO handout (Pythagorean triangle bracing), the Eurobricks chassis and frame-flex threads (torsion of studless ladder frames, form-locking, cross-bracing), and the maintainer's reviews of tank 5 (2026-12-06).

## Recording what was learned

Finish every design session by updating the repository, in the same branch as the model:

- A new measurement goes into the `ldraw-spike` tables.
- A rule about designing goes into `docs/design-lessons.md`, in the form that file describes.
- An unknown about this model goes into its `spec.md`.
- A check that was done by hand twice becomes a check in `lc check` (`src/lego_creator/check.py`). It lands with every model's new findings fixed, accepted or waived (`verify-model` skill, "Accept a finding").
- A change to a model that already had a revision recorded gets `uv run lc revise <slug> -m "..."`. Changes made before the first draft is shown to the maintainer do not.

When the maintainer reports how a real build went:

- Record it: `uv run lc built <slug> -m "what the build showed"`, with `--version N` when the drawing has been revised since the version that was built.
- Update the lessons: mark confirmed ones `built`, and rewrite the ones the build contradicted.
- In `spec.md`, move every open question the build answered to "Build results", under the build's date and version, with what it showed. What the build did not look at stays open.
- A defect the build showed is fixed in the drawing as a revision; when no check reported it, it becomes a check.

## What the tools cannot tell

`lc validate` and the overlap check know nothing about friction, gravity or flex, and the turn and floor checks only compare boxes. Say so when presenting a draft: it is a picture of the intent until someone builds it.
