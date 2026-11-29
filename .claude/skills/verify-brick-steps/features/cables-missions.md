# Cable and mission cards

After the step that places the hub's devices, a cable card shows which cable goes into which hub port, with the port letters on the hub. After the finished card, mission cards show SPIKE App word blocks, each with a goal, a `SPIKE 앱에서 열기` button that downloads the mission as a SPIKE App project (`missions/<k>.llsp3`, ADR 0006) and a "try changing" question.

## Sub-features

- `cables` lists each device with its port letter (`.port`, class `port-a` and so on) and shows the cables reaching the hub in the 3D view.
- `missions` shows `움직여 보기 k / n`, the mission title, its goal, its word blocks and its `try` line.
- `blocks` shows each word block with its id in `data-block` and its Korean wording from `missions.py`.
- `open-app` (`.open-app`, right after the goal) gives `missions/<k>.llsp3` under the name `<model name> <mission title>.llsp3`. Where `navigator.canShare` accepts the file (Safari on iPad), manual.js fetches it when the page opens, shows `.open-hint` ("‘파일에 저장’에서 SPIKE 폴더를 골라요. SPIKE 앱을 열면 있어요.") and a tap opens the share sheet; elsewhere, or after a failed share, the link downloads it. On the iPad the share sheet does not list the SPIKE App and the app has no URL scheme; a project saved into the SPIKE folder in Files shows in the app's list. Headless Chromium has no share sheet: replace `navigator.canShare` and `navigator.share` in an init script to see what a tap hands over.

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
- Whether a project file opens, and what its blocks say, is decided only by the SPIKE App. Check it in the Korean web version as below; the app silently ignores a file without `icon.svg`.

## Checking missions in the SPIKE App (Korean web version)

The reference for every mission block, its Korean words, its opcode and its slots, is the SPIKE App 3 web version at https://spike.legoeducation.com with the browser language set to Korean (`ko-KR`). Do not take wording from memory, from an English screen, from other projects or from the app's JS bundle alone. The web version needs no login; its words matched the iPad app's photos for every block compared so far.

- **A mission's project.** After changing `missions.yaml`, `missions.py` or `spike_project.py`:
  `uv run python $V/mission-projects.py .verify/RUN_ID/projects SLUG...` writes each mission's `.llsp3` with the build's own code and the lines its card shows (`expected.json`). Then `node $V/spike-app.mjs open .verify/RUN_ID/projects --out .verify/RUN_ID/evidence/spike-app` opens each one through `프로젝트 열기` and compares the block lines of the mission's stack (the one under its hat), top to bottom, with the card's. A variable or other reporter in a slot is part of the line of the block that holds it. Any other stack must be a My Block definition (`게임패드 포트 정의하기`, ADR 0007); it is listed as `with ...` and kept in `result.json` as `definitions`. Direction icons (↑ ↓ ↻ ↺) are images: check them in the screenshots.
- **A new block.** `node $V/spike-app.mjs palette --out .verify/RUN_ID/evidence/palette` lists every block of the default palette (no extensions; add them with the 확장 button at the bottom left, e.g. 이동 추가메뉴, 모터 추가메뉴, 센서 추가메뉴) with its opcode (`data-id`) and its Korean words in DOM order. For the screen order, the input shapes and the dropdown values, drag the block onto a word-blocks canvas, save the project and read `project.json`; open each dropdown for its Korean items. Record the block in `missions.py` (template, kinds, opcode, slots, `checked=True`) only from what the app showed.
- **Gotchas.** The new-project dialog is not in the accessibility tree: click its name field, 워드 블록 and 만들기 by position (`spike-app.mjs` does). `프로젝트 열기` and `저장` use `showOpenFilePicker`/`showSaveFilePicker`; replace them in the page to hand over or capture the file. A click on the top of the category rail can open the hub-connect window, and a palette block's last dropdown can sit under the canvas edge: drag the block onto the canvas before opening its dropdowns. The app migrates projects by `version`; keep the one it writes (38).
