# Cable and mission cards

After the step that places the hub's devices, a cable card shows which cable goes into which hub port, with the port letters on the hub. After the finished card, mission cards show SPIKE App word blocks, each with a goal, a `SPIKE 앱에서 열기` button that downloads the mission as a SPIKE App project (`missions/<k>.llsp3`, ADR 0006) and a "try changing" question.

## Sub-features

- `cables` lists each device with its port letter (`.port`, class `port-a` and so on) and shows the cables reaching the hub in the 3D view.
- `missions` shows `움직여 보기 k / n`, the mission title, its goal, its word blocks and its `try` line.
- `blocks` shows each word block with its id in `data-block` and its Korean wording from `missions.py`.
- `open-app` (`.open-app`, right after the goal) downloads `missions/<k>.llsp3` under the name `<model name> <mission title>.llsp3`.

## How to get to it (user POV)

- Page through the manual: the cable card follows the step that places the devices, and the missions follow `완성!`.
- Tap `케이블` or `움직여 보기` in the section bar, or use the `목차` dialog.

## Driving it with drive.mjs

Preconditions:

- The model declares hub ports with `0 !LC PORT` and has a `missions.yaml`; `tank-1` has ports A and B and three missions.

- **Cable card.** Open `tank-1/#cables`. Run `node $V/drive.mjs cables-missions --base $U --out .verify/RUN_ID/evidence --slug tank-1`. `#cables` is shown and its `.port` labels read `A B` (`01-cables`).
- **Mission.** Open `tank-1/#mission-1`. `#mission-1` is shown with blocks `when_program_starts set_movement_motors move_for move_for` (`02-mission-1`).
- **Real path.** The journey opens both cards by address. To prove the child's path, use `manual-steps` (pager and contents) or tap `케이블` in `.chapters`.
- **Proof.** The port letters and block ids in the check lines match `model.mpd` and `missions.yaml`. `result.json` is `"ok": true`.

## Gotchas

- A model without ports has no `#cables` card; the journey then reports `cable card exists` as failed rather than skipping it.
- Block wording that has not been compared with the app is flagged by `lc validate`, not by the site; the site shows whatever `missions.py` says.
- Whether a project file opens is decided only by the SPIKE App. The web version (spike.legoeducation.com, browser locale ko-KR, no login) opens one through `프로젝트 열기`, which calls `showOpenFilePicker`: replace that function in the page with one that returns the file, then compare the block lines on screen with the card. The app silently ignores a file without `icon.svg`.
