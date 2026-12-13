# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/). The release process is in `docs/releasing.md`.

## [Unreleased]

### Added
- `uv run lc check SLUG` has a `visible` check: a part or sub-assembly that is new in a step and shows neither in the step's picture nor in the 3D view as it opens is a finding (`visible/hidden`), pins, axles and bushes a note. It reports the rubber band of 탱크 5호 version 10, which the maintainer could not find in the manual.
- `scripts/ldraw_measure.py` measures and moves parts by their drawn faces: `gap` lists the parts nearest to a part, `sweep` says how far parts go along an axis before another is in the way (`--built`: only what is placed by their step), `diff` compares the parts of two models, and `reframe` turns lines into the axes of a submodel, mirrored on request.
- `uv run lc revise SLUG --amend -m "..."` replaces the note of the latest revision, for one that is not merged yet.
- The `joints` check of `uv run lc check SLUG` reports a pin or axle drawn through a wall inside a part as `blocked-hole`: an axle through the middle of an axle connector 59443, or one that goes deeper than 20 LDU into a motor's output.
- `scripts/ldraw_measure.py place` knows the turn `beam 3 down 4 forward`, a beam sloping forward and down in the side plane, square to `beam 4 down 3 back`.
- A submodel copied from another model can say so with `0 !LC SAME <slug>`, and `uv run lc validate` warns (`same-differs`) when it no longer has the lines of that model's submodel of the same name, so a fix made in one copy is not missed in the other. `uv run lc new SERIES --from SLUG` writes the line into every copied submodel. 탱크 2호's track, 탱크 3호's turret, turntable, turret motor, fenders and track, and 탱크 5호's board are declared the same as the ones they were copied from.
- The `tracks` check of `uv run lc check SLUG` reports a part that reaches past the outer face of a track's links as `OUTSIDE` (finding `tracks/outside`), one line per kind of part on each side. Parts of a `0 !LC TURN` submodel are left out. 탱크 4호's horn idler axles (1.5 LDU) and 탱크 5호's outer guides (12 LDU) are accepted with their measurements.
- `uv run lc built SLUG [--version N] -m "what the build showed"` records that a version of a model was really built, in `model.yaml` `builds`. `uv run lc list` shows the latest version built, `lc validate` reports a build of a version that has no revision, and `lc new` gives `spec.md` a "Build results" section, besides "What makes it recognisable" and "Load paths" for what the design steps write down first. `status: ready` publishes a model whether or not it was built.
- 탱크 5호 is published in the gallery.
- 탱크 5호: tank 4 rebuilt to stay together. Every wheel is a sprocket and every wheel axle is held on both sides of its wheel, by beams hidden inside the track loops; two cross beams join the frames in front; the rear wheel moves behind the drive sprocket, so the ground run grows from 200 to 360 LDU and the tank no longer tips back; each rear wheel slides back on a carriage that holds it on both sides and rides on guide axles on both sides of the wheel, and a rubber band inside the track pulls it back to take up the slack when the track runs backwards. 42 links a side.
- The `게임패드` My Block also sets `L2` and `R2` to 0 or 1 while the triggers are pressed. Download a gamepad mission's project again to get them.
- `uv run lc check SLUG` has a `mechanisms` check: it takes the model as rigid parts held by their joints and reports every part that can still move against the hub (`free-motion`) other than wheels, gears, motor outputs and shafts turning on their own line and declared turns and slides, and every declared turn or slide that its joints do not allow (`blocked`). A submodel meant to slide declares it with the new `0 !LC SLIDE <ax> <ay> <az> <from> <to> <role>`, which `lc validate` checks for its form. `lc` now needs numpy and scipy.
- `uv run lc check SLUG` has a `play` check: for each wheel, gear and sprocket it finds how far the wheel's centre moves across its axle when one axle or free pin in a round hole has its play c and the others a tenth of it, and reports a lever of 2.5 c or more as a finding that names the joint. A wheel overhung beyond one bearing reads 1 + 2 x arm / bearing length. 탱크 1호 to 4호, 비행기 1호 and 굴착기 1호 have such wheels, each now listed as an open question for the real build; 탱크 5호 reads at most 1.38.
- `uv run lc check SLUG` has a `bearings` check: for each wheel, gear and sprocket that `play` measures, it takes the wheel's axle away and finds which way the hole of each bearing can then move, and reports a side of the wheel whose bearings together hold the axle along one line only (`one-way`), as a beam on the wheel's axle and one tie axle does, which turns about the tie axle. 비행기 1호's rear gun T-beam holds the gun axle up and down but not sideways, which is listed as an open question for the real build.
- 탱크 5호: the bearing beams of the front and horn idlers are pinned to the frames through 3 x 3 connector blocks inside the track loop, in place of the tie axles they hung on (`bearings` reported both as holding their idler fore and aft only). The tie axles' connectors, half bushes and bushes at the front are gone, and no part of the manual is reported as blocked any more.
- 탱크 5호: the L-beam at the drive axle's outer end is pinned to the frame too, through two beams side by side under the drive sprocket, and every bearing beam now sits 10 LDU further in (x ±170..190), so the tank is 20 LDU narrower. The rear wheel's beam still slides with its carriage on a tie axle.

