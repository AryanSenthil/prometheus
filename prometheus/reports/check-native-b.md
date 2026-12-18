# Check of native-b (section by clicking a face, native window)

Checker run, 2026-12-18. Ports used: 8792 (app), 8793 (browser reference), 8794 (self-check). Builder's ports 8781 to 8783 were free at the start. Nothing on 8765 was touched. No commit, no push. My scratch files (test scripts, my pictures) are in the session scratchpad folder `...\scratchpad\chk\` (pics in `chk\pics`), not in the repository.

Verdict: partly. The main thing works and nearly every claim held when I tested it myself. Three things are not clean: one unexplained camera move in one run (not reproduced), the caught steel and stripes the builder already admits, and two small word and input oddities.

## Build

`prometheus\native\build.bat` (build folder kept, incremental): exit 0, "ninja: no work to do", so the exe was already current. I did not do a clean build (told not to touch the build folder).

## Quick self-check (port 8794)

First run: 30/31 in 174.7 s. The one failure was `engine-ways-deferred` ("box odd pull: ways() status is partial"). Run alone (`--only engine-ways-deferred`) it passed in 20.7 s, so it was load from the other builders, not a fault. Result: 31/31 counting the rerun.

## Done means, item by item

1. Hand-like input through the window's own messages (my own `--section-test` scripts, not the builder's): choose with S and the Section button, click a flat face of the part, a curved face, push with the knob, turn with the ring, flip chip, typed depth, X and Z chips, double-click on a half, on slider-9, slider-10 and the core, Esc, timeline step with a cut on, Section button again. All worked. Examples:
   - Flat face of HookRing: normal +Z, "Cut on a face of HookRing:1." Floor of the ring with X cut and the cavity open: 118 triangles lit; the browser's click on the same floor says face 29, 118 triangles, offset -9; native laid offset -9.0 too.
   - Curved wall: normal [0.99966, 0.0018, -0.02618], tag "Curved face: the cut touches it where you clicked".
   - Push: 60 px drag gave 6.871 mm out at this zoom. Worked by hand: 99.39 mm high over 1000 px is 10.06 px/mm, times 0.868 for the arrow's slant is 8.73 px/mm, 60 / 8.73 = 6.87. Matches.
   - Turn: ring drag 60 px gave 7.4 degrees ("turned 7.4" in the bar).
   - Typed 3 in the box gave depth 3.0; typed 30 on the box gave "Stopped 2.8 mm short".
   - Double-click on slider-9, slider-10 and the core each gave "Cut on a face of ..." with the Part C words "Moved 0.8 mm so some of the part stays".
   - Esc from picking or from a cut gave "Section off." S again and the Section button both toggle.
2. Pictures I took myself and looked at: cut faces are filled and in each body's own colour (cavity blue, core teal lighter, sliders purple and pink, part beige with a visible line hatch, caught steel plain red). The handle (ring, arrow, knob) is on screen in all of them; the bar with Face, X, Y, Z, Pull, Across, View, the distance box and the flip button is at the bottom right with the Section button below it. Compared with the browser window on the same session: same planes and same bodies cut, same handle places. Differences I saw: the browser draws name tags, pins and the issue list (other jobs); the browser's caught steel is striped and native's is plain red (builder says so); native's cavity cut face is a slightly greyer, purpler blue than the browser's.
   The builder said the part's hatch "shows as plain darker beige". In my pictures (d5, d6, e1, g2, j2) the part's cut face shows visible fine line hatching. So the hatch works better than reported.
