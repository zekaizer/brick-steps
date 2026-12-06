# Design lessons

What building models has taught us, so the next model does not relearn it. The `model-design` skill reads this file before a design starts and adds to it when a session ends.

## How this file is kept

- **When.** At the end of every session that created or changed a model, and whenever a real build contradicts the model.
- **What goes where.**
  - A measured number or a part's frame (hole positions, axes, sizes) goes into the `ldraw-spike` skill's tables, not here.
  - A rule about how to design (what to check, what tends to go wrong, a pattern that works) goes here.
  - Something unknown about one model goes into that model's `spec.md` under open questions.
- **Form.** One entry per lesson under the matching heading: the lesson as an instruction, then why, in a sentence or two. Name the model and date it came from. Mark a lesson that only the drawing supports as `unverified`; change it to `built` once a real build confirms it, and delete or rewrite it when a build contradicts it.
- **Size.** Merge entries that say the same thing. When a lesson becomes a check a tool performs, replace it with a pointer to the tool.

## Measuring and tables

- **Check a table entry against the geometry the first time a design depends on it.** The beam row in the `ldraw-spike` skill said thick beams have holes along X; the part files say Y. The rounded beam end is a cylinder along Y, which settles it. (tank-1, 2026-11-22, verified against the library)
- **A box overlap is a question, not an answer.** `ldraw_measure.py overlap` reported each motor against its side frame; `slice` showed the motor body stops 20 LDU short there and only the output boss is that thick. (tank-1, 2026-11-22)

## Motors and hub

- **Keep structure away from a motor's output face.** The large motor's output boss is a disc of radius 29 that stands 20 LDU proud. Pin frames to the holes at z 80 and 120, behind the boss. (tank-1, 2026-11-22, unverified)
- **Leave the hub's top face open.** The buttons and the light matrix are there, and a child has to reach them to start a program. Put a turret or a sensor mast next to the hub, not on it. `ldraw_measure.py access SLUG` checks the room above each button (verify-model skill). (tank-1, 2026-11-22)
- **Put a port device in the hub's submodel or in a sub-assembly placed directly in it.** The manual's cable card lists those devices and no others. Tank 2's turret motor first had to stay in the main model, and from 2026-11-27 it is its own sub-assembly again. (tank-2, 2026-11-22)
  When the hub turns with an upper body and motors stay below it, as on excavator 1, the drive motors cannot be in the hub's submodel: their cables are missing from the card until the card can follow devices across submodels. (excavator-1, 2026-12-01)
- **Stand a medium motor output up when its axle has to go down.** Its back face has pin holes to sit on a deck and the drive hub runs through the motor, so an axle pushed in from below turns with it and the output boss stays free on top. Excavator 1's swing motor drives its gear under the deck this way. (excavator-1, 2026-12-01, unverified)
- **Build a motor and the pins beside it before it goes between two frames.** Once both frames stand, a pin between the motor and a frame has no room to be pushed in. Make the motor and its mount a sub-assembly that is lowered in, and push the last pins through the frames from outside. `ldraw_measure.py assembly` reports the trapped pins as pin-blocked. (tank-2, 2026-11-27, unverified)
- **The hub's height sets the hull roof.** On its motors the hub's top is at y -150, so anything that turns above it starts there. Sink a turntable into the hull with its top face level with the hub's top, rather than stacking it on top. (tank-2, 2026-11-22, unverified)
- **Draw motors without their cable when the cable is not the point.** The cabled part has a rigid coil that sticks 160 LDU out of the model. (tank-1, 2026-11-22)

