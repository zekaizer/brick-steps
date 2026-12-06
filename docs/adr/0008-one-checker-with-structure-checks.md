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

**Structure checks**, three more checks in `lc check`:

- **Mechanisms.** Each part gets six small-motion variables and each joint forbids motions by its kind (a pin or an axle in a round hole leaves turning and, unless stopped, sliding along its line; an axle in an axle hole leaves sliding only). The motions the whole model leaves free are the null space of that constraint matrix. Every free motion that is not a wheel, a motor output or a declared `0 !LC TURN` is a finding, named by the parts that move most. A new meta `0 !LC SLIDE <axis> <from> <to> <role>` declares a sub-assembly that is meant to slide, as `TURN` does for turning. This replaces the hinge and single-joint findings of `joints`.
- **Play.** Each joint gets a clearance by kind and the length it is engaged over, as linear bounds on the small relative displacement at both ends of the engagement. For every wheel axle and every declared moving part, a linear program finds the largest displacement the bounds allow at the wheel, in each direction. The report gives it as a multiple of one joint's clearance; a multiple above a threshold is a finding. The multiple depends on lever and bearing spacing, so it ranks designs before any clearance has been measured.
- **Loads.** For each load case (the model's weight on its ground contacts, the track's pull at a motor's stall torque, a hand's push on each wheel), a linear program balances force and moment on every part and minimises the largest share of its limit any joint carries. The report lists the joints by that share and names every joint loaded along the direction in which only friction holds it. Limits come from a table by joint kind. Until the maintainer has measured them on real parts the table is marked unmeasured, and the check reports the order of the joints and the friction-only ones as notes, not as findings.

numpy and scipy (`linalg.svd`, `optimize.linprog`) become dependencies, imported only by the structure checks, so `lc validate` and the site build do not load them.

Regression models for the structure checks are the versions the maintainer rejected: tank 4 before its axles were held on both sides, and tank 5 at the commits before the horn brace, before the outer rail and before the two-point slide block. Each check has to report the fault on the old version and not on the fixed one.

Not chosen: leaving the checks in the script and adding three commands; a rigid-body dynamics engine; a stiffness or finite-element model; reusing StableLego or BrickSim.

## Consequences

- A new finding stands out, and "done" for a model means no finding without a written reason. Each of the seven models needs a `findings.yaml` written from what its `spec.md` already explains.
- The `verify-model`, `model-design` and `ldraw-spike` skills, `CLAUDE.md` and `docs/design-lessons.md` name `lc check` where they now name a check command of the script; tests import the checks from the package.
- A model's skeleton can be checked for unintended motion, cantilevers and one-sided supports before it is drawn in detail.
- The structure checks assume rigid parts and small displacements. Bending of beams and axles, fatigue, impact and how a child handles the model are still found only on a real build.
- The play and load numbers are as good as the clearances and limits behind them. They rank joints until the maintainer measures a pin's, a bush's and a half bush's pull-off force and a hole's play.
- `0 !LC SLIDE` is one more meta for `lc validate` to check and for the `ldraw-spike` skill to describe.
- `lc` gains numpy and scipy as dependencies.
