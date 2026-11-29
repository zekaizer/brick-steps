# 6. Missions as SPIKE App project files

Date: 2026-11-29

## Status

Accepted. Changes how blocks reach the app in ADR 0003.

## Context

ADR 0003 has children copy each mission's word blocks into the SPIKE App by looking at a picture of them. Copying a stack of six blocks with the right ports, numbers and units is slow for a child, and a wrong dropdown makes the model do something else than the mission says.

The SPIKE App 3 saves a word-blocks project as a `.llsp3` file and opens such files. The format is not documented. We saved a project from the app's web version and read it: a zip of `manifest.json` (`type: word-blocks`, `version: 38`), `icon.svg` and `scratch.sb3`, a Scratch 3 project whose blocks use the app's opcodes, with each dropdown as a shadow block holding `field_<opcode>`. A file written from scratch in that form opened in the web app with every block and value in place, and on an iPad through AirDrop. Without `icon.svg` the web app silently refuses the file. The app also carries migrations for files of older versions, so `version` decides how it reads the blocks.

## Decision

- **A file per mission.** Building a manual writes each mission as `missions/<n>.llsp3` next to its page: one stack, the mission's blocks with their arguments, named after the model and the mission.
- **Opening is the main action.** The mission card leads with a "SPIKE 앱에서 열기" button. Where the browser can share files, as Safari on iPad can, it hands the file to the share sheet, and a hint under the button has the child save it with 파일에 저장 into the SPIKE folder, where the SPIKE App lists it; elsewhere it downloads the file. On an iPad no direct way from a web page into the app was found: Safari, also as a home-screen app, saves a downloaded `.llsp3` as `.llsp3.html`, which no app opens; the share sheet shows the file with the SPIKE icon but does not list the SPIKE App; and the iOS app has no URL scheme (`llsp3://` and `llsu://`, the desktop app's, do nothing). The picture of the blocks stays on the card, so a child can see what the program does and where to change a number.
- **The same block table.** Each block in `missions.py` also records its opcode and how its arguments become inputs, dropdowns and fields, as read from the app (`version` 38). Values the app names differently from us (a move direction `backward` is `back`) are translated there.
- **Reproducible files.** Ids, dates and zip entries are derived from the model, the mission and its blocks, so the same mission gives the same bytes and changed blocks get a new project id.
- **Only valid missions.** A mission that `lc validate` reports as an error stops the build instead of becoming a card or a file.

## Consequences

- A child gets the mission's program in one tap and spends the time on running and changing it. Placing blocks by hand is no longer practised by default.
- The format is reverse-engineered. An app update can change it; the files keep `version` 38, which the app migrates if it moves on. A failure to open shows only in the app, so a format change has to be checked by opening a file in the app again.
- On an iPad the child takes three steps from the button to the project (share sheet, 파일에 저장 into the SPIKE folder, open the app); iOS remembers the last folder, so later saves are shorter. A file from AirDrop opens in the app directly.
- Block wording and opcodes come from the same survey of the app; a new block needs both.
