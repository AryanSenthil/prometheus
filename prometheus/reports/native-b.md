# Report: section by clicking a face, in the native window (native-b)

Status: DONE for what the brief asks, with the gaps listed under "What does not work" and "Not checked".
2026-12-18. Working copy `C:\Users\<user>\Documents\prometheus\.swarm\b2\nat-b`. Ports used: 8781 (my exe and the
tool server it starts), 8782 (the browser window as reference, my own tab), 8783 (self-check). No commit, no push,
nothing installed or downloaded. My browser tab is closed, every program I started is stopped (by process id or by
closing its window), and 8781 to 8783 are free.

## Changes outside my own files (for whoever joins the three copies)

My own files: `native/src/modules/section.cpp`, `section.h`, `section_state.h`, `section_geo.cpp`, `section_geo.h`.
Everything else below is small and general.

1. `src/module.h`: two new hooks with empty defaults.
   - `click(App&, x, y, keep)`: a click on the model, before the core takes it. Why: while choosing a face a click
     must lay the cut, not mark a face or pick out a piece; a double-click with a cut on moves the cut. There was
     no way to keep a click from `Scene::click`.
   - `viewDone(App&, words, refusal)`: the view tool, after the core's own keys and before the state is read.
     Why: the browser applies the section after the timeline (`opening` and `section_on` in one call must cut the
     piece where it now is), and its answer puts "Section on." and the stop words right after the timeline's
     words. The caught job's `show_way` words can use it too.
2. `src/app.cpp` (`App::frame`, 3 lines): asks the modules' `click` first; `scene->click` only if none took it.
3. `src/calls.cpp` (`viewCall`, 8 lines): calls `viewDone` on every module after the core's keys; a refusal goes
   back as is; the words go after `describeOpening`.
4. `src/app.h`: `App::requestShot(file)`, one line: a PNG of the next frame, for a module's own checks.
5. `src/options.h/.cpp`: `--section-test FILE.json` (my scripted test). Two lines each.
6. `native/README.md`: my row in the module table, and a "Section (job B)" heading at the end.
7. `native/pictures/`: `b-native-*.png` (mine) and `b-browser-*.jpg` (the browser window in the same state).

What the other two jobs should know: `State::section` now also holds `picking`, `n`, `offset`, `center` and `d()`
(the plane is n . x = d, the side n points at is cut away). The cut is one `Graphic3d_ClipPlane` per displayed
object, added to every object in the context (bodies get capping, anything else, for example a tag or stripe
object, is only clipped), so new AIS objects from the caught job are cut too once they are displayed. While a face
is being chosen the module turns `AIS_ViewController::SetAllowHighlight` off and back on afterwards.
`sectionRects(app)` (`section.h`) gives the button's and the cut bar's rectangles for the panels job.

## What was built

- **Choosing.** The Section button (right end of the bottom bar, as in the browser; over the thin layer it sits
  just above the timeline strip) and S. The cut bar opens with "Click a face to cut on it" ("Click a face to move
  the cut there" when a cut is on) and the Face chip lit. Moving over the model lights the face under the cursor on
  any shown body of the current part, filled faintly in the accent blue with a white and dark blue outline, drawn
  over the model. On the part: the STEP file's own face (picked through `StdSelect_BRepOwner`). On a mesh piece or
  lump: the browser's patches (`pm-mesh.js` buildMesh: corners joined, needle triangles fixed, flat patches within
  1 degree, real flat faces at least 3 times their biggest smooth neighbour, curved ones joined up to 25 degrees)
  and its flat rule (`app.js faceAt`: triangles in the clicked triangle's plane within 5 microns make at least a
  third of the patch). Faces of every body are found on a worker thread when a result arrives.
