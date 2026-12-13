# 탱크 3호

## Purpose

Tank 2 driven from a Bluetooth gamepad. An LMS-ESP32 v2 board on port D pairs with the gamepad and passes its sticks and buttons to the hub, so the tank drives and turns its turret by remote control while the hub keeps its stock firmware and the SPIKE App.

Published in the gallery on 2026-12-02, before a real build, at the maintainer's request. The open questions below are still open.

## Mechanism

- Everything from tank 2: hub at the front, two large motors on A (left) and B (right), the turret on the turntable turned by the medium motor on C, which is built with its mount as a sub-assembly and goes onto the right frame before the left frame is on. The turret is tank 2's: pinned to the turntable top as one rigid group, with the gun 60 LDU above the hub so the hub's buttons stay clear at every turret angle.
- The board stands at the rear, like a stowage box: a 5 x 7 frame is pinned upright to the turret motor's two rear holes (z 390), and the board sits on the frame's four corner holes with axle pins: each pin end is in the frame, the axle end goes back through the board, and a bush on it clamps the board. Its components face backwards. The frame's top (y -150) stays 60 below the gun and 64 behind the turret's lowest parts, so the turret still turns a full circle.
- The board runs Anton's Mindstorms' "BluePad LPF2" firmware (already installed on the maintainer's board). It pretends to be a SPIKE colour sensor and packs the gamepad's sticks and buttons into the sensor's raw red, green and blue values.

## Remote control program

The missions drive the tank from the gamepad (ADR 0007): each gamepad mission's project carries the `게임패드` My Block, which reads the board on port D and sets `왼쪽위아래`, `오른쪽위아래`, `오른쪽좌우` and the other stick and button variables. 게임패드로 운전하기 drives each track from its own stick; 달리면서 포탑 돌리기 drives straight from the left stick and turns the turret (motor C, 모터 추가메뉴 power block) from the right stick's sideways value.

Before the first run an adult flashes the board with "BluePad32 for Spike3" (firmware.antonsmindstorms.com) and pairs the gamepad once the board is powered from the hub (a PlayStation 4 controller: hold Share and PS).

## Ports

Declared in `model.mpd` as `0 !LC PORT` lines; `lc validate` checks them.

## Open questions

None of this has been built. To confirm on the real parts:

- **Board mount.** The frame hangs on two pins in the medium motor's rear end. The board's weight is far behind the motor's side pins; it may tip the motor. The bushes grip about 16 LDU of each axle pin's axle end behind the board; check that they hold it.
- **Cable.** The board's LPUP cable leaves its lower long edge and has to reach port D at the hub's side, past the turret motor and the turntable mount.
- **Gamepad values.** Which colour holds which stick and the button bits come from the firmware source; that pushing a stick up gives a positive `위아래`, and that ✕ ○ □ △ come out as named, is only known on the real board and controller. If a track runs backwards, swap the sign in the My Block or swap the motor pair.
- **Turret speed.** The turret motor runs at the right stick's full power (up to 100%); check that the turntable is not too fast to aim.
- **Power.** The board draws from the hub's port; with three motors running, check that the hub's battery keeps it alive.
- Everything listed for tank 2 still applies.