- **A motor's output is across its body, so decide early where the body goes.** To turn an axle that lies along the fuselage, stand the motor on end, or lay it flat and turn the drive with a pair of bevel gears. Plane 1 lays both flat: the gun motor output down, the fan motor output up, which keeps them below the cockpit and the engine pods. (plane-1, 2026-11-26, unverified)
- **A turret beside the hub still swings over it.** Keep every part that sweeps over the hub, the gun included, 40 LDU above the hub's top, and keep the turret's lower parts inside the circle that clears the hub. Tank 2's gun ran 20 LDU over the centre button. `ldraw_measure.py access` checks only the pose as drawn, so check other turret angles in a turned copy of the model. (tank-2, 2026-12-02)
- **Plan around the hub's buttons, USB port and used sockets.** `ldraw_measure.py access SLUG` checks the room each one needs (verify-model skill). (plane-1, 2026-11-26)
- **Estimate the balance before placing the wheels.** Add up rough weights (hub 155 g, large motor 55 g, medium motor 38 g, beams about 0.23 g a hole) along the length. Once the parts are placed, `ldraw_measure.py balance` and `balance-motion` (with turning sub-assemblies through their ranges) do the sum (verify-model skill). Plane 1's main wheels were first 35 LDU behind the estimated centre of gravity and were moved to 55. (plane-1, 2026-11-26, unverified)
- **Leave room behind a motor for its cable.** The cable leaves the rear end straight back. Plane 1's gun motor had 20 LDU to the hub until it was raised above the hub's top. (plane-1, 2026-11-26, unverified)

## Tracks

- **Choose the wheelbase from the link pitch, then find holes for it.** A loop is 2 × wheelbase + 10 links around the sprockets, so it closes exactly only when the wheelbase is a multiple of 15 LDU. Holes on the 20 LDU grid give that only at multiples of 60. The tank's 280 LDU needs 28.8 links and gets 29, slightly loose. `ldraw_measure.py tracks` reads the loop, links and slack back from the model after every change. (tank-1, 2026-11-22, unverified)
- **Keep everything but the track's own wheels out of the tread's width.** The 96 LDU links reach 30 LDU past the sprocket on each side and in towards every wheel's axle. `ldraw_measure.py tracks` reports a part inside the links as `IN BAND`. (tank-1, tank-4, 2026-11-22 and 2026-11-28)

