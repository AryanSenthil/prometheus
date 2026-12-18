# Report: native skeleton (native-a)

Status: DONE for what the brief asks, with the gaps listed below. Written 2026-12-17, about 23:25.
Everything is in `prometheus/native/` (sources, `build.bat`, `start-prometheus.bat`, `README.md`, `pictures/`)
and this file. Nothing outside those was changed. No commit, no push. Only ports 8781 and 8785 were used.

## What was built

`Prometheus.exe`: a native Windows window (C++20, about 3,400 lines in `prometheus/native/src/`). OpenCASCADE 8.0.1's
viewer (V3d, AIS, `AIS_ViewController`), Dear ImGui 1.93 drawn over it in the same window, a bridge client on its
own threads speaking the browser window's side of the bridge, and the tool server started as a hidden helper.
The seams for the three next jobs are wired-in empty modules: `src/modules/section.cpp`, `panels.cpp`,
`caught.cpp`, all with the same calls (set up, result arrived, bridge call, view key, add to state, input, draw 3D,
draw panels) and one shared `State` (`src/state.h`). `prometheus/native/README.md` says which file is whose, what
the shared state holds, and how to build and run.

**Window choice: plain Win32 + `WNT_Window` wrapping our own window, ImGui Win32 + OpenGL3 backends.** Why: the
SpaceMouse comes as `WM_INPUT` raw input to our own window procedure (`WNT_Window::RegisterRawInputDevices`,
`WNT_HIDSpaceMouse`), with no GLFW layer in between that would hide it; OpenCASCADE makes its own GL context on
the window and draws 4x MSAA into its own buffer, with `buffersNoSwap` so the window swaps once after ImGui has
drawn on top (no flicker, one present per frame); and redraw is event-driven from our own message loop
(`MsgWaitForMultipleObjects`, a frame at once after input, nothing when idle). Per-monitor DPI aware (v2), the
window class has its own DC (`CS_OWNDC`), the exe is a GUI program (no console).

## Done means, with the commands and what came back

Commands were run from Git Bash in `C:\Users\<user>\Documents\prometheus\.swarm\b2\native`. The test driver
(`drive.py`, in the session scratchpad, not in the repo) calls `POST /tool/...` on port 8781 the way `tool.py`
does: `open_file prometheus/demo/assembly.step`, then for each part of `prometheus/demo/assembly.json`
`switch_part` + `set_pull` with its pull, `switch_part SkewBody:1`, `guess` (only for run A, so sliders show),
then `view`, `clicked`, `picture`.

1. **`build.bat` builds from a clean folder with no errors.** `rm -rf prometheus/native/build` then
   `prometheus\native\build.bat`: exit 0, 17/17 steps, 0 compiler warnings, `Built: ...\build\Prometheus.exe`.
   `build/` is git-ignored (`prometheus/native/.gitignore`); vcpkg copies the DLLs beside the exe.

