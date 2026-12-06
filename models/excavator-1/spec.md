# 굴착기 1호

## Purpose

A crawler excavator driven from a Bluetooth gamepad (ADR 0007). Two tracks drive it, the upper body swings on a slewing ring, and the boom lifts. The two sticks map to it the way an excavator's levers do: in drive mode each stick runs one track, in work mode one stick swings the body and the other lifts the boom.

It is meant to cross uneven ground (a rug edge, a sandbox, a book on the floor), so the belly between the tracks stays clear of the ground. It does not need tank 4's height.

Published in the gallery on 2026-12-02, before a real build, at the maintainer's request. The open questions below are still open.

## What makes it recognisable

1. Two long, low crawler tracks, wider apart than the upper body is long from the swing centre to the cab.
2. An upper body on a slewing ring between the tracks, turning as one piece.
3. A long boom rising from the front of the upper body, bent upward in the middle.
4. An arm hanging down from the boom tip.
5. A bucket at the end of the arm, curled in, with teeth on its edge.
6. A cab with large windows at the front left, beside the boom's root.
7. A heavy rounded counterweight at the rear. The hub is that counterweight.
8. Yellow upper body (the 19 x 11 yellow frames) over a black undercarriage.

## Plan

- **Clearance.** Ground at y 62 when a sprocket axle is at y 0, as in the tanks. Between the inner faces of the track frames nothing comes below y 12: at least 50 LDU (20 mm) of clearance, about half of tank 4's 92 and four times tank 1's 13. The track frames and anything outside them stay above y 32 (30 LDU). The tracks and the wheels inside the track loops are the only parts below that.
- **Drive (ports A, B).** Two large motors, one per track, left on A and right on B as in the tanks, so the movement blocks run them as a pair. Preferred: each motor drives its rear sprocket directly, with the rear sprocket raised far enough that the motor body clears y 12 (motor output at about y -40, body y -90..10); the front idler and a road wheel or two keep the ground run flat. A gear drop from a higher motor to a sprocket at y 0 is the alternative; its gears must then meet the clearance rule too. Keep gears out of the tread's width (design lessons, Tracks).
- **Track length.** At most 30 links a side if the shape allows (tank 1 uses 29); never more than tank 4's 37. The owned link count is unknown.
- **Slewing ring (port C).** A large turntable between the tracks. The swing motor (medium) rides on the upper body and its gear meshes teeth that are fixed to the undercarriage, as a real excavator's swing drive does. That way only the two track motors' cables pass through the turntable's open centre, and the hub, swing motor, boom motor and board all turn with the upper body. A 20-tooth gear meshes the 60-tooth ring at 100 LDU from its centre (ldraw-spike).
- **Boom (port E).** A large motor in the upper body lifts the boom through a gear reduction of about 1:9 (two 12:36 stages) on the boom's pivot axle. The arm and the bucket are fixed to the boom in this first model; port F is left free for an arm motor in a later number.
- **Hub.** At the rear of the upper body as the counterweight, top face open (buttons), USB end reachable.
- **Gamepad board (port D).** The LMS-ESP32 v2 on its 5 x 7 frame (`templates/lms-esp32v2-mount.mpd`) on the upper body, clear of the hub's buttons and USB port.
- **Turning parts.** The upper body is a `0 !LC TURN` submodel about the vertical axis through the turntable centre, -180 to 180. The boom with its arm and bucket is a `0 !LC TURN` submodel about its pivot over the range it really moves. The tracks are `0 !LC GROUND`.

## Mechanism

Axes as in the tanks: +X right, -Y up, -Z front; ground (the tread face) at y 62.5 under wheel axles at y 0. The turntable centre is the origin's vertical axis, at y -100.