- **A track that wraps more wheels needs more links.** Every wheel off the straight line between two sprockets lengthens the loop; tank 4's trapezoid needs 37 links a side against tank 1's 29. Count the owned links before choosing the shape. `scripts/gen_tank_rhombus_track.py` wraps any convex set of wheels. (tank-4, 2026-11-22, unverified)
- **Let a sprung road wheel take up the slack.** Choose one link more than the loop needs and let a rubber band press a road wheel into the ground run. The band needs an anchor below the arm, so it only fits a hull that reaches down to the ground run. (tank-4, 2026-11-22, unverified)
- **Measure the clearance between the tracks, not only under them**, with `ldraw_measure.py clearance SLUG between` (verify-model skill). A tank that climbs needs its belly above the step as well as its tracks; tank 4's motors first hung 12 LDU above the ground between the tracks. Put the motors high on the rear sprockets, as tank 1 has them on its front ones, and hang the ground run's wheels from beams below the frames. (tank-4, 2026-11-28, unverified)
- **Space a wheel's bushes from its hub, not from its box.** The sprocket 57519 is 36 wide at the rim but 20 at the hub, so bushes placed against the box left every sprocket in tanks 1 to 4 sliding 8 LDU each way, and the gear-play findings were written off as track play. `ldraw_measure.py profile PART` gives the hub; the `axles` check's gear-play is a fix, not a note. (tank-1 to tank-4, 2026-11-29, found by the maintainer)
- **Drive the sprocket's own axle, not a gear beside it.** A gear stage between the frame and the track runs into the links. (tank-4, 2026-11-28)
- **Wheels of one track can run into each other.** `ldraw_measure.py tracks` reports rims closer than 20 LDU and `INTERFERE` when they overlap; tank 4's road wheel first sat 89 LDU from the rear sprocket, whose radii add to 98. (tank-4, 2026-11-28)
- **Put the rear ground wheel behind a raised drive sprocket to stop a wheelie.** Tank 4's ground run ended under its centre of gravity's rear side, 42 LDU away, and its nose lifted when it pulled away. Tank 5's rear wheel sits 80 behind and 80 below the drive sprocket (rims 11 LDU apart), which stretches the ground run from 200 to 360 LDU and the margin to 177; the rhombus needs 42 links a side. (tank-5, 2026-12-06, unverified)
- **Tension a track by sliding the wheel at the end of the run that goes slack, held on both sides.** With the drive sprocket at the rear, running backwards pushes the slack into the short run below the sprocket; a sprung front idler sits on the tight side and gives way, and a pin or shoe pressing the links from one side neither rolls nor stays on the track's centre. Tank 5 slides its rear wheel back instead: the wheel's axle and a second axle 60 LDU ahead of it (clear of both sprockets' rims) join the inner and outer bearing beams into a U-shaped carriage, cross blocks 42003 on axle pins slide it on two guide axles, and a rubber band inside the track pulls it back. A rubber band stays inside the tracks. (tank-4, tank-5, 2026-12-07, unverified)
- **Raise a drive sprocket by 40 and run the road wheel in the motor.** With the large motor's output at y -40 its lower through holes sit at y 0, level with the other wheel axles, so the road wheel's axle turns in the motor's own hole and the motor body stays 52 LDU off the ground. Only some wheelbases close near a whole link count on the 20 LDU grid; search them with a short script over the generator's perimeter instead of trying shapes by hand. Excavator 1 needs 28 links a side. (excavator-1, 2026-12-01, unverified)

## Moving parts

- **Build each part group that turns as its own sub-assembly, and declare it.** Then `lc validate` turns it through its range and checks the floor (`0 !LC TURN`, `0 !LC GROUND`, ldraw-spike skill); it is also the natural callout for children. (tank-1, 2026-11-22)

- **Look for overlaps at 0° yourself.** The turn check skips pairs that already touch at 0°, as joints. Tank 2's turntable top cut 7 LDU into the hub from the start, and only `ldraw_measure.py overlap` showed it. (tank-2, 2026-11-22)
- **A turntable is both bearing and drive.** Its open centre lets a motor below drive the turret straight through an axle and a 28-tooth gear, with no gear mesh to guess. (tank-2, 2026-11-22, unverified)
- **Pin the turret to the turntable top, not only to the drive gear.** The top 18938 has pin holes only in the sides of its centre block; a 5 x 7 frame laid around the block takes them, as another holds the base. Tank 2's top was joined to nothing but its base, so the turret rode on the gear and the top turned only by friction. `ldraw_measure.py gears` lists the top on the motor's train once it is pinned. (tank-2, 2026-12-02, unverified)
- **Expect turn warnings around round parts.** The box of a turntable's disc sweeps corners the disc never reaches; compare the radius with the distance by hand and write the result in `spec.md`. (tank-2, 2026-11-22)
- **Turn the large turntable upside down to swing from above.** With the toothed top below, fixed, and the base above, a motor that rides on the turning body drives a gear on those teeth, and the turntable's centre stays free for cables. A 5 x 7 frame holds each half's block (measurements in the `ldraw-spike` tables). (excavator-1, 2026-12-01, unverified)
- **Draw a turning body with everything on it in the pose it turns in.** The turn check of the upper body uses the boom as drawn; excavator 1's bucket first hung below the tracks' top and hit them at 135°. Draw the boom raised so the bucket clears the tracks, and turn the boom's own range from there. (excavator-1, 2026-12-01)
- **A fixed arm cannot both hang down and reach forward.** Lowering the boom swings a hanging arm and its bucket back towards the tracks; with the teeth curled back, excavator 1's bucket reached the ground only under its own nose. Its teeth point forward, so the bucket meets the ground 145 LDU in front of the tracks. An arm motor (a later number) removes the trade. (excavator-1, 2026-12-01, unverified)

## Pins and holes

- **Put gears and an arm between their bearings before the axle goes through.** A gear or a boom foot placed after its axle has to slide along it past the bearings, which `assembly` reports as no-slide or the 3D view as blocked. Excavator 1's boom foot and each stage of its gear train stand between the connector blocks one step before their axle. (excavator-1, 2026-12-01)
- **Lock what sits on an axle in an axle hole of the part it belongs to.** An axle in round holes turns, and the teeth, gears or arms on it turn with it. Excavator 1's bucket teeth swung on an 11L axle in the bucket's L-beams until two cross blocks on the lip's own pins took the axle in their axle holes. `ldraw_measure.py joints` reports such a group as a hinge. (excavator-1, 2026-12-02, unverified)
- **Run `ldraw_measure.py pins` after every change.** Two pins drawn in one hole look fine in a picture, and `overlap` skips connectors. Plane 1 had 16 such pairs before the check existed. (plane-1, 2026-11-26)
- **Hold every gear from both sides.** A bush, a half bush, a beam face, an axle connector, an axle with a stop, or pins through the gear's own holes into the part beside it. On a vertical axle the stop goes under the gear, or it slides off. A gear or pulley on the end of an axle has nothing in front: give the axle one more stud and a bush, as plane 1's gun and fan intakes now have. `ldraw_measure.py axles` reports a gear with no stop as `gear-free` and a gap to the stop as `gear-play`. (plane-1, 2026-11-27, unverified)
- **Check the holes a turned copy lands on.** A sub-assembly turned 180° for the other side puts its pins at mirrored positions; tank 2's left fender met the hull's own pin in one frame hole. (tank-2, 2026-11-27)
- **Hold an axle that turns in a beam from both sides of the beam.** The bushes and the wheel on the outside go with the axle when it slides, so they only stop it one way; something has to sit against the beam's other face too. Every idler of tank 4 had nothing inside its beam, and the road wheel's beam lay against the frame wall, so only the track kept them on. A half bush inside the beam holds an idler; where a wall leaves no room, put the axle through a hole of the wall as well and the bush behind it. `ldraw_measure.py axles` reports such an axle as `axle-free`. (tank-4, 2026-12-06, unverified)
- **Do not hold a loaded axle with a half bush on its end.** On the maintainer's tank 4 a yellow half bush on an axle's end came off. Capture the axle between fixed faces, end it in an axle hole of a part pinned to the frame, or use an axle with a stop (`model-design` skill, Making the body rigid). (tank-4, 2026-12-06, built)
- **Make sure an axle reaches into each bearing, not just to its face.** Plane 1's gun axle was 10 LDU short of entering its rear T-beam; two axles joined by an axle connector reach it. `ldraw_measure.py axles` reports an axle that only meets a face as `touches-only`. (plane-1, 2026-11-27)
- **Join a stack of beams with one long pin through all of them, or with pins at different holes for each joint.** Two short pins at the same hole meet inside the middle beam. The same holds for three rails side by side: one 3L pin through all three. (plane-1, 2026-11-26)

## Frames and long bodies

- **Join frames end to end with posts into the hub, not with pins alone.** A post pinned to the hub's end face 60 LDU higher gives the joint a lever arm. Pins that all sit on one line are a hinge: `ldraw_measure.py joints` reports it. (plane-1, 2026-11-26, unverified)
- **Hold every wheel axle at both ends with beams inside the track loop.** The links of 57518 cover x ±102..198, but seen from the side the loop is empty inside, so a beam at x ±180..200 joining wheel centres stays clear of them as long as it keeps about 20 LDU from the run (`tracks` reports a part in the tread band). Give each beam two axles that the inner structure holds, its wheel's and a tie axle through a free frame hole, with a stop inside the frame and a bush on the outer end; that bush is all that stands past the links. Tank 5's first outer frame outside the links made it 160 LDU wider and put axle connectors and a tensioner on the outside; the maintainer asked for nothing to stick out. (tank-5, 2026-12-06, unverified)
- **Brace with 3-4-5 triangles; a rectangle of pins is not a structure.** Two holes 60 and 80 apart on the 20 LDU grid are 100 apart, holes 0 and 5 of a beam turned `beam 4 down 3 back` (ldraw-spike rotation table). Tank 5's horn beam, front post and such a brace make a 60-80-100 triangle; the maintainer rejected beams that only join end to end as one-dimensional. A diagonal's bounding box is large, so `overlap` lists it against neighbours it does not touch; `tracks` and the other checks use its real geometry. (tank-5, 2026-12-06, unverified)
- **Close a beam that reaches past its frame into a rectangle.** Tank 4's horn beams were pinned to the frame at one end and reached 100 LDU forward to the horn idler, which the track pulls on. An upright post from the horn beam down to the outer beam, in front of the frame, makes frame, horn beam, post and outer beam a rectangle; putting the post on the front idler's axle also gives that axle a second bearing. (tank-4, 2026-12-06, unverified)
- **Find the hole grid two parts share before choosing where a motor sits.** The 11 x 7 frame's side holes are 40 apart and a motor's are 40 and 120 apart, so only one position along the frame lines up. (plane-1, 2026-11-26)
- **A beam that crosses another shares one hole with it.** `ldraw_measure.py joints` reports it as a hinge held by a single joint; give it a second pin with a T-beam, a bent beam or a rib. (plane-1, 2026-11-26, unverified)
- **A frame's box includes its open centre.** `overlap` lists everything standing inside the opening; that is expected. (plane-1, 2026-11-26)

## Looks

- **Skin the frame before showing a draft.** Plane 1's first drawing was 131 parts of frames and stilts and read as a skeleton. (plane-1, 2026-11-26)
- **Give a wing a round leading edge, a taper and a different tip.** A flat perforated frame, and a deck of equal beams, both read as a board. Plane 1's wings became wings with an 11 x 3 curved panel laid lengthwise as the leading edge, a trailing edge stepping forward towards the tip and azure tips on a black wing. (plane-1, 2026-11-26)
- **Choose beam lengths by colour.** Each beam length comes in one colour in these kits (11L magenta, 7L and 13L azure, 9L and 15L black). Pick the lengths that give the colours you want, then place the ribs that hold them; plane 1's first wing had magenta stripes wherever an 11L was needed. (plane-1, 2026-11-26)
- **Fill an open frame with a part that fits its opening.** A 5 x 3 H-beam fills the 5 x 7 frame's opening and turns it into a solid fin. (plane-1, 2026-11-26, unverified)
- **Use a real photo as the checklist.** Comparing renders from several angles with photos of the real aircraft showed what was missing: canopy, intakes, fins at the tailplane tips, stores, an offset nose wheel. (plane-1, 2026-11-26)
- **Hang panels on holes a motor already has.** The curved 11 x 3 panel's two rails are one beam apart sideways and 40 apart in height, the same as a motor's side holes, so it fits a motor's flank with no adapter. (plane-1, 2026-11-26, unverified)
- **Carry a wide wing through the body.** A 19 x 11 frame under the fuselage, pinned through the middle frame into the hub, takes both wings' root rows and spreads the bending over many pins. (plane-1, 2026-11-26, unverified)

## Kits

- **Count electronics per set before choosing kits.** One 45678 has a single large motor; a two-motor drive needs two sets or the 45681 expansion. (tank-1, 2026-11-22)
- **Look a small part up before using it.** The 2L friction pin in these sets is 61332, not 2780. The plain pin 3673 is only in 45681. (tank-1, 2026-11-22)

## Instructions for children

- **Give a large repeated surface its own sub-assembly and at most ten parts a step.** Plane 1's wing deck was one step of 39 parts; as a sub-assembly per side, a row or two per step, it is 12 readable steps. (plane-1, 2026-11-26)
- **Build mirrored halves in the same step.** Left and right frames, sprockets and tracks go on together, so the child sees the symmetry and the step count stays low. (tank-1, 2026-11-22, unverified)