### Changed
- 굴착기 1호: every pin can be pushed in by the steps as drawn. 3L pins from outside hold both turntable halves in their frames, the turntable's lower half and the rear roller go on between the left and the right track frames, and the boom, the bucket and the cab go together part by part onto their pins. Five parts fewer.
- 비행기 1호: every pin can be pushed in by the steps as drawn. Frames, beams and engine shells go onto their pins in turn, the gun motor goes in as one block, 3L pins with a stop bush hold both motors from outside, the missile racks' pins are turned end for end, and a T-beam on each fin holds the H-beam inside it, which could turn before. Eight parts more.
- `scripts/ldraw_measure.py place` knows two more turns: `beam along X, holes along Z, turned over` and `upside down, a quarter turn`.
- The `assembly` check of `uv run lc check SLUG` no longer reports `no-slide` for a part that lies beside a pin on the line of one of its holes.
- 탱크 2호 and 탱크 3호: every pin can be pushed in by the steps as drawn. The left side frame goes on after the turret motor, the turret's upper part is built on the table, 3L pins hold the turntable's base in its frame, and four cross blocks replace the frame around the turntable's top. Three parts more each.
- 탱크 5호: six 3L pins are turned end for end. On the left side they were drawn like those on the right, with the ridge on the wrong side, where the side wall could not go onto them.
- 비행기 1호: the tail is a sub-assembly of its own, built with its rear towards the reader and put on in one piece. Its first frame and the pins behind it went on where neither the picture nor the 3D view showed them. The tailplane's beams and 3L pins go on in turn: the manual had all beams on before pins whose ridge cannot pass them.
- The 3D step view and `lc insertions` know that a pin's ridge goes through no hole: a 3L pin comes in from the side its ridge stays on, and a pin whose ridge ends up between two parts that are already in place is reported as blocked. A part also goes on before a part of its step that would shut it in, and one with little room starts only as far out as it needs to clear its pins. Nothing slides onto an axle through a bush, beam or wheel that is already on it, or over the axle's stop, and a part held by pins along two axes is blocked. The rules find pins that cannot be pushed in as drawn in five of the seven models.
- The 3D step view and `lc insertions` bring an axle with a stop in from the side of its stop, which passes no round hole, and report it as blocked when there is no room on that side. Until now they brought it in from the side it sticks out on.
- 탱크 5호: the rubber band that pulls each rear wheel back is drawn as it is hooked: a yellow band wound twice from a pin under a T connector, as on the maintainer's build, to a bush on the carriage's tie axle, a 7L again. It was drawn as a round ring through a block, with no way to hook it on. The T stands on an axle of its own inside the hull, an L-beam on the frame stops that axle and the guide axle from sliding forward, and a 2L beam between the two keeps the hook from turning. Each side wall, with its frame, slide and band, is a sub-assembly with the band facing the reader, so the manual has 67 steps. The rear wheels' axles go in before the band, which would close their way, and the horn idlers' axles go onto the frames in their beams: with both beams on there was no room to push them in.
- 탱크 5호 can be built as drawn: its axles ran through axle connectors 59443, which have a wall in the middle, so bushes take their place on the drive axles, the rear carriages' tie axles and the front ends of the outer guide axles. The drive axles now go one module into the motors, as deep as the real output's hole is. Found on the maintainer's build.
- 탱크 1호 to 4호 and 굴착기 1호: each drive axle is a 6L that goes 20 LDU into its motor, as deep as the real output's hole is, in place of a 7L drawn deeper. 탱크 4호's horn idler axles and 굴착기 1호's bucket teeth and rear roller axles have bushes where they ran through axle connectors 59443.
- 굴착기 1호: the swing axle is a 4L with a stop that ends inside the motor, in place of an 8L drawn through the whole motor. Thin triangle beams lift the swing motor, the cab's left wall and its roof by 10 LDU to make it fit, and the swing motor and the cab's right wall now go on before the boom's gearbox in the manual.
- 비행기 1호: the gun and fan motors' axles are 2L and end where the outputs' holes end. A bush on the gun axle holds the upper bevel gear up and the lower one in place.
- 굴착기 1호: a roller behind the tracks, two small wheels on an axle between two 7L beams hung from the rear frames, 1.5 LDU above the floor, catches the model when it leans back. Its centre of gravity sat 31 LDU inside the tracks' rear edge; the floor contacts now reach back to the roller, and the margin is 123 LDU as drawn and at least 86 through every pose of the boom and the upper body.
- 굴착기 1호: each front idler and road wheel now turns between two beams. An inner 11L beam lies against the track frames and ties the front one to the rear one, and an outer 11L beam inside the track loop holds the axles' outer ends, pinned to the inner one on two lines between the wheels through pin joiners. The idlers' `play` lever goes from 4.00 c to 0.50 c and the road wheels' from 0.70 c to 0.24 c.
- The `mechanisms` check of `uv run lc check` takes a pin joiner and a one-hole beam on a pin as parts that turn on their own line, like a bush, and no longer reports them as free motions.
- 굴착기 1호: the arm is two black 9L beams that run on along the boom's last bend, so it hangs straight down when the boom is lowered, and the bucket hangs curled in on two axles through the arm's end, with 3x5 L-beams as its cheeks and its teeth on an axle through both. The cab is three 5x7 frames around the swing motor, in place of the windscreen that sat on the board's frame, and the boom's pivot axle also turns in the cab's right wall. The boom's range ends at -51°, where the bucket meets the floor 190 LDU in front of the pivot.
- `lc check`, `lc insertions` and `lc validate` are faster on large models: the vertices and triangles of parts are numpy arrays (ADR 0009). `lc insertions` of 비행기 1호 takes 1.0 s instead of 4.1 s. Every `lc` command now loads numpy, which adds 0.1 s; scipy is still loaded only by the structure checks.
- The `tracks` check of `lc check` tests a part's vertices against every link at once: 탱크 5호's takes 0.7 s instead of 4.9 s.
- The `clearance` and `access` checks of `lc check` sort a part's triangles by their bounds at once, and clip or measure only those at a boundary.
- `lc check` reads and parses each part file once: the walks that look for studs and holes read shared primitives again for every part. 비행기 1호's `joints` check takes 0.9 s less.
- The walks that look for a part's studs and holes skip the subfiles that hold none.
- `lc insertions` looks for joints between two parts only when a pin of one comes near the other.
- `lc validate` turns the parts of a `0 !LC TURN` submodel against the rest of the model as arrays of boxes: 비행기 1호 takes 0.7 s instead of 1.1 s, 굴착기 1호 0.7 s instead of 2.2 s.
- 굴착기 1호: a half bush between each track frame and its 9L beam, now 10 LDU further out on 3L pins, keeps the road wheel axles from sliding out, and the swing axle is an 8L axle with a stop through the swing motor with a half bush on top, so it cannot drop; the windscreen sits one plate higher.
- 비행기 1호: the three wheels turn on axles with a stop instead of plain 3L axles, and the gun axle ends in a 6L axle with a bush behind the rear T-beam, so no axle can slide out of its holes.
- 굴착기 1호: the front idlers turn on axles with a stop put in from the inside, and a bush between the boom motor and its gearbox block keeps the motor's axle in its output.
- The `joints` check of `lc check` no longer reports hinges and single joints: `mechanisms` replaces them, and finds none of the 22 that 탱크 5호's `joints` report listed. 비행기 1호's two fin fillers, each on one pin, are its two free motions.
- `uv run lc check SLUG` names every finding by a key that survives edits elsewhere in the model, and exits 1 on any finding that the model's new `findings.yaml` does not accept with a written reason; an accepted finding that no longer occurs is reported. Every finding with its status is kept in `.verify/model-SLUG/findings.txt`. `lc new --from` copies `findings.yaml`.
- Model checks run in one process as `uv run lc check SLUG` (or an `.mpd` file), about twice as fast on 탱크 5호, with each report kept in `.verify/model-SLUG/` as before; `--only NAME,...` runs some of them. The verify-model skill's `check.sh` is gone, and `scripts/ldraw_measure.py` keeps only its measuring and placing commands.
- 탱크 5호: the outer guide axle's rear cross block is held at two points, and every axle pin in the rear wheel slide has friction ridges, so the slide's blocks do not work loose.
- 탱크 5호: a diagonal 7L from each front post up to the horn idler's axle makes horn beam, post and brace a triangle, and gives that axle a second bearing next to the horn beam.
- 탱크 5호: the horn idlers and the rear wheels turn on axles with a stop instead of axles held by a half bush, and a bush fills the gap between each horn beam and its brace.
- 탱크 4호: an upright beam in front of each frame ties the horn beam to the beam below it, so the horn no longer hangs on two pins, and the front idler's axle now turns in two holes.

