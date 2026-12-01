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
6. **Check with the `verify-model` skill** after every change, and always before showing a draft. Declare each turning sub-assembly with `0 !LC TURN` and the floor contact with `0 !LC GROUND` (ldraw-spike skill) first.
   - `.claude/skills/verify-model/scripts/check.sh <slug>` runs `lc validate` and the geometry checks: shared pin holes, overlaps, loose axles and gears, build order and insertion, balance as drawn and through each `0 !LC TURN` range, step sizes, ground clearance, room at the hub's buttons and sockets, joints and hinges, gear meshes and trains, track loops and cable reach. These must pass: `lc validate` 0 errors, `pins` 0, `joints` no `floating` and no `pin-in-axle-hole`, `access` 0 blocked, `tracks` closing with no wheel interference, and `gears` trains matching `spec.md`. Fix or explain every other finding as the skill's table says.
   - Its `views.py` renders six views in seconds. Check each signature feature from step 2 against them before showing anything.
   - `uv run lc instructions <slug> --no-pdf`: look at the step pictures in `models/<slug>/out/manual/img/`. A part that floats, pokes through another or faces the wrong way is visible here.
7. **Missions.** Write `missions.yaml` with one to three missions, easiest first: a goal sentence, the blocks, and a `try` question that changes one number. Use only blocks from `src/lego_creator/missions.py`; add a block there before using it, with its Korean wording, opcode and slots read from the SPIKE App 3 web version in Korean (spike.legoeducation.com, browser language ko-KR; `verify-brick-steps`, SPIKE App section), never from memory or an English screen. Then open each mission's project in that app with `spike-app.mjs open` and check that its blocks match the card. Prefer rotations or seconds over centimetres, since centimetres depend on the app's wheel setting. A mission that needs a value only a real build can tell (how far one rotation turns the robot) asks the child to find it.
8. **Write down what was not checked.** `spec.md` is short: purpose, mechanism, ports, and open questions. Numbers the checks give (clearance, gear ratios, track slack, cable margin) are quoted from their reports, never added up by hand. Everything that only a real build can confirm goes under open questions: fit of third-party parts, friction and flex, tension, axle depth, cable routing past parts other than the hub, and which way the app's "clockwise" turns a motor.
9. **Steps for children.** One sub-assembly per `0 FILE`, 2 to 6 parts per step, mirrored left and right parts in the same step. Give each sub-assembly a Korean title on the line after `0 FILE`; it is shown in the manual.
10. **Publish only after a real build.** `status: ready` in `model.yaml` puts the model on the public site. Set it only when the maintainer has built it and the open questions are answered.

## Recording what was learned

Finish every design session by updating the repository, in the same branch as the model:

- A new measurement goes into the `ldraw-spike` tables.
- A rule about designing goes into `docs/design-lessons.md`, in the form that file describes.
- An unknown about this model goes into its `spec.md`.
- A check that was done by hand twice becomes a command in `scripts/ldraw_measure.py`.
- A change to a model that already had a revision recorded gets `uv run lc revise <slug> -m "..."`. Changes made before the first draft is shown to the maintainer do not.

When the maintainer reports how a real build went, update the lessons first: mark confirmed ones `built`, and rewrite the ones the build contradicted.

## What the tools cannot tell

`lc validate` and the overlap check know nothing about friction, gravity or flex, and the turn and floor checks only compare boxes. Say so when presenting a draft: it is a picture of the intent until someone builds it.