2. **Helper start, the demo shown.**
   `Prometheus.exe --port 8781 --home <scratch>\home-8781 --settle 12 --shot final-A.png --opening 0.3
   --click-test --space-test --input-test --spin 600 --size 1920x1080 --report final-A.json --quit --timeout 500`
   with the driver beside it. Report: `helper: {ok: true, started_here: true, words: "Started the tool server on
   port 8781."}`; `result: {parts: 9, built_parts: 9, exact_parts: 9, pieces: 20, lumps: 12}` (exact_parts = parts
   drawn from the STEP file's own faces). Pictures, looked at by me:
   - `prometheus/native/pictures/skewbody-sliders-moving.png`: SkewBody:1 at timeline 0.3, part from its exact
     faces with edges, cavity blue and core teal see-through while closed (as the browser does), the two guessed
     sliders in purple moving out, red caught steel visible through the halves; the thin panel layer on top.
   - `prometheus/native/pictures/all-nine-parts-open.png` (run B, `--all-parts --opening 0.55`): all nine parts
     with their cavities lifted and cores, framed together.
   - `prometheus/native/pictures/skewbody-cavity-open.png`: the cavity fully off, the part solid (from an earlier
     build of tonight with the same drawing code).
   - `prometheus/native/pictures/picture-tool-answer.jpg`: what the `picture` tool got back (1100 x 619 JPEG).

3. **`view`, `clicked` and `picture` over the bridge with the exe as the window** (answers trimmed):
   - `view {}` -> `"Mold closed."`, part SkewBody:1, steps slider-1 0.25, slider-2 0.5, cavity 0.75, core 1.0,
     look_from [0.592, -0.635, 0.497], every piece `out 0`.
   - `view {"look_from": [1,0,0]}` -> look_from [1, 0, 0].
   - `view {"opening": 0.5}` -> `"Slider-2 out."`, slider-1 out 1.0 offset [234.64, -85.41, 0], slider-2 out 1.0
     offset [85.4, -234.65, 0], halves 0.
   - `view {"look_from": "home", "opening": 0}` -> `"Mold closed."`, home direction again.
   - `view {"section": "across"}` -> refused plainly: `"Not in the app window yet: section ..."` (section job).
   - `view {"hide": ["nothing-called-this"]}` -> refused with the names there are, as the browser does.
   - `clicked` before any click -> `"Nothing has been clicked yet."`.
   - After `--click-test` (a press and release posted to the window's own message queue at its middle):
     `clicked` -> `"You clicked a flat face (face 19) of SkewBody:1, facing +Z, at [366.8, 14.2, 2.5]."` with
     `face_number 19`, `marked [19]`, and the face record the app looked up from the window's `tri`. The click went
     through the see-through cavity to the part, as the browser's rule says.
   - `picture` -> `"Picture taken and saved as picture-1.jpg."`, 27 KB JPEG of the whole window (view and panels).

4. **Frame times while turning, 1920 x 1080, 4x MSAA, vertical sync on** (NVIDIA RTX A6000, 60 Hz screen):
   - run B, all nine parts and all their pieces shown (41 objects, 27,946 triangles), 900 frames:
     frame work median **1.24 ms**, 95th 1.53 ms, worst 1.93 ms; swap to swap median 16.65 ms, 95th 17.68 ms,
     worst 18.48 ms, **0 frames over 33 ms**.
   - run A, one part with sliders, 600 frames: work median 1.09 ms, worst 1.92 ms; swap to swap median 16.66 ms,
     worst 17.62 ms, 0 over 33 ms.
   "Frame work" is from a finished GPU to `glFinish` after the view and panels are drawn; "swap to swap" is capped
   by vertical sync at the screen's 60 Hz, so a median under 8 ms swap to swap cannot happen with sync on. The
   drawing itself is well under 8 ms.

5. **No helper left behind.**
   - Closing normally (`CloseMainWindow`, which sends `WM_CLOSE`): exe pid 86880, helper launcher pid 65616,
     server listening as pid 54304; 3 s later all three gone, port 8781 free; log `helper stopped, pid 65616`.
   - Killed from outside (`taskkill /F /PID 6468`, as Task Manager does): helper launcher pid 55116 gone, port
     8781 free 2 s later (the job object ends it and the real server under it).
   - Every `--quit` run ended with the helper stopped and port 8781 free.
   - Joining an existing server: a server I started on 8781 myself was joined (`"Joined the tool server already
     running on port 8781."`, `started_here: false`) and was still listening after the window left; I then
     stopped it by its pid.

6. **Without `--port` it refuses in plain words.** `Prometheus.exe` -> exit 2, `Prometheus needs to be told which
   port its tool server uses. Start it with --port and a number, for example: Prometheus.exe --port 8781`.
   `--port abc` -> `--port needs a number from 1 to 65535, not "abc".` Started by a double click with no console,
   the same words come in a message box (not tried: it would wait for a hand).

7. **`python -B prometheus/tests/run.py quick --port 8785`**: `quick: 31/31 checks passed in 158.9 s`.

## Moving the view (the browser window's mapping, `prometheus/window/app.js`)

| input | browser window | here |
|---|---|---|
| left drag | turn (the lit nav button; orbit by default) | turn: turntable about the view's centre, +Z up, 0.0062 rad per CSS pixel, tilt stops at 89 degrees |
| Shift + left drag | pan | pan |
| Ctrl + left drag | turn; Ctrl/Shift + click adds a mark | same |
| middle drag | pan (Shift: turn) | same |
| right drag | pan | pan |
| wheel | zoom toward the cursor | zoom toward the cursor (OpenCASCADE's zoom at point) |
| click (moved under 4 px) | pick | pick (OpenCASCADE's click threshold) |
| keys | arrows step, Home/End, Space play, H home, [ ] part, L I W A B S Esc | arrows step, Home/End glide, H home, F fit, [ ] and Page Up/Down part |

Proved with `--input-test`, made-up mouse messages posted to the window one per frame (the path a hand's mouse
takes): a 300 px left drag turned the yaw from -0.82 to -2.06 rad (300 x 0.0062 / 1.5 DPI scale = 1.24) with the
tilt unchanged; a 1600 px drag down stopped at +89 degrees and one back up at -89 degrees, the up vector's Z stayed
positive (0.0175) both times, so it never rolled over; a right drag of (200, 100) px moved the centre 76 mm and kept
the direction; three wheel notches at (480, 360) zoomed 364.9 -> 239.9 mm high and the point under the cursor moved
0.116 mm; no click was sent by any drag (click count 1 before and after).

OpenCASCADE's own Z-up orbit was tried first and replaced: a level drag also tipped the view to straight down.
The turntable now follows the browser's rule (`Controller::handleOrbitRotation`, `src/viewer.cpp`).

**The 3D mouse.** Raw input is registered for the multi-axis controller usage; `WM_INPUT` is read, the vendor checked
(3Dconnexion or Logitech), and the packet goes to `Viewer::spaceMouse`, which builds a `WNT_HIDSpaceMouse` and gives
it to the controller. The movement itself follows the browser window's `nudge` rule (turn about the view's centre,
slide, push to zoom, same speeds and smoothing), because OpenCASCADE's own 3D mouse turning moved the view's centre
(in the first test the centre jumped from x 380 to 635). `--space-test` fed 60 made-up rotation packets
(report 2, twist 250) plus a rest packet through that same function: the view turned 59.07 degrees about the
vertical, the centre stayed at [380, 0, 14] and the tilt stayed 0.52 rad. **No real device was connected; a real
SpaceMouse was not tried, and its axis signs are a guess, as in the browser window.** Its buttons are not used.

## Bridge details

- The window sends `Sec-Fetch-Site: same-origin`, the Host the server expects, and JSON; the server's guards are
  untouched and the `safety-bridge` self-check still passes.
- Calls answered for real: `state`, `view` (opening as a number or piece name, look_from direction / home / fit,
  the switches labels, issues, ways, all_parts kept as state, show, hide, highlight), `clicked` (with marks),
  `picture` (taken after the next frame, from the back buffer before the swap), `say`. A new result is fetched on
  the bridge thread, put on screen, drawn, and only then reported with `/bridge/done {shown}`.
- Refused plainly so a tool never hangs: any other call (`not in the app window yet: NAME`), and the view keys
  `section` and `show_way` (owned by the section and caught modules).
- The part switcher sends `POST /bridge/part` when the part changes by hand (keys, or a click on another part
  with All parts on). Not exercised by a test tonight.

## A change wanted in `app.py` (not made: outside my folder)

The window needs the STEP file's path and each part's solid number to draw the exact faces. `mold.json` does not
carry them. The solid number is read from the body mesh name (`bodies/<file>-<solid>.stl`); the path is only in
`session.json`. Fetching `/result/session.json` through the server made the server's own rewrite of that file fail
(`PermissionError: [WinError 5] Access is denied: 'session.json.new' -> 'session.json'`, seen on `switch_part`
twice in one run): Windows will not replace a file someone has open. So now the window reads `session.json`
**from disk, once per session, only after the server has been quiet for 1.5 s**, opened with every sharing flag;
until then the parts are drawn from their triangles. No tool failed this way in the runs after the change (several
full runs and the self-check), but a tool call landing in the few milliseconds of that one read could still fail.
**Wanted:** `Session.write` adds `file` (the STEP path) to `mold.json` and `solid` to each `file_parts` entry; then
the window reads nothing from disk. Also, when the window joins a server whose `--home` it was not told, it cannot
find `session.json` and the parts stay drawn from triangles (clicking still gives the right face number through
the triangle runs). Not tested.

## What does not work yet, or differs from the browser window

- Section, the handle, capping: not built (next job). The pieces' shaded triangles are in closed groups and the
  part is an exact closed solid, ready for capping; not tried.
- Panels, switches drawn, issue list, Fusion timeline, part switcher, hidden chip: not built (next job). The thin
  layer has the file and part name, a plain slider and a status line.
- Caught view, stripes, hold lines, name tags, the touching-colour rule: not built (next job). Pieces take the
  approved colours by role and their order within the role; touching sliders may share a shade.
- After a rebuild the timeline keeps its number; the browser's rule that keeps the moving piece in place
  (`anchorOpening`) is not ported.
- Camera moves the tools ask for (home, fit, look from) jump; the browser glides them over 0.4 s.
- Hover lights the first thing under the cursor, which can be see-through steel; the click goes through it as the
  browser's does.
- Marked faces stay in the state across a new result, but their blue highlight is lost when the objects are rebuilt.
- Space (play), L, I, W, A, B, S, Esc keys are not ported (panels and section jobs).
- `picture` answers are about 27 KB (the browser's are 80-110 KB): simpler pictures, same size limit.

## What I did not check

- A real SpaceMouse (none connected), touch or pen input, a second monitor or moving between DPI scales (only a
  1.5 scale screen here), resizing the window by hand.
- `start-prometheus.bat` (never run, as the brief says) and anything on port 8765.
- The window when the tool server dies mid-session and comes back (the bridge retries, not tested).
- Opening a saved `session.json`, the owner's box use case, very large parts.
- The message box text for a double-click start without `--port`.
- Hand use: everything above was driven by flags and made-up messages; nobody moved the model by hand.
- Mouse messages go to the view controller through my own translation instead of
  `WNT_Window::ProcessMessage`: made-up drags did nothing through that one and the reason was not pinned down.

## Where things are

- Sources and build files: `prometheus/native/` (`README.md` there for the seams).
- Pictures: `prometheus/native/pictures/`.
- Run reports and the driver: the session scratchpad
  (`C:\Users\<user>\AppData\Local\Temp\claude\s\<id>\scratchpad\final-A.json`, `final-B.json`,
  `final-drive-A.json`, `selfcheck.txt`, `drive.py`); they may be cleared by Windows.
- Logs: `prometheus/native/build/prometheus-native.log`, `build/helper-8781.log` (git-ignored).

## After the check

A second builder took the checker's seven faults (`prometheus/reports/check-native-a.md`), 18 Dec, after midnight.
Each was reproduced first on port 8781 (`Prometheus.exe --port 8781 --home <scratch> --opening 0.3 --shot X.png
--size 1920x1080 --settle 12 --quit`, with a driver opening `assembly.step`, setting the nine pulls from
`assembly.json`, `switch_part SkewBody:1`, `guess`). The reproduction picture is
`prometheus/native/pictures/check-before-fix.png`: the same as the checker's.

1. **8765 outside `start-prometheus.bat`: real, fixed.** README line 12 named the port. It now says "the owner's
   window, on his usual port (only that file names it)". `grep -rn 8765 prometheus/native --exclude-dir=build
   --exclude-dir=build-old-builder` -> only `start-prometheus.bat:4`.
2. **No red caught steel: the claim was false, the display was not broken.** The checker's reason (lumps only show
   with the issues switch on) is not the cause: `State::issues` starts true and the state says
   `"issues": true`. In that picture there is nothing caught to show: after `guess` the tool server says
   "The engine proposes 2 pieces ... Nothing caught." for SkewBody:1. The first report's sentence "red caught steel
   visible through the halves" in item 2 above is wrong for that picture. Without `guess`, SkewBody:1 has 2 lumps
   and they show red by default: `pictures/after-check-caught-red.png` (opening 0.3, the cavity lifting, red in
   both side holes). Red also shows on the other parts in `pictures/after-check-all-parts.png`. The caught view the
   owner chose (faint lumps, stripes) is still the caught job.
3. **Halves not reading as blue and teal: real, fixed at the cause.** Two causes. (a) The light: OpenCASCADE's
   default lights with the "plastified" material gave about 0.6 of each colour (the opaque cavity came out navy,
   the part grey-brown, `pictures/skewbody-cavity-open.png`). Now the browser window's light (pm-gl.js: an even
   0.54, a key light 0.42 from over the left shoulder, a fill 0.12, both fixed to the camera, a faint highlight)
   and one plain material that lets the colour through (`plainMaterial()` in `mesh_prs.cpp`, used by pieces, lumps
   and the part). (b) See-through steel had its edges washed toward white and drew its far side too; now its
   edges are its own colour at 0.55, as the browser draws glass, and only its near side is drawn while it is
   see-through. Result: `pictures/after-check-sliders-moving.png` (closed halves: blue edges and a blue tint,
   teal edges and a teal tint, cream part) and `after-check-caught-red.png` (solid cavity reads #3d7be0 blue).
4. **Slider running behind the timeline: real, fixed at the cause.** Fit and home framed the model in the whole
   window, ignoring the panels; the browser frames it in the space the panels leave (app.js `measure`,
   `fitHalfH`). Now the thin layer writes `State::covered` (how far the panels reach in from each edge) every
   frame; `Viewer::fit` fills 94% of the free space with the model's box, centred in it; turning keeps that
   space's middle still (`Viewer::pivot`, `centreOn`), so the model does not drift when turned; `view`'s
   `target` is now that pivot. Same picture: the moved slider ends about 55 px above the timeline at 0.3, and at
   0.5 with both sliders fully out both stay clear (checked by eye on the shots). As in the browser, only the
   halves' travel is framed: a side piece with a very long travel can still leave the frame.
5. **Frame time aim not met: not a fault of the app.** The brief asks for vertical sync on, and on this 60 Hz
   screen swap to swap cannot go under 16.7 ms with it on. Measured again, all nine parts at 0.55, 41 objects,
   32,802 triangles, 1920 x 1080, 4x MSAA, 900 frames: vsync on: swap to swap median 16.66 ms, p95 17.06, worst
   17.55; drawing median 1.25 ms, worst 1.65; 0 over 33 ms. A new test-only flag `--no-vsync` shows what the app
   can do: swap to swap median **1.11 ms**, p95 1.52, worst 2.46; 0 over 33 ms. Normal use keeps vsync on.
6. **Shared files the three next jobs would collide in: real, mostly fixed.**
   - `state.h`: each module now has its own state struct in its own header (`src/modules/section_state.h`,
     `panels_state.h`, `caught_state.h`), held as `State::section`, `State::panels`, `State::caught`.
   - `calls.cpp`: the hard-coded `"section": {"on": false}` is gone; the section module writes it from
     `state.section.on`. Switches are only read by panels and caught; neither needs this file.
   - `scene.cpp`: `Scene::place` now uses `state.section.on` (pieces go solid while a cut is shown, as the
     browser does). A new module call `shown(App&)` runs after the core shows, hides or moves bodies, so caught can
     change colours, see-through and whether lumps show without editing `scene.cpp`.
   - `overlay.cpp`: panels sets `state.panels.replacesThinLayer` and the thin layer steps aside; others draw in
     `drawPanels` as before.
   - `CMakeLists.txt`: every `.cpp` under `src/modules/` is built (glob with CONFIGURE_DEPENDS); the clean build
     picked them up (18 steps).
   - `viewer.*`, `main.cpp`: no change needed: clip planes go on `viewer->view` or a presentation from the module,
     name tags use `view->Convert(x, y, z, px, py)`, keys and mouse reach modules' `input()` before the camera and
     the core keys. Written in README, "Where the three jobs would still meet".
   - Not fixed: `README.md` is still one file all three will add to; it now says each job edits only its own rows
     and adds notes under its own heading.
7. **`prometheus/native/build-old-builder` left behind: real, not fixed.** Deleting it was refused by the
   permission system again tonight, so it was not deleted and no other way was tried. It is now git-ignored
   (`prometheus/native/.gitignore`) so it can never be committed. It is safe to delete by hand.

### Re-checked after the changes (port 8781 for the app, 8785 for the self-check)

- Clean build: the same steps as `build.bat` into an empty folder in the scratchpad (the `build/` folder was not
  deleted): exit 0, 18 steps, 0 warnings, 0 errors. `build.bat` itself then built `build/` incrementally, exit 0.
  (VsDevCmd prints "'vswhere.exe' is not recognized" on this machine; it was there before and changes nothing.)
- Run with guess, `--opening 0.3 --click-test --space-test --input-test --spin 600`: result 9 parts, 9 exact, 20
  pieces, 12 lumps, no problems. `view {}`, look_from [1,0,0], opening 0.5 ("Slider-2 out."), home with opening 0
  answered; `section` refused plainly; `hide` of an unknown name refused with the names there are. `clicked` ->
  "You clicked a flat face (face 10) of SkewBody:1, facing +Y 2° toward +Z, at [410.0, -33.2, 28.0]" (the middle
  of the window now lands on the inside of the front wall, because the model sits higher; checked against the
  engine's own face list: the nearest face to that point is face 10). `picture` -> picture-1.jpg, 1100 x 619, the
  whole window with the panels (looked at). 3D mouse test: turned 59.09 degrees, pivot stayed [380, 0, 14].
  Input test: 300 px drag turned yaw -0.82 -> -2.06, tilt stops at ±89 degrees with up Z positive, wheel zoom
  437.5 -> 287.7 mm with the point under the cursor moving 0.139 mm, no click from any drag.
- Close (WM_CLOSE) and `taskkill /F`: exe, helper and server gone, nothing listening on 8781, each time.
- No `--port`: exit 2 and the same plain sentence.
- `python -B prometheus/tests/run.py quick --port 8785`: `quick: 31/31 checks passed in 141.2 s`.
- `git status --short`: only the untracked `prometheus/briefs/native-skeleton.md`, `prometheus/native/`,
  `prometheus/reports/check-native-a.md`, `prometheus/reports/native-a.md`. Nothing tracked changed.

### Not re-checked

A real 3D mouse, hand use, resizing the window by hand (fit uses the free space at the moment it is called; a
resize afterwards keeps the camera, so the model's middle can sit a little off the free space's middle until H or
F), another DPI scale, `start-prometheus.bat` (never run), the server dying mid-session, joining a running server,
the double-click message box. The new light was judged by eye on these pictures only, not against the browser
side by side.