### Fixed
- The `overlap` check of `uv run lc check` no longer lists the 11L and 32L axles against every part they pass through: both were missing from the pins and axles it leaves out.
- `uv run lc check` no longer takes the surface between two holes of a frame for a hole: a pin drawn 10 LDU beside a hole of a 5 x 7 frame counted as a joint. No model's report changes.
- The axle sockets of the angle connectors (32013, 32014, 32015, 32016, 32034, 32192) are found as axle holes: `lc check` and `ldraw_measure.py holes` read holes drawn with `axl2hol2`..`9`, not only `axl2hole`.
- An axle moulded onto a part is no longer read as an axle hole: 22961, 6553 and the rod of 32005 listed one along their own axle (drawn with `axlehol8`, "Technic Axle Perimeter", or `axleend*`).
- A gamepad mission no longer drives at full speed when no gamepad is paired or the gamepad drops out: the `게임패드` My Block sets the stick variables to 0 when the board sends no gamepad. Download a gamepad mission's project again to get the fix.

## [0.0.2] - 2026-12-06

### Added
- 굴착기 1호 is published in the gallery.
- 굴착기 1호: a crawler excavator driven from a gamepad. Two large motors drive raised rear sprockets, the yellow upper body swings on an upside-down large turntable turned by a medium motor, and a third large motor lifts a bent boom with a hanging arm and a toothed bucket through 1:9 gearing. Missions: 붐 올리기, 게임패드로 운전하기 and 게임패드로 일하기.
- 탱크 4호 carries the LMS-ESP32 board on a deck behind the hub (port D), and its third mission is now 게임패드로 운전하기. 상자 한 바퀴 stays with 탱크 1호.
- 탱크 3호 drives from a gamepad: its missions are now 포탑 한 바퀴, 게임패드로 운전하기 (one stick per track) and 달리면서 포탑 돌리기 (left stick to drive, right stick to turn the turret). Tank 2's other two missions stay with 탱크 2호.
- Missions can read a Bluetooth gamepad through the LMS-ESP32 board running the BluePad32 LPF2 firmware: the `gamepad` block calls a `게임패드` My Block that each mission's SPIKE App project carries, which sets Korean stick and button variables (`왼쪽위아래`, `엑스`, ...) for blocks to use as speeds (ADR 0007). Mission cards draw the My Block and the variables in the app's colours, and `lc validate` checks that the gamepad reads a port with the board.
- Each mission card leads with "SPIKE 앱에서 열기": it gives the mission as a SPIKE App word-blocks project (`missions/<n>.llsp3`) with the blocks already placed (ADR 0006). On an iPad it opens the share sheet with the file, under the hint "‘파일에 저장’에서 SPIKE 폴더를 골라요. SPIKE 앱을 열면 있어요.": the SPIKE App lists projects saved in its folder, while Safari saves a downloaded project as `.llsp3.html` and its share sheet does not offer the app. Other browsers download it. The SPIKE App's web version and an iPad (through AirDrop) open these files. A mission with an error `lc validate` would report now stops the site build with that error.
- A tank differential-steering gearbox kept assembled (two differentials in two 11 x 7 frames) as one approximate custom part with its own kit inventory.
- In the 3D step view each new part comes in the way it is put on: a pin along its own axis, a beam, the hub or a gear along the pins or axle it goes onto, a track from the side. Parts that go onto others in the same step wait their turn.
- `lc insertions <slug>` lists, in build order, the side each part comes in from, how far it travels and in which wave, what it goes into or onto and what is in its way.
- `0 !LC INSERT FROM <side>` above a reference in a model sets the side its part comes in from. `lc validate` checks these lines and warns when the path from that side runs into an earlier part or when the side is the one the part would take anyway.
- `lc site --render-cache DIR` reuses step pictures and part thumbnails from an earlier build when nothing they depend on changed (the model, the LDraw files it uses, the colours, LeoCAD), and the Pages build keeps them between runs.
- The cable card also lists a motor or sensor built as its own sub-assembly beside the hub, and lists cables by port letter.
- `lc bom <slug> --left` lists what the model's kits still hold once the model is built, by kit part and colour.
- 비행기 1호 is published in the gallery.
- 비행기 1호: an A-10 at about 1:42, 42 cm across, with a raised canopy, a gun under the nose turned through bevel gears, two engine pods whose intakes spin on one motor, tapered wings with a rounded leading edge, four missile racks and twin fins.
- 탱크 1호 is published in the gallery.
- 탱크 4호 is published in the gallery.
- 탱크 4호: tank 1 with trapezoid tracks around a high front horn. The motors drive the rear sprockets from high up, so the hull clears the ground by 94 LDU (about 38 mm) between the tracks.
- 탱크 2호 and 탱크 3호 are published in the gallery.
- 탱크 3호: tank 2 with an LMS-ESP32 board on port D for driving from a Bluetooth gamepad.
- 탱크 2호: tank 1 with a low, wide turret on the large turntable, turned a full circle by a medium motor, fenders over the tracks and turret missions.
- The screen stays on while a manual is open (where the browser supports it), so the iPad does not lock between steps.
- `lc validate` warns when a moving sub-assembly declared with `0 !LC TURN` runs into the rest of the model within its declared range, and when a part comes within a plate of the floor set by `0 !LC GROUND` (wheels, tracks). Both are box approximations.
- Brick Steps branding: a logo of two stacked bricks with sparkles, the tagline "AI와 함께 만들고, 한 단계씩 따라 해요", app and maskable icons, and favicons. The gallery shows the logo and tagline.
- Manuals show each step as a 3D model that can be turned with a finger. New parts drop into place with a yellow outline, and the finished model turns on the last screen. Devices without WebGL, and the PDF, keep the rendered pictures.
- Models are named by series and number (`tank-1`, "탱크 1호"). `lc new <series>` picks the next number and `--from` starts from an existing model, `lc revise` records revisions with a date and note, and `lc list` shows every model with its status, revision and base model.
- `lc validate` also checks a model's catalog fields and its missions.
- After the finished model, manuals show "움직여 보기" mission cards: SPIKE App word blocks drawn in their palette colors, with a question that invites one change. The cover shows the model's one-line story.
- Mission blocks look like the SPIKE App's: as wide as their words, joined by notches, a hat on event blocks, C-shaped repeat blocks, white number inputs and darker dropdowns.
- A "케이블을 꽂아요" card right after the hub and its motors are placed. It lists each port letter with the device to plug in, and in 3D draws each cable as a flat ribbon in its port's color, from the device around the hub into a real-size plug, with the port letter beside it. The cables slide into their ports when the card opens, and other parts fade so the cables stay in sight.
- A section bar at the top of every manual screen jumps straight to 조립, 케이블, 완성 or 움직여 보기, and its 목차 button opens a sheet with a tile for every screen, ticking the steps already seen. The bar starts with the Brick Steps mark, which leads back to the gallery. It replaces the step progress line.
- The gallery and lab end with the site version and "만든 사람 Luke Lee". Manual covers show the model's version, and the finished screen names the maker.
- A hidden lab at `/lab/` shows models that are still drafts, marked as untested. Tap the gallery logo five times to open it.