- **Clearance** (vertices of the drawn parts, `.verify/model-excavator-1/clearance.txt`). Between the track frames' inner faces (x ±70) the lowest point is the drive motors' underside at y 10: 52.5 LDU (21 mm) above the ground, inside the 50 asked for. The track frames and everything outside them, the wheels inside the loops excepted, also stop at y 10 (the upright frames' bottom edge): 52.5 LDU against the 30 asked for.
- **Drive (A, B).** Two large motors side by side with their outputs out at (±90, -40, 220) carry the rear drive sprockets directly, 1:1; the bodies (y -90..10, z 70..250) point forward. A 9L beam between them on their upper through holes (y -80) and three 3L pins tie them. The sprocket sits 40 above the other wheels, so the motors' lower through holes (y 0) are level with the wheel axles.
- **Track frames.** Per side two upright 5x7 frames at x ±70..90 (z -30..110 and 130..270) pinned to the motor's through holes at y -80 and 0, and a 9L beam at x ±90..110, y 0, z -50..130 outside them. The front idler (a sprocket at y 0, z -40) turns in the 9L beam alone, like tank 4's; the road wheel (a 36-tooth gear at y 0, z 100) turns in the 9L beam, the front frame and the motor's own hole. The 9L beam stops short of the sprocket's arc: a 15L beam's end reached into the tread there. Every wheel sits at x ±150 between a half bush and a bush on its 20 LDU hub.
- **Tracks.** 28 links a side, 56 in all, around the front idler (0, -40), the drive sprocket (-40, 220) and the road wheel (0, 100): an 834.3 LDU loop, so links of 30 leave 5.7 LDU of slack. The ground run is z -40..100 (contact patch z -45..108 with the tread). Generated by `scripts/gen_tank_rhombus_track.py --wheels="0,-40 -40,220 0,100" --links 28`.
- **Slewing ring.** The large turntable lies upside down: the toothed top 18938 is fixed below, its block in a 5x7 frame at y -90..-70 that two 3L pins per side tie to the front frames (z ±20, y -80); the base 18939 turns above in a second 5x7 frame at y -130..-110, which eight pins join to the yellow 19x11 deck (y -150..-130). The open centre (radius 30) stays free for the two track motors' cables.
- **Swing (C).** The medium motor stands output up on the deck at (-100, z 0..-150 forward), its back face on three pins. A 4L axle with a stop runs from inside the motor down through the deck to a 20-tooth gear at y -120..-100, 100 from the centre, on the fixed 60 teeth: 1:3, three motor turns swing the upper body once. A half bush under the deck holds the axle up; the stop under the gear sits 8 LDU above the motors and frames as it sweeps over them.
- **Boom (E).** The large motor lies on the right of the deck (x 150..210, z -90..50, output -X at y -200, z 20), pinned down through its bottom face. Three axles along X at y -200 in six standing 3x3 connector blocks: the motor's 5L axle (z 20, x 50..150) runs from the motor's output through a block at x 100 to a 12-tooth gear held by a half bush, the idler (z -40) carries a 36 and a 12, the pivot (z -100) a 36: 12:36 twice, 1:9. Nothing on the motor's axle is left of x 50, so the plug room in front of port B (x 20..60) stays free: `access` reports it clear, with the half bush and the axle's end touching its edge (0.0 LDU). One motor rotation turns the boom 40°. The deck ends under the middle of the pivot row's three blocks (x -40, 40, 100), so each stands on one deck pin; 7L beams on their side holes at y -160 tie them to the rows behind (x 20: the blocks at x 40; x 120: the three blocks at x 100), and a 7L beam under the deck's front edge (y -120, z -120) hangs on long pins in the front holes of the blocks at x ±40. `joints` finds no hinge left in the gearbox.
- **Boom, arm, bucket.** Bent 9L beams (7 + 3 holes, 53.13°): two on the pivot axle at x ±20 rise 69.39° in the drawn pose, two outer ones at x ±40 run on at 16.26° and bend down at the tip; the arm (two more at x ±20) hangs straight down from that tip on three pins a side. The bucket is a 7x3 curved panel with T-beams on both rails and L-beams that carry the arm's two 12L axles. Its three teeth sit on a 5L axle 20 below the lip (bucket frame), locked in the axle holes of two cross blocks that hang on pins in the lip's holes at x ±40, so the teeth cannot swing (`joints` finds no hinge in the bucket). `0 !LC TURN` turns the boom about the pivot from -53° (the teeth on the ground, 246 in front of the turntable and 145 in front of the tracks) to +20° (the first section upright). Nothing stops the boom beyond that; the program has to.
- **Hub, board, cab.** The hub lies across the rear (x ±110, z 50..190, top y -230) on six pins as the counterweight: ports A, C, E face the rear, B, D, F the front, USB the right side behind the boom motor. The gamepad board stands on edge behind the cab at x -199..-150, z 10..150, its frame on two pins in the deck. The cab is the swing motor with a black 7x3 curved panel as its left wall and the windscreen on a 2x8 Technic plate atop the board's frame, its roof at y -286.
- **Balance** (`lc check excavator-1 --only balance,balance-motion`, rough weights, about 608 g and 263 parts). As drawn the centre of gravity is 30 LDU inside the track contacts. Through the boom's range (-53..20°) and the upper body's whole turn, 168 poses 15° apart, it stays inside, at least 28 LDU from an edge (boom at -53°, upper body at 15°). The drive motors at the rear put the undercarriage's own centre at z 145; the hub at the rear of the upper body still leaves the whole forward of that.
- **Size.** About 410 wide, 680 long with the bucket and 420 tall with the boom raised as drawn.

## Missions

1. 붐 올리기: the boom goes up one motor rotation (40°) from the bucket on the ground and back down (port E).
2. 게임패드로 운전하기: each stick's up-down runs one track (A, B as a movement pair, board on D).
3. 게임패드로 일하기: left stick left-right swings the upper body (C), right stick up-down lifts the boom (E).

## Ports

Declared in `model.mpd` as `0 !LC PORT` lines; `lc validate` checks them. A and B are declared in the drive motors' sub-assembly, below the turntable; C and E in the upper body, which holds the hub; D in the board's sub-assembly. The manual's cable card shows only the devices in the hub's submodel and its direct sub-assemblies, so it shows C, D and E and not the two drive motors.

## Open questions

None of this has been built. To confirm on the real parts:

- **Boom at rest.** A mission sets the boom motor's power from the stick, so a stick at rest gives 0 %. Whether the motor holds the boom up at 0 % or lets it sink, and whether the 1:9 reduction is enough to stop it sinking, is only known on the real build.
- **Boom direction and stops.** Which way ↻ on port E moves the boom, and so whether mission 1 lifts or first presses the bucket into the floor, is not known; nothing stops the boom above +20°.
- **Cables through the slewing ring.** The two track motor cables pass through the turntable's open centre to the hub. They allow only so much turning before they wind up; how far the upper body can turn each way, and whether children need a mark to stop at, is to be found on the build. Ports A, C and E sit on the hub's rear face, so the left drive motor's, the swing motor's and the boom motor's cables run round the hub; the board's cable leaves its socket at the frame's bottom edge and has to reach D on the hub's front face.
- **Swing gear.** The 20-tooth gear meets 10 of the 60 teeth's 15 LDU; its axle is held by the deck and the motor only. Check that the gear does not climb the teeth under load.
- **Upside-down turntable.** The upper body's weight hangs on the clip between the two halves in the opposite direction from the way LEGO uses them; check that the halves stay together and turn freely.
- **Port B plug.** The half bush and the end of the boom motor's axle touch the edge of the room `access` keeps for a plug in front of port B (0.0 LDU). The room is an estimate; check that the plug goes in.
- **Gearbox blocks.** Each block under the boom's pivot axle stands on one friction pin, and a beam on its side or under the deck's edge keeps it from turning; check that the pivot row does not lean when the boom lifts.
- **Gear faces.** In the boom gear train the two 36-tooth gears lie in neighbouring layers and overlap the next axle's 12-tooth gear face to face; check for rubbing.
- **Road wheel and idler.** The 36-tooth road wheel stands in for a sprocket and its tips reach 2 LDU into the links' guides in the drawing; the front idler turns in a single 9L beam. Each front idler (sprocket 57519 at x ±150, y 0, z -40) is on a 5L axle that turns in that beam's hole at x ±90..110, engaged 19.5 LDU; the bushes, the half bush and the sprocket on the line are on the axle (`ldraw_measure.py line excavator-1 150 0 -40 X`). The sprocket's centre is 40 LDU beyond the beam's outer face, so `lc check excavator-1 --only play` reads a lever of 5.1 c (1 + 2 x 40 / 19.5), where c is the play of an axle in a beam hole. Check on the build how far the idler tilts when the track pulls on it.
- **Link count.** 28 links a side, 56 in all, fewer than tank 1's 58; the set's count is still unknown.
- **Cab and roof.** The windscreen's rear edge sits on four studs of a 2x8 plate on top of the board's frame, at its rear left corner, and reaches 120 LDU forward over the swing motor without other support. Three of the four studs meet the windscreen's underside walls and tubes (6.0 to 6.9 LDU from the stud's centre, as under a 2x4 brick); the fourth stands in an open pocket. Check that it holds and does not tip forward. `lc check excavator-1 --only joints` reports it floating: it looks for the stud's mating face at the bottom of the windscreen's whole box, which the curved glass takes 24 LDU below the rear edge.
- **Bucket.** It is held by two 12L axles through the arm and two L-beams, with half bushes outside; check that the bucket does not twist on them. Each cross block under the lip hangs on one friction pin; check that the teeth stay put when they dig. The teeth point forward because a fixed arm cannot reach the ground with the bucket curled back (design lessons).
- **Gamepad values.** As for tank 3: which way a stick counts up, and the button names, are only known on the real board and controller.
- `lc validate` warns that the swing axle runs into the fixed turntable at 30°: the box check sees the turntable as a square of half-width 77, while the axle stays 100 from the centre beside its teeth. `lc check excavator-1 --only overlap` also lists the turntable halves, which nest by design, the gears in mesh and the parts in a frame's open centre; casting rays through the parts' triangles finds no other shared material.
