# 7. Gamepad missions through the LMS-ESP32 board

Date: 2026-11-29

## Status

Accepted. Changes ADR 0003, which kept the LMS-ESP32 board out of children's missions.

## Context

Tank 3 carries an LMS-ESP32 v2 board on a hub port so that a Bluetooth gamepad (a PlayStation controller) can drive it. ADR 0003 left the board out of missions because its programs were Pybricks programs.

With the vendor's "BluePad32 LPF2 for SPIKE3" firmware the board needs no Pybricks. The hub sees it as a colour sensor, and the firmware packs the gamepad's state into the sensor's raw red, green and blue values, 16 bits each:

- red: d-pad × 256 + buttons (Bluepad32 bits: ✕ 1, ○ 2, □ 4, △ 8, L1 16, R1 32, L2 64, R2 128);
- green: left stick y × 256 + left stick x;
- blue: right stick y × 256 + right stick x.

Each stick axis is a byte, 128 at rest, with y growing downwards. Until a gamepad pairs, and after it drops out, the firmware sends 0 on all three colours, which reads as both sticks pushed fully up and left. The SPIKE App reads the raw values with the "센서 추가메뉴" extension's `원시 빨강/초록/파랑` block on the stock firmware. The vendor publishes a word-blocks template whose `bluepad` My Block unpacks them into variables; it takes the high byte with `round(x / 256)`, which is one too high whenever the low byte is 128 or more, as it is with a stick at rest.

A My Block exists only in the project that defines it. Every mission is already its own project file (ADR 0006).

## Decision

- **A gamepad My Block in every gamepad mission.** A mission that reads the gamepad calls the My Block `게임패드 (포트)`. Its project file carries the definition with it, so no template is needed.
- **Child-sized values in Korean variables.** The My Block sets `왼쪽위아래`, `왼쪽좌우`, `오른쪽위아래` and `오른쪽좌우` from -100 to 100, pushing up or right being positive, with a dead zone of ±5 so that a stick at rest gives 0 (how far a real controller drifts at rest is to be checked on the build); and `엑스`, `동그라미`, `네모`, `세모`, `L1`, `R1`, `L2` and `R2` as 0 or 1. The high byte is taken with `버림` (floor), not with rounding. When raw green and blue are both 0 the My Block sets all four sticks to 0, so a tank with no gamepad stands still; one stick held fully up and left still reads, because the other stick then is not 0. Missions use the variables directly as speeds.
- **Validation.** `lc validate` checks that a mission's `게임패드` block reads a port declared with the board, and that a mission using the gamepad variables calls the My Block.
- **Firmware is the adult's job.** Flashing the board and pairing the gamepad are written in the model's `spec.md`, not in the missions.

## Consequences

- Children drive tank 3 from a gamepad with a mission of three blocks and can open the definition to see how the numbers are read.
- The meaning of the colours belongs to the vendor's firmware. A firmware that packs them differently breaks every gamepad mission; the encoding is recorded in the `ldraw-spike` skill.
- Gamepad missions need blocks from the app's extensions (이동 추가메뉴, 모터 추가메뉴, 센서 추가메뉴), which the project file lists so that the app loads them.
- Whether the sticks' directions and the controller's buttons come out as described is only known on the real board and controller.
