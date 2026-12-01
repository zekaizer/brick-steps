# 굴착기 1호

## Purpose

A crawler excavator driven from a Bluetooth gamepad (ADR 0007). Two tracks drive it, the upper body swings on a slewing ring, and the boom lifts. The two sticks map to it the way an excavator's levers do: in drive mode each stick runs one track, in work mode one stick swings the body and the other lifts the boom.

It is meant to cross uneven ground (a rug edge, a sandbox, a book on the floor), so the belly between the tracks stays clear of the ground. It does not need tank 4's height.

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

To be written from the drawing: measured positions, axle heights, the ratio of each gear train and the real clearance.

## Missions

1. 붐 올리기: no gamepad; the boom goes up and down a few motor rotations (port E).
2. 게임패드로 운전하기: each stick's up-down runs one track (A, B as a movement pair, board on D).
3. 게임패드로 일하기: left stick left-right swings the upper body (C), right stick up-down lifts the boom (E).

## Ports

Declared in `model.mpd` as `0 !LC PORT` lines; `lc validate` checks them.

## Open questions

None of this has been built. To confirm on the real parts:

- **Boom at rest.** A mission sets the boom motor's power from the stick, so a stick at rest gives 0 %. Whether the motor holds the boom up at 0 % or lets it sink, and whether the 1:9 reduction is enough to stop it sinking, is only known on the real build.
- **Cables through the slewing ring.** The two track motor cables pass through the turntable's open centre to the hub. They allow only so much turning before they wind up; how far the upper body can turn each way, and whether children need a mark to stop at, is to be found on the build.
- **Gamepad values.** As for tank 3: which way a stick counts up, and the button names, are only known on the real board and controller.