- **The cut.** A click lays it through the clicked point on that face, the side toward the eye taken away. A flat
  face gives its plane; a curved face the plane touching it at the point (the exact surface normal on the part,
  the smooth normal on a mesh), and the tag "Curved face: the cut touches it where you clicked". Each shown body
  has its own clip plane with capping: pieces in their own colour a shade lighter, caught steel red, the part beige
  (with a hatch texture, see below); guessed pieces get no cut face. A dark outline is drawn where the plane meets
  each body. Pieces go solid while a cut is on (the core's `Scene::place` from `state.section.on`).
- **The handle**, ported from `drawCutHandle`: ring 62 px, arrow 56 px, knob 7 px, hit sizes 15 / 10 / 9 px (all
  times the screen scale), on the background draw list so the panels sit above it and the model never hides it.
  When the cut's point is off screen or under the cut bar it moves to the nearest point of the plane that shows.
  The arrow pushes one to one along the arrow as it shows (worked out from the press), the ring turns like a ball,
  Alt+drag turns anywhere, Alt+wheel pushes, the flip button keeps the other side, the distance box takes a number
  and Enter ("mm in" / "mm out" for a face cut, as the browser reads it), a double-click on another face moves the
  cut there (the first click's pick or mark is taken back), Esc or Section again leaves. The tag by the knob says
  "12.4 mm in" or "turned 12°" while dragging, and "Stopped here so some of the part still shows" /
  "Moved N mm so some of the part stays" from the browser's Part C rule (3% of the part always stays).
- **Shortcuts:** Face, X, Y, Z, Pull, Across, View as chips in the cut bar, with the browser's titles on hover.
- **The agent's door:** the view tool's `section` key (which `app.py` fills from `section`, `section_on`,
  `section_depth`, `section_push`, `section_turn`, `section_flip`, `section_through`) is handled by the same
  function the window's own buttons call, a port of `app.js section()`, with the same fields and words. The state
  the tools read carries `section` as the browser's `cutState()` does.

## What works, with the command and what came back

Commands are from PowerShell; `$s` is my scratch folder, the exe is
`prometheus\native\build\Prometheus.exe`; sessions were loaded by a small driver of mine (`drive.py` in the
scratch folder) calling `POST /tool/open_file`, `switch_part`, `set_pull` on my port, as native-a did.

1. **Clean build.** `build` folder deleted, `prometheus\native\build.bat`: exit 0, 19 steps, 0 compiler warnings.
2. **Quick self-check.** `python -B prometheus/tests/run.py quick --port 8783`: "quick: 31/31 checks passed in
   163.9 s".
3. **By hand-like input** (`--section-test`, the window's own mouse and key messages, one a frame).
   `Prometheus.exe --port 8781 --home $s\home-8781 --size 1600x1000 --section-test $s\final\ring.json` with the
   nine-part demo on HookRing, and `...\box.json` with the owner's box. Recorded state after each step:
   - S, move over the ring's floor: 118 triangles lit; click: cut on a flat face of HookRing:1, normal +Z, offset
     -9, "Cut on a face of HookRing:1." (`b-native-ring-1-choosing-flat`, `-ring-2-flat-part-laid`).
   - Drag the knob 40 CSS px (60 px) up: depth -22.416, "Cut faces +Z, 22.4 mm out from the face." The arrow
     showed at 0.868 of its full length and 3.084 px per mm: 60 / (0.868 x 3.084) = 22.41; in the first run of
     the same steps the knob moved exactly 60 px (442.14 from 502.14) (`-ring-3-pushed`).
   - Esc, S, move over the ring's outer wall: 1293 triangles lit (the whole round wall); click: curved, normal
     [0.99966, -0.00159, -0.02618], tag "Curved face: the cut touches it where you clicked" (`-ring-4`, `-ring-5`).
   - Ring dragged 60 px: turned 13.88°, the bar reads "On a face of HookRing:1 · turned 13.9°" (`-ring-6-turned`).
   - Flip button: normal reversed, offset -38.563 (`-ring-7-flipped`). Typed 5 and Enter: depth 5.0 (`-ring-8`).
   - Z chip: "Cut Z.", normal +Z, offset 0 (`-ring-9-chip-z`). Double-click on the cavity: "Cut on a face of
     cavity.", and the Part C words "Moved 0.7 mm so some of the part stays" (`-ring-10`).
   - Right arrow (timeline one step): opening 0.5, the cavity lifted out through the cut and cut where it now is,
     the core's cut face filled (`-ring-11-timeline-step`). Esc: section off (`-ring-12-esc`).
   - Box: X chip, Face chip, click the cavity's front face: flat, normal -Y, "Cut on a face of cavity."
     (`b-native-box-1` to `-box-3`); typed 30: depth 30 in, slider-10 cut (`-box-4-typed-30-in`); a single click
     on slider-9 with the cut on picked it out as without a cut ("slider-9 goes +X."); a double-click on slider-9:
     "Cut on a face of slider-9." (`-box-5`); knob pushed: "23 mm out from the face" (`-box-6`); S: off (`-box-7`).
   - Camera: `view.from` [0.59204, -0.6345, 0.49688], target and mm high identical in every one of the 13 ring and
     8 box readings; opening 0 in all but the one after the timeline step.
4. **The view tool on both sessions, side by side with the browser window.** `python agent.py 8781 demo` and the
   same on 8782 (my reference browser window): 19 calls on the demo, 10 on the box, request and answer kept in
   `$s\agent-native-*.json` and `$s\agent-browser-*.json`. Every answer field identical in 17 of 19 and 10 of 10;
   the two that differ are the first two demo calls, where the browser still had a cut from the session before.
   Examples (native): `section_on {name: "HookRing:1", near: "issue 2"}`, then `section_push 6` -> "Mold closed.
   Section on. Stopped 5.2 mm short, so some of the part still shows." depth 0.762, stopped_mm 5.238;
   `section_push -6` -> depth -5.238; `section_depth 5` -> "Stopped 4.2 mm short…", 4.238; `section_turn [0, 30]`
   with `section_flip` -> turned_deg 26.18, words "−X 34°"; `section "across"` with turn [10, 20] and push -2 ->
   "+Z 15°", depth -1.931; box `section_on {cavity near [0,-300,40]}` with `section_flip` -> "Mold closed. Section
   on. Moved 32.7 mm into the part so some of the part stays.", moved 32.67; `opening 0.5` with `section_on`
   cavity -> "Cavity open. Section on." with the cut on the lifted cavity's face; `section "off"` -> off.
   Refusals in the browser's words: "Nothing has been clicked in the window yet.", "There is nothing called
   "nothing-here" on screen." (with the list), and app.py's own for `section` with `section_on` and a malformed
   `section_on`. `look_from` was [0.59204, -0.6345, 0.49688] in every answer; `opening` moved only when asked.
5. **Switches with a cut on** (HookRing at 0.3 open, cut on a face near issue 2): issues, labels, ways off and
   on, highlight caught-2 and none, hide and show cavity: opening, camera and cut identical in 10 of 10 answers.
6. **3D mouse with a cut on.** `--space-test` after a cut was laid by S and a click: the made-up packets turned
   the view 60.45°; the cut (normal +Z, offset -9) the same before and after.
7. **Frame times** (`--spin 600 --size 1920x1080 --all-parts`, nine-part demo, 41 objects, 27,946 triangles,
   vertical sync on): cut off: frame work median 1.27 ms, 95th 1.52, worst 1.81, 0 frames over 33 ms; cut on (laid
   by S and a click): 1.39 / 1.68 / 2.32 ms, 0 over 33 ms; swap to swap 16.67 ms median both. Native-a measured
   1.24 / 1.53 / 1.93 ms on the skeleton before this job. This module's own time in a drag frame (planes, outline,
   handle, bar), All parts on: median 0.38 ms, worst 0.59 ms over 38 push frames; 0.40 / 0.50 over 37 turn frames.
   The outline for every body is worked out in 0.1 to 0.2 ms after a change; finding all faces takes about 25 to
   30 ms in all, on the worker thread.

## Pictures (all looked at)

In `prometheus/native/pictures/`: `b-native-ring-1` to `-12` and `b-native-box-1` to `-7` (1600 x 1000, PNG), and
beside them `b-browser-*.jpg`: the browser window (my tab on 8782) put in the same cut through the view tool from
the native run's recorded face and point (`section_on` + `section_depth`, or `section` + `section_through` once
turned), then its `picture` tool. The two browser "choosing" pictures were taken by a real click on its Section
button and a hover in my tab. No browser picture for `box-2` (choosing on a half with a cut on), `ring-12` and
`box-7` (section off).

Side by side, the geometry of the cut matches: the same plane, the same bodies cut, the cut faces in the same
places, the handle at the same point. Differences seen: the browser draws name tags, pins and the issue list
(other jobs' work); the browser's cut faces are shaded by its light and a little darker; its caught steel is
striped and its part hatched, mine red and plain beige (below).

## What does not work, or is weak

- (Fixed after the check, see "After the check" below: caught steel's cut faces are now striped, and the part's
  hatch does show as lines, which the checker saw before me.)
- A hand click on a half of a closed mold goes through the see-through steel to the part (the browser's and
  `Scene::click`'s rule), so a face of a half or a slider is chosen by hand only once the pieces are solid: with a
  cut on (I used the X chip first) or with the mold opening. The view tool can name a half at any time.
- (Fixed after the check: the crosshair while choosing is there now.) The handle shows a hand and a move cursor.
- After a curved face is chosen, the core's own hover highlight lights the part's face under the cursor even
  through solid steel (`b-native-ring-5`, the blue rings): that is the core's dynamic highlight drawn on top,
  allowed again once choosing ends.
- A double-click puts back the earlier marks as data (`state.marks`) and the earlier pick, but the earlier marked
  faces are not lit again on screen (their selection owners are not kept).
- `--section-test` moves the real cursor and puts the window on top while it runs. In one run, with two other
  builders running windows, 67 made-up moves found another window under the cursor and the chip clicks were lost;
  run again alone it passed with the same numbers as before.
- The lit face is drawn whole over the model, also where the cut has taken that part of the body away (the
  browser does the same).
- The status text: the core's `text` keeps its own encoding problem with "mm³" in some answers (seen in
  recorded `text`, not mine).

## Not checked

- A real hand on a real mouse, and a real 3D mouse (only the made-up packets of `--space-test`).
- The panels job's real bottom bar (my button and bar follow the browser's places, measured only over the thin
  layer); the caught job's objects being clipped (no such objects in my copy).
- The end cap session (`usecases/endcap`); only the demo and the owner's box.
- Sizes other than 1600 x 1000 and 1920 x 1080; another screen scale than 1.5.
- The MCP door (HTTP only); the safety checks beyond what the quick self-check runs.
- A face cut on another part with All parts on (those faces are not offered, as in the browser).
- The thickness readout on a cut face that the browser shows in its hover card (not in this brief).

## After the check

2026-12-18, second builder on this job, after `reports/check-native-b.md` ("partly"). Same ports (8781 app, 8783
self-check; 8782 not used: no browser run was needed, the browser pictures already in `native/pictures/` were the
reference). My scratch files are in `...\scratchpad\natb2\` (tests, outputs, crops). Every change is inside
`src/modules/section.cpp`, plus notes under my heading in `native/README.md` and this report. No core file changed.

### The checker's faults, one by one

1. **Camera moved once (fixed; it was the test, not the window).** Cause, found in the exe's own log
   (`build\prometheus-native.log`, kept as `natb2\prometheus-native-before-clean.log`): in the checker's failing runs
   the second press of the double-click never became a click (one "mouse click at 901,546" line instead of two). While
   a press is held the window has the mouse captured, so every move of the one real cursor goes to it, wherever the
   cursor is; three builders' tests were moving that cursor at the same time. A move from someone else's cursor between
   the scripted press and release is a drag: the camera turns (pitch to its 89° stop: `view.from` z 0.99985, exactly
   the checker's [0.017, -0.002, 0.99985]) and the click is lost. Shown: the same script with one such move put
   between the second press and release (`"stray"`, see README) and the old behaviour (`"exclusive": false`):
   `view.from` [0.59204, -0.6345, 0.49688] -> [0.01194, -0.01279, 0.99985], no cut moved. Fix: while
   `--section-test` runs, the window takes only the mouse messages the test posted (marked with an unused wParam bit,
   taken off before anything reads them); everything else from the mouse, including Windows' "mouse left", is kept
   out (counted as `mouse_kept_out`). Same script, fixed: camera unchanged, "Cut on a face of slider-9.", and the knob
   drag after it (with another stray move in the middle) pushed exactly 60 px -> 30.73 mm (2.25 px/mm x 0.868).
   A hand on a real mouse is not affected: the filter is only on while a test file runs.
2. **Double-click at the edge pixel picked the slider (fixed; same cause).** Not the pixel: without strays, the
   checker's exact script (`chk\box1.json`, pixel 901,546) laid "Cut on a face of slider-9." in 3 runs out of 3 on my
   side. In the checker's runs the log has only one OCC click for that double-click. Reproduced with the real cursor
   taken over the cut bar between the two clicks (`"msg": "cursor"`): old behaviour gives exactly the checker's record
   ("slider-9 goes +X.", cut still on slider-10, slider-9 picked out, camera unchanged); with the fix: "Cut on a face
   of slider-9.".
3. **First click on the Section button lost (fixed; same cause).** The panels read the real cursor once Windows says
   the mouse left (which it does when another window is under the real cursor); a real cursor moved away between the
   scripted move and press makes the press miss the button. Reproduced with a "cursor" stray after the move: old
   behaviour, the press is lost and the next chip click has no bar to land on (as "cannot place chip:x"); fixed:
   "Section: click a face to cut on it." then "Cut X.". The checker's log shows the failing run clicked right after
   the session's second (exact-faces) result arrived; I did not find anything in the window itself that loses a click
   then.
4. **Stale words (fixed, real).** Reproduced: after "No face there" a click that laid the cut still showed "No face
   there" in the bar; after "abc", typing -4 set the depth but the status text still said "Type a number of
   millimetres.". Causes: the bar note was kept until some other bar action cleared it, and "No face there" was put in
   the bar, which the browser never does (app.js `layCutAt` only says it). Now, as the browser's `syncCut`, every change
   of the cut clears the bar's note; "No face there" is only said; a typed number that moves the cut says where the cut
   is now, with the same sentence as the end of a push ("Cut faces +Z, 4 mm out from the face."); a non-number only
   shows in the bar, as in the browser. Records: `w2` bar empty, reads "On a face of slider-10"; `w4` text "Cut faces
   +Z, 4 mm out from the face.", depth -4.
5. **Typing without clicking the box, and "1s2" -> 1 (not real).** The browser does the same: its distance box only
   takes keys when it has focus (app.js 1519, and the window's key handler at 2462 ignores digits), and it reads the
   number with `parseFloat`, which gives 1 for "1s2" (app.js 1521). Left as the browser has it.
6. **Plain red caught steel, no crosshair, cavity cut face greyer and purpler (all fixed).**
   - Colour: the cap colours were worked on OpenCASCADE's linear values (hexColour reads sRGB), so "0.8 of the colour
     and 0.2 of white" came out pale and grey, and the shade was a flat 0.8. Now the sums are done on sRGB values, as
     the browser does, and lit by the browser's own cap light (pm-gl.js `capLight` with the owner's look, from the
     plane's direction and the camera; rounded to 0.02 so turning the view re-fills the faces only now and then).
     Measured on `b-native-ring-9-chip-z` against `b-browser-ring-9-chip-z`: cavity cut face (131,158,226) before,
     (95,142,219) now, browser (95,145,216). Box pictures side by side: cavity, slider and core cut faces now the
     browser's shades.
   - Stripes: caught steel's cut face is a texture of red and pale-red bands half and half, 8 CSS px a period on
     screen as in the browser (its width in mm follows the zoom, in 4% steps); the texture bytes are written as sRGB.
     Zoomed crops `natb2\zoom-ring9-native.png` and `-browser.png`: the six lumps are striped in both. Difference
     left: the browser's stripes are diagonal on the screen, mine are diagonal in the cut plane (same on a plane
     facing the eye, slanted on a plane seen at an angle).
   - Crosshair: the module subclasses the window procedure (no core change) and answers `WM_SETCURSOR` with the cross
     while a face is being chosen and the mouse is over the model, decided each frame from what the panels say the
     mouse is over. Recorded pointer (`GetCursorInfo`): not choosing "arrow"; choosing over the model "crosshair"; over
     the cut bar "arrow"; back on the model "crosshair"; after Esc "arrow".
7. **Part hatch "reads as plain beige" (not a fault; the first report was wrong).** The checker is right, the hatch
   shows as lines; the first report's sentence is taken out above. The hatch is now also on sRGB values.
8. **3D mouse with a cut (confirmed).** `--space-test --settle 12` with a section test that lays a curved cut on
   HookRing and waits for the 3D mouse reports (`waitSpaceEvents`): after 30 reports `view.from` went from [0.59204,
   -0.6345, 0.49688] to [0.84321, -0.2052, 0.49688] (29° turned) and after all 61 it had turned on; the cut was the
   same in all three records: normal [0.99965, -0.00344, -0.02618], offset 40.287, depth 0, on HookRing:1. Picture
   `natb2\space-mid.png` (mid-turn, cut and handle shown). (The space test itself sends the view home at its end, and
   its smoothing carries on a few frames after that; that is the core's test, not the cut.)

### Re-checked after the changes (clean build)

- Clean build: `native\build` deleted, `build.bat`: exit 0, 19 steps, 0 compiler warnings.
- Quick self-check: `python -B prometheus/tests/run.py quick --port 8783`: "quick: 31/31 checks passed in 160.9 s"
  (first run, no reruns needed).
- Hand-like input: my first runs' `ring.json` and `box.json` again on the clean build: every recorded cut (on,
  normal, offset, depth, turn), camera and opening identical to the first report's 13 ring and 9 box records; the
  native pictures `b-native-ring-*` and `b-native-box-*` are now from this build (looked at: ring-9, box-4; cut faces
  in the browser's shades, caught lumps striped).
- Camera and timeline: unchanged in every record of every run above with the fix on (the only camera moves were in
  the deliberate old-behaviour runs).
- View tool: the 19 demo and 10 box calls again on 8781: answers identical, 29 of 29, to the first report's native
  answers (the browser's were identical to those).
- Frame times, `--spin 600 --size 1920x1080 --all-parts`, nine-part demo with all pulls (41 objects, 27,946
  triangles): cut off median 1.22 ms, 95th 1.55, worst 1.83, 0 over 33 ms; cut on (S and a click) median 1.22, 95th
  2.00, worst 2.59, 0 over 33 ms; swap to swap 16.66 ms. The cut's light now changes while the view turns, which
  re-fills the cut faces now and then: still under 4 ms median and no frame near 33 ms.
- Push accuracy: 60 px along the arrow -> 30.73 mm at 2.25 px/mm and 0.868 of the arrow showing (60 / 1.953 =
  30.72).

### Not fixed, not re-checked

- Not fixed: the stripes' direction on a slanted cut (above). Crosshair over a panel of the panels job is decided by
  ImGui's "mouse wanted" flag, so it follows whatever panels exist; checked only with the thin layer.
- Not re-checked: the endcap session; sizes other than 1600 x 1000 and 1920 x 1080; a real mouse, a real 3D mouse;
  the browser side by side again (I compared with the browser pictures already in the folder, not a fresh browser
  run); the browser's colour for a caught lump with no way out (it uses its own darker red; mine follows the lump's
  own colour, which is the caught job's to set).