### Changed
- The motor block in missions reads "… 만큼 작동하기" as in the SPIKE App, and a motor block no longer accepts cm, which the app does not offer for it. The wait and repeat blocks are now checked against the app.
- Every device shows the site and the PDF manuals in the same letters: the fonts come with the site, cut down to the characters its pages use, instead of from Google Fonts, where a slow first load left the page in the device's own font (ADR 0004).
- Buttons are lighter: everything a child taps is at least 48 px instead of 56 px, the portrait Back and Next buttons fit their words at either end instead of filling the width, and a mission's question is as wide as its text.
- The footer shows the site version as v0.0.1.
- Steps no longer change by swiping, which fired when a finger slipped; the buttons, section bar and contents move between them.
- Touch is calmer for children on an iPad: double-tap never zooms on any page, holding a finger does not select text or open an image menu, the page does not rubber-band, pressed buttons shrink slightly instead of flashing grey, and tapping beside the map sheet closes it.
- Larger text for what children read: the step total sits next to the step number, sub-assembly names, hints and mission numbers use body size or more, and 완성! is bigger. Part pictures are larger with the count on their corner, the lab's back link is a button, the map's title moved under the logo, an empty home page says the first model is on its way, and in landscape mission blocks sit in the middle.
- Each deploy starts a fresh offline cache and removes the old one, and an open page reloads once when the new version takes over. Manuals opened before an update have to be opened again to be read offline.
- 탱크 1호 builds its turret head (cross block and barrels) as a small sub-assembly before setting it on the pin.
- The home page and the lab are an adventure map instead of a list: a road per series with a stop per model, a 곧 나와요 stop at the end, and dotted lines to the model another series grew from. Tapping a stop opens a sheet with the story and a start button. Stops reached to the finished screen on this device show ✓ 다 만들었어요, which a small two-tap link in the sheet can clear (the model itself stays), and the first unbuilt stop says 다음은 여기!
- Manuals fit one card on the iPad mini screen without scrolling, in portrait and in landscape. In landscape the step number, parts and buttons sit in a panel beside a larger picture, and the gallery shows three models per row.
- `lc site` always builds drafts into the lab; `--include-drafts` is gone.
- Models no longer keep Pybricks programs. Children program in the SPIKE App with word blocks, so `lc new` writes `missions.yaml` instead of `program/main.py`.
- Headings use Lexend with Noto Sans KR instead of Jua.
- The repository is now github.com/zekaizer/brick-steps, and the manuals are served at https://zekaizer.github.io/brick-steps/. The old lego-creator Pages address no longer works.

