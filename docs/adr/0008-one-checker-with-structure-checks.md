# 8. One checker, `lc check`, with structure checks

Date: 2026-12-07

## Status

Accepted.

## Context

**Three ways in.** A model is checked through `lc validate` (syntax, parts, kits, ports; the only check with an exit code), `lc insertions`, and thirteen commands of `scripts/ldraw_measure.py`, which the `verify-model` skill's `check.sh` starts one by one and whose last lines it prints as the summary. Each command prints its findings in its own wording. Part of the check logic lives in the script, not in `src/`, so tests load the script as a module. The same script also holds the measuring and placing commands (`bbox`, `holes`, `place`, `line`, ...), which are design tools, not checks.

**Known findings come back every run.** A finding that was looked at and is fine (a motor's box inside its frame, a roller that is meant to touch the track) is explained in prose in the model's `spec.md` and reported again next time, so a new finding sits among old ones. On tank 5 `joints` listed over twenty hinges that were not hinges while a real fault went unreported.

**Nothing checks whether a structure holds its shape.** The checks compare geometry: holes that line up, boxes that overlap, an axle that can slide. On tank 4 and tank 5 the maintainer found, on the real build or in a picture, wheels on an axle held on one side, a horn beam hanging from one post, a slide guided on one side of its wheel, a block held by one pin and a half bush that pulls off an axle's end. In each the parts are joined but move under a small force, and a joint's play (the hole is wider than the pin) grows with the lever between a bearing and its load. `joints` also reports a beam held by two turning axles as a hinge, because it joins parts only through direct joints.

Prior work, read on 2026-12-07:

- Xu et al., "Computational LEGO Technic Design" (2019) scores only the rigidity of neighbouring beams and leaves global rigidity as future work. It names two ways to get it: push on the structure in a physics simulation, or put a velocity on every joint, constrain the velocities by the connections and look for the ones that stay free.
- Lensgraf, Balkcom et al., "PuzzleFlex" computes how far a planar assembly of rigid bodies with loose joints can flex: each joint's gap becomes a linear constraint on small displacements, and a linear program maximises the displacement of a point in a direction. It lists tolerance analysis as a use and solves assemblies of thousands of bodies.
- StableLego (2024) and BrickSim (2026) decide whether stacked bricks stand by solving force and moment balance for every brick under a limit for each connection, and report how much of its limit each connection uses. They cover studs only; StableLego needs a commercial solver and BrickSim runs inside Isaac Sim.
- No source gives the force that pulls a Technic pin, bush or half bush off, or the play of a pin in a hole. Brick Experiment Channel gives torsion limits (an axle yields at about 0.5 N m, a 59443 connector breaks at 1.6 N m) and LEGO's fact sheet the large motor's stall torque (25 N cm at 7.2 V). A stiffness for a pinned joint is not published either.

Rigid-body engines (MuJoCo, Bullet) need exactly the joint friction, play and stiffness values that nobody has measured, and their results depend on contact tuning.

## Decision

**One command.** `lc check <slug | file.mpd>` runs every check on a model in one process: it reads the model once and works out each view of it (its parts in build order, its joints and rigid groups) once, and every check works from those. `--only NAME,...` runs some of them. It keeps each check's report as a file under `.verify/`, as `check.sh` does now, and `check.sh` goes. The checks' logic moves from `scripts/ldraw_measure.py` into `src/lego_creator/`; the script keeps the measuring and placing commands. `lc validate` stays as the quick gate the site build uses, and `lc check` runs it first.

**One kind of finding.** Every check reports findings of one form: the check, a kind, a severity, the parts, and a sentence. A finding's identity leaves out line numbers, so it survives edits elsewhere in the file.

**Accepted findings.** `models/<slug>/findings.yaml` lists the findings that were looked at and are fine, each with the reason. A finding that only a real build can settle is accepted once the model's `spec.md` lists it as an open question, and its reason says so; a defect the drawing itself shows is not accepted. `lc check` reports them apart from the rest, says when an accepted finding no longer occurs, and exits 1 on an error or on any finding that is not accepted. A model change is done when `lc check` exits 0; this replaces "0 errors from `lc validate`" in `CLAUDE.md`.

**Structure checks**, two more checks in `lc check`. Both read the model as rigid bodies joined by the joints `joints` already finds: parts locked to each other (an axle in an axle hole, a tyre on its rim) are one body, the hub's body stands still, and a pin or axle in a round hole, a motor output, a turntable and a stud leave turning about their line.

- **Mechanisms.** Each body gets six small-motion variables and each joint forbids the motions its kind does not leave. Sliding along a pin or axle is held here: the `axles` check reports what can slide off, and the stops along a line are contacts on one side, which a linear model cannot hold. The motions the whole model leaves free are the null space of that constraint matrix. A wheel, gear or shaft turning on its own line, a motor output and a declared `0 !LC TURN` or `0 !LC SLIDE` are meant. Every other free motion is a finding, named by the bodies that move most, and so is a declared motion that cannot move. A new meta `0 !LC SLIDE <axis> <from> <to> <role>` declares a sub-assembly that is meant to slide, as `TURN` does for turning; it releases the sliding of the joints that cross its boundary along that axis, an axle in an axle hole included. This replaces the hinge and single-joint findings of `joints`.
- **Play.** A round-hole joint of an axle or of a pin without friction ridges has a clearance c at both ends of the length it is engaged over, as linear bounds on the small relative displacement there; a friction pin is taken as tight. For every wheel, gear or sprocket that turns about one line, a linear program finds the largest displacement of the wheel's centre across its axle when one joint has the clearance c and every other a tenth of it: that joint's lever at the wheel, as a multiple of c. A lever of 2.5 or more is a finding that names the joint. It is the lever of a wheel hung beyond a single bearing or a short span, 1 + 2 x arm / span in the plane. A joint is one pin or axle in one part, so an axle through two holes of one part is one wide bearing. The play with every joint at c is printed in the report, with no threshold until c has been measured.

numpy and scipy (`linalg`, `optimize.linprog`) become dependencies, imported only by the structure checks, so `lc validate` and the site build do not load them.

Two sketches on the real models (2026-12-07) set these definitions. None of the four versions the maintainer rejected (tank 4 before its road wheel axle had a second bearing, tank 5 before the horn brace, before the outer rail and before the two-point slide block) has a free motion: each is rigid on paper, so mechanisms cannot see those faults. What mechanisms does is tell a real free motion from the hinges `joints` reported: tank 5's twenty-two are none, plane 1's two fin fillers on one pin each are real. The sum of play over all joints separates no version from its fix with one threshold, and the shares a linear program's duals give to single joints are not unique. The lever above reads 5.1, 3.4, 7.6 and 4.3 on the four rejected versions and at most 1.8 on tank 5 as it is now.

Regression models: for mechanisms, models small enough to work out by hand (four beams pinned in a rectangle, with and without a diagonal) and tank 5 with its false hinges; for play, the four rejected versions, which have to read 2.5 or more at the wheel the maintainer named, and tank 5 as it is now, which has to read less.

Not chosen: leaving the checks in the script and adding commands; a rigid-body dynamics engine; a stiffness or finite-element model; reusing StableLego or BrickSim. A loads check (balance force and moment on every body and find the smallest largest joint load) is not built either: in the sketch it was the same program as play seen from the other side (for a single bearing it gives (lever + 1) / 2), it named no fault the lever did not, and its other answers hung on joint limits nobody has measured. It can come back when a pin's, a bush's and a half bush's pull-off forces are known.

## Consequences

- A new finding stands out, and "done" for a model means no finding without a written reason. Each of the seven models needs a `findings.yaml` written from what its `spec.md` already explains.
- The `verify-model`, `model-design` and `ldraw-spike` skills, `CLAUDE.md` and `docs/design-lessons.md` name `lc check` where they now name a check command of the script; tests import the checks from the package.
- A model's skeleton can be checked for unintended motion, cantilevers and one-sided supports before it is drawn in detail.
- The structure checks assume rigid parts and small displacements. Bending of beams and axles (the fault the maintainer saw in tank 5's unbraced horn), fatigue, impact and how a child handles the model are still found only on a real build.
- The lever's threshold of 2.5, the tenth of a clearance left to the other joints and the tight friction pin were fitted on four rejected versions; the next rejected version is their first real test. The fit is narrow: with a quarter of the clearance left to the other joints instead of a tenth, tank 5 as it is now reads 4.06 and its braced horn 2.67. Whether a wheel with a high lever rocks too much is a question for the real build, so such a finding is accepted through an open question in the model's `spec.md` until the maintainer has measured the play of a hole.
- A finding the drawing itself decides is not accepted, so `lc check` fails on plane 1 and excavator 1 until their axles are held on both sides.
- `0 !LC SLIDE` is one more meta for `lc validate` to check and for the `ldraw-spike` skill to describe. No model declares one yet: tank 5's carriage is drawn in the main model, so the check holds it where it is drawn and does not test that it can slide. The meta is tested on small models only.
- `lc` gains numpy and scipy as dependencies.
