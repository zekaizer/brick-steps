# 탱크 2호

## Purpose

Tank 1 with a real turret: a low, wide turret on a turntable that a motor turns a full circle, so children can aim it from a program. The look follows medium tanks such as the Panzer IV: hub as the front hull, turret ring flush with the hull roof, a long single gun.

Published in the gallery on 2026-12-02, before a real build, at the maintainer's request. The open questions below are still open.

## Mechanism

- The lower hull is tank 1's: two large motors side by side drive the front sprockets, and two upright 11 x 7 frames carry the rear idlers and the tracks.
- The hub sits at the front on two 7L beams across the large motors' top holes, turned so that USB faces forward. Its top face (y -150) is the hull roof and stays open.
- Fenders (`fender.ldr`): a 9L rail on each frame's outer holes at y -80 carries a 3 x 11 panel over the track. Two long pins run through frame, rail and panel; the left fender is the right one turned, so it leaves the frame hole that the hull's own pin uses on that side.
- Turret drive: the medium motor (port C) stands with its output up at (0, -110, 240), tied to the frames by two beams per side at y -80. The motor, the four beams and all their pins are a sub-assembly (`turret-motor.ldr`). It goes onto the right frame before the left frame is on, and the left frame then goes onto the pins of the left drive motor and of this sub-assembly together: between two fixed frames no 2L pin can be pushed in, as its ridge goes through no hole. The large turntable (`18938`/`18939`, centre (0, -120, 240), `turntable.ldr`) sits inside the hull with its top face level with the roof. The block of its base fills the opening of a 5 x 7 frame and is held there by six 3L pins from outside; their third modules stand over the hull's frames, 2.2 LDU above them and 2.2 below the turntable top (`ldraw_measure.py gap`). Two 7L beams with holes along Z tie the frame to the hub's rear end.
- The motor's 4L axle rises through the turntable's open centre (radius 30) into a 28-tooth gear lying on the turntable top. Four cross blocks (`6536`) sit on 2L pins in the side holes of the top's centre block, and two 5L posts stand on them on axle pins, axle ends down. A 5 x 7 frame around this block would need 3L pins, whose ends reach 94 from the axis, past the hub's rear face at 90. A 7L beam across the gear is pinned to the gear's side holes and to both posts. The top, the gear and the whole turret are one rigid group that the motor turns directly; `lc check tank-2 --only mechanisms` shows no free motion in the turret and `gears` lists the top and the gear on port C's train. The axle ends at the 7L beam's lower face under an empty hole; `lc check tank-2 --only axles` lists this as touches-only. One motor rotation is one turret turn.
- Turret (`turret.ldr`): its upper part (`turret-top.ldr`) is built on the table and pushed onto two pins in the 7L beam from above. Two 13L beams cross it at z 240 and 280. The front one is pinned to the 7L beam below; both carry the two 9L side walls, the two curved 11 x 3 panels (two pins each) and the 15L gun, which lies between the walls on both beams. A 3 x 3 connector on the gun in front of the 11 x 7 frame roof is the mantlet. The turret is 220 wide and its roof is 100 above the hull roof.
- The hub's buttons keep their room at every turret angle. Everything lower than 40 LDU above the hub's top stays within 86 of the turret's axis, and the hub's rear face is 90 from it. The gun's lower face is 60 above the hub's top. `lc check tank-2 --only access` reports the four buttons clear as drawn and in copies with the turret turned in 15° steps; at 75 to 135° and 225 to 285° the 13L beams and their pins pass exactly 40 above a button.
- `0 !LC TURN` declares the turret. Its only warning is the turntable top against the hub, from the box check: the top is a disc of radius 77 and the hub's rear face is 90 from its centre, so the disc clears it.
- Steering is differential, as in tank 1. The missions are in `missions.yaml`.

## Ports

Declared in `model.mpd` as `0 !LC PORT` lines; `lc validate` checks them.

## Open questions

None of this has been built. To confirm on the real parts:

- **Turret drive.** The 28-tooth gear is the only link between the motor's axle and the turret, and the axle only stops below the 7L beam; check that it does not slip up the axle. Lift the turret by its walls and watch whether the four cross blocks stay on the top's pins and the posts' axle pins stay in the blocks.
- **Button room.** With the turret turned to a side, its 13L beams pass 40 LDU (16 mm) over the hub's buttons. Check that a child's finger reaches the centre button with the turret in any position.
- **Left side frame.** It goes onto six pins at once, three in the drive motor and three in the turret motor's beams. Check that a child can line them up while the turret motor hangs on the right frame only.
- **Turntable mount.** The base is held by six 3L pins in a 5 x 7 frame, and the frame by two pairs of 7L beams to the hub's rear end. It may sag at the back; the medium motor below is not tied to it.
- **Turntable assembly order.** `lc check tank-2 --only insertions` finds no clear way in for the turntable sub-assembly: its two pins go into the hub's rear face along Z, 20 LDU of travel, while the turret motor's output boss (radius 29) already stands in the base's open centre (radius 29.35 at that height). Check on the build how the sub-assembly really goes on; if it has to join the hub before the hub is set down, reorder the steps.
- **Turret motor mount.** The medium motor hangs on its side pins through two beams per side. It sticks out about 45 LDU behind the tracks.
- **Hub deck.** The two deck beams sit on 2L pins in the large motors' top holes; check that the hub does not rock. The turntable frame also pulls on the hub's rear end.
- **Cables.** Port C's cable runs from the rear of the turret motor along the hull to the hub. It must stay below the turret.
- **Motor direction.** "Clockwise" for port C may turn the turret either way when seen from above.
- **Idler axle.** The lower hull is tank 1's. Each rear idler (sprocket 57519 at x ±150, y 0, z 280) is on a 7L axle that turns in one 20 LDU hole of its side frame at x ±70..90; the bushes, the half bush and the sprocket on the line are on the axle (`ldraw_measure.py line tank-2 150 0 280 X`). The sprocket's centre is 60 LDU beyond the frame's outer face, so `lc check tank-2 --only play` reads a lever of 7.0 c (1 + 2 x 60 / 20), where c is the play of an axle in a beam hole. Check on the build how far the idler tilts when the track pulls on it.
- Everything listed for tank 1 (track length, frame rigidity, drive direction) still applies.
- `lc check tank-2 --only overlap` lists the medium motor's output boss against the turntable base and its frame; the boss is inside the base's open centre. Pinned pairs (turntable base and its frame, top and its cross blocks, top and base, curved panels and walls) are listed because their boxes meet.