### Fixed
- 탱크 4호: its idler and road wheel axles can no longer slide out of their beams. A half bush sits inside each idler's beam, and the road wheel moved forward to the frame's hole (z 200) so its axle turns in the beam and the frame with a bush inside.
- 탱크 4호: the gamepad board's four axle pins go into the frame pin end first, so their axle ends pass through the board into the bushes; they were drawn upside down, with the round pin end in each bush.
- 탱크 3호: the turret is reworked as in 탱크 2호, and the LMS-ESP32 board's four axle pins are turned round, so their pin ends hold in the frame and their axle ends carry the board and its bushes.
- 탱크 2호: the turret no longer covers the hub's buttons. Its gun sits 60 LDU above the hub instead of 20 and the parts below stay clear of the hub at any angle. The turret and the turntable top are now pinned into one group that the motor turns, instead of the turret body riding on the gun's pin and the top turning only by friction.
- 비행기 1호: each azure wing tip is pinned to the rest of the wing by two yellow 3L beams underneath instead of only touching it, the fan motor is turned round so the charging cable plugs into the hub's USB port without taking the tail apart, the gun motor sits rigidly on four 5L beams instead of swinging on 3L ones, and a gray H-beam behind each fin keeps it from tipping sideways.
- 탱크 1호 to 탱크 4호: every track wheel is held on its hub between a half bush and a bush instead of sliding 8 LDU each way on its axle, and the tracks move out to x ±150 with them. The manuals gain a step where the wheels go on after their spacers.
- Opening the finished model, or any step, the first time no longer freezes the manual. 비행기 1호 used to stand still for about 13 seconds after a tap on 완성. The 3D model is now prepared in the background, starting as the manual opens, and until it is ready the step picture shows with a "곧 돌려 볼 수 있어요" pill.
- 탱크 2호 and 탱크 3호 (lab): the turret motor and its mount are built first as their own sub-assembly, because the pins beside the motor cannot be pushed in once it sits between the frames.
- 탱크 4호 (lab): the horn idlers and road wheels can no longer slide along their axles, and the rubber band's pins go in before the road wheel covers them.
- 비행기 1호's gun barrels and engine fans have a bush in front of them, so they cannot slide off the end of their axles.
- Rebuilding a manual no longer picks up step pictures left from an earlier build, which could show an old picture as a sub-assembly's result or as the cover.
- 탱크 2호 and 탱크 3호 (lab): the fenders and the turret axle no longer show two pins, or a pin and an axle, in one hole; the turret axle now sits 20 LDU deep in the motor instead of 10.
- The first screen after an update no longer starts large and then shrinks: fonts stay cached across updates, and a font that is not ready when the page appears is not swapped in mid-view.
- After an update, a manual opened before could show its old page with the new styles, which broke the layout. The site now loads pages, styles and scripts from the network first and uses the offline copy only when the network is missing or slow.
- Tapping twice quickly on an iPad no longer zooms the page.
- `lc new --name` with a Korean name now writes the name as readable text in `model.yaml`.
- The GitHub Pages build no longer fails in its container: git now trusts the checkout, so the site deploys.

## [0.0.1] - 2026-11-22

First beta.

### Added
- `lc` command line: `new`, `validate`, `bom`, `fetch-ldraw`, `import-inventory`, `instructions`, `site` and `release-check`.
- Model checks: line syntax, rotation matrices, LDConfig colors, missing and alias parts, kit inventory (set quantities and unknown counts) and hub port metadata.
- Kit inventories for SPIKE Prime 45678 and expansion 45681 (Rebrickable data), the LMS-ESP32 v2 board (custom LDraw part and mount template) and a third-party tank track set.
- Kid-facing Korean manuals and gallery for iPad mini: LeoCAD-rendered steps, a parts tray per step, the Brick Steps design, offline use as a home-screen app, and PDF export. Deployed to GitHub Pages.
- Release process with changelog and version checks.

[Unreleased]: https://github.com/zekaizer/brick-steps/compare/v0.0.2...HEAD
[0.0.2]: https://github.com/zekaizer/brick-steps/compare/v0.0.1...v0.0.2
[0.0.1]: https://github.com/zekaizer/brick-steps/releases/tag/v0.0.1