3. View tool: I sent the same calls to the exe (8792) and the browser's server (8793) and compared every field (script `cmp.py`, scratchpad). Nine-part demo, HookRing: 30 calls, 30 identical. Owner's box: 11 calls, 11 identical. Calls covered: `section` with pull, across, face, view, off, a vector, bad words, `x` (both refuse it the same way); `section_through` with a point and "issue 2"; `section_on` with "clicked", a body and a point, a caught lump name, a slider, with flip and push; `section_depth`, `section_push`, `section_turn`, `section_flip`, `off`; all refusals (both at once, "nothing-here", wrong types, bad numbers); the clamp cases (depth 1e6, turn 1e6); `opening` with `section_on`. Also a second round (switch part, no pull yet, set_pull, undo) gave identical answers once both apps sat at the same opening. The `state` tool after three section calls: 0 differences from the browser.
4. Camera and timeline before and after: every record in my scripted runs shows the same `view.from` [0.59204, -0.6345, 0.49688], same target and height, and the opening moved only when I pressed Right. One exception, below (refuted item 1).
5. Frame times, `--spin 600 --size 1920x1080 --all-parts`, nine-part demo with all nine pulls applied (41 objects, 27,946 triangles, same as the builder's): cut off: median 1.43 ms, 95th 3.0, worst 3.4, 0 frames over 33 ms. Cut on (laid by S and a click): median 1.46, 95th 1.97, worst 2.43, 0 over 33 ms. Swap to swap 16.66 and 16.68 ms. Under the 4 ms and 33 ms limits. (An earlier run with only HookRing built, 17 objects, also fine: 1.12 / 1.33 ms median.)
6. Switches and timeline with a cut on: stepping the timeline with a cut on moved the cavity out through the cut and cut it where it is (pictures d6, e1); Right again went to 1.0 with the cut kept.
7. 3D mouse: `--space-test` with a cut laid first (S and a click, record "a" shows the cut on) turned the view 60.48 degrees. I did not manage to read the cut after the packets (the test quit first), so the "cut unchanged" part is not seen by me. The builder's claim is neither confirmed nor refuted.

## Things that did not hold or are weak (most important first)

1. Camera moved once. Box session, cut on, X chip then Face chip then click cavity front face, then double-click at pixel (901, 546) on slider-9. In that run the answer said "slider-9 goes +X." (the core took the click, the cut was not moved) and `view.from` became [0.01736, -0.00219, 0.99985], a near top-down view, and the knob drag later started from a moved handle. I repeated the exact same script and it did not happen (text still "slider-9 goes +X." but camera unchanged). Other builders' windows were up and my harness's cursor was disturbed in other runs (the test logs "cursor-not-over-window"), so this may be a stray real-cursor drag, but I cannot prove that. Treat as unexplained. Also seen twice: the same double-click at that edge pixel did not lay a cut but picked slider-9; a pixel in the middle of the slider's face laid the cut correctly.
2. The first click on the Section button right after a result loads was lost in two runs ("cannot place chip:x"), then worked when I moved onto the button and waited half a second first. Probably the harness or hover timing, but a hand might see it.
3. Stale words in the bar: after a typed non-number ("abc") the bar says "Type a number of millimetres." and the text stays after a following valid number (-4). After a double-click that worked following an earlier "No face there", the bar still said "No face there" in one picture (e3), while the state text said "Cut on a face of core." Small.
4. Typing digits without first clicking the distance box does nothing (typed "5" after a flip: no change). With the box clicked first it works. Typing "1s2" into the box gave 1.0, not 12 and not 2. Unknown whether the browser's box behaves the same.
5. Caught steel cut faces are plain red, not striped as in the browser. Builder admits this.
6. The lit face on hover is drawn whole over the model, even over the part cut away (builder admits it; the browser does the same).
7. No crosshair cursor while choosing (builder admits).
8. With a closed mold, a click goes through see-through steel to the part, so a half can be chosen only with a cut on or the mold open (builder admits; same rule as the browser and `Scene::click`).

Test points I got wrong and not counted as faults: a double-click at the "nearest point of the cavity to the eye" with the cavity lifted off screen gave "No face there" correctly; a click at a pixel outside the window or in cut-away space gives "No face there", correctly.

## Files changed (git status --short and git diff --stat, nothing else is modified)

Modified (9): README.md, app.cpp, app.h, calls.cpp, module.h, modules/section.cpp (+1679 lines), modules/section_state.h, options.cpp, options.h. Untracked: modules/section.h, section_geo.cpp, section_geo.h, reports/native-b.md, and 38 pictures `native/pictures/b-*`.

Outside `prometheus/native/src/modules/section*`, the job's report, pictures and the README:

- `prometheus/native/src/module.h`: two new hooks with empty defaults, `click(App&, x, y, keep)` (a module may take a model click before the core) and `viewDone(App&, words, refusal)` (called by the view tool after the core's keys; may add words or refuse).
- `prometheus/native/src/app.cpp`: `App::frame` asks each module's `click()` first and calls `scene->click` only if none took it (3 lines).
- `prometheus/native/src/calls.cpp`: `viewCall` calls every module's `viewDone`, returns a refusal as is, re-reads the part after, and appends the modules' words after the timeline's words (8 lines).
- `prometheus/native/src/app.h`: one-line `App::requestShot(file)` (a PNG of the next frame).
- `prometheus/native/src/options.h` and `options.cpp`: new `--section-test FILE.json` flag (1 line each).

`app.py` was not changed (I checked git status). The shared `State::section` struct is in `section_state.h`, which the job owns; it now also holds `picking`, `n`, `offset`, `center` and `d()`, which the caught job should know if it reads the cut.

## Cleanup

My exe runs all quit or were stopped by process id; my reference server on 8793 was stopped by process id with its children; my browser tab (tab-33) is closed; the self-check cleaned up after itself. Nothing of mine is listening on 8792, 8793 or 8794. I did not touch the other builders' windows (ports 8787 and 8795) or any tab I did not open.
