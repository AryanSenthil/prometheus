# Native window, job D: the caught view, piece colours, name tags, hover cards, showing a way

Builder D, in `.swarm/b2/nat-d`. Ports 8787 (my tool server and the native window), 8788 (a second tool server with
the browser window in my own browser tab, the reference), 8789 (the quick self-check). Port 8765 was never called.

## Changes outside `src/modules/caught*` (for whoever joins the three trees)

- `src/options.h`, `src/options.cpp`: one general flag, `--test KEY=VALUE` (repeatable), kept in
  `Options::test` (a `std::map`) for any module to read its own test settings. Seven lines. Used here for
  `caught.hover`, `caught.hover_after`, `caught.highlight`, `caught.labels`, `caught.issues`, `caught.ways`,
  `caught.show_way`, `caught.lump_alpha` (and a `caught.part` key that does not hold: see below).
- `prometheus/native/README.md`: my module's row in the table (it names the new files) and a section
  "Caught (job D): notes" at the end. CRLF kept.
- New pictures in `prometheus/native/pictures/`, all named `d-*`.

- After the check (see the last section): `src/calls.cpp` (view tool: a module's refusal may carry its own "do" after a
  line break, else the tool server's hint; a module may add a sentence to the view answer through
  `st["view_words"]`; 11 lines) and `src/module.h` (comments saying so, 4 lines).

No change to `app.*`, `scene.*`, `viewer.*`, `overlay.*`, `state.h`, `main.cpp`, `mesh_prs.*`,
`timeline.*`, `result.*`, `CMakeLists.txt`, the Python app or the browser window.

My files: `src/modules/caught.cpp` (the module), `caught_state.h` (`State::caught`), `caught_geom.h/.cpp`
(ported from `window/app.js`: `touching`, `assignColors`, `heldBy`, `holds`, `previewOffset`, the words),
`caught_prs.h/.cpp` (the stripes object and its small GLSL program).

## What is in

1. **Piece colours**, ported as the browser's rule: cavity `#3d7be0`, core `#14a394`, side pieces by kind from the
   owner's sets (sliders purple to pink, lifters indigo, ejectors slate), touching pieces of one kind never share a
   shade, a piece keeps its shade across builds in this window (remembered per session and part, as the browser's
   localStorage), red never used for a piece. Applied in `resultArrived` with `MeshPrs::setColour`; no edit to
   `scene.cpp`. The same shades come out as in the browser on the same session (see the box and SkewBody pictures:
   slider by slider the same colour in both windows).
2. **The caught view** (C with A's stripes and B's lines): each lump faint red glass (dark red when it has no way
   out), diagonal red stripes fixed to the screen on the part's faces that hold it (`heldBy` ported; drawn by a
   small OpenCASCADE shader program, 8 px apart times the screen scale, as `pm-gl.js`), thin red lines along and
   against the pull from the lump to where the part is in the way with a short bar there (dashed and faint when
   nothing is in the way), a numbered pin per issue (round red; a dark square with no way out; a small hollow pin
   for a speck). A lit issue (hovered on the model or on its pin, its row hovered through
   `State::caught.listHover`, picked through `State::highlighted`, or its way being played) draws its lump
   stronger, its stripes wider, every line from about thirty points, a ring round its pin; the other issues go
   quieter. Everything follows `state.issues`; with Issues off only a lump the agent is showing stays (as the
   browser). The part is never hidden by any of this. A click on a pin picks its lump and posts the browser's
   click record (`onPin: true`); a second click lets go.
3. **Name tags** (Labels): a white pill per piece and the part, a thin leader and a dot in the piece's colour,
   dashed border for a proposal, the browser's six spots tried in turn (and two more, below), never on another tag,
   a pin, a way's words or the space `State::covered` gives the panels. Drawn on ImGui's background list. Nothing
   is computed when the camera is still (no frames are drawn then).
4. **Hover cards** on a body and on the picked one, the browser's card: piece (name, kind, "goes ..., mm, step N
   (moves with k more)", faces it forms, proposed / from the pull / decision dN), caught lump ("Issue N", size,
   demolding score and band word Plain / Moderate / Hard / Revise or "scoring...", the two hold lines, the engine's
   note), part (pull), another part with All parts on ("click to make it current"). Hover goes through see-through
   steel to the part or a lump, as a click does.
5. **Showing a way**: the view tool's `show_way` (`{issue, way, hold}` or `"off"`) plays that way on the model
   whatever the Ways switch says: a green ghost of the lump going out (a lifter leans out then rides with its half),
   the dashed green path, the green hollow arrow. Once (1.5 s) or held until `"off"`. With Ways on, the arrows of
   every lump show at rest (best way faint, all ways with their words when lit), and the cards name the ways,
   as in the browser; a chip the panels hover (`State::caught.chipLump/chipWay`) plays that way.

**Words.** The brief asks for a piece's direction "in words", and no axis code in a card with Ways off. So with Ways
off, tags and cards say directions against the pull ("along the pull", "against the pull", "sideways",
"sideways, tilted 20° toward the pull", "sideways then against the pull") and the part's pull as "pull straight
up" / "pull tilted 45° from straight up". With Ways on they say exactly what the browser says ("+X 20°",
"−Y 18° → −Z", "pull +Z", "way out: lifter −Y 30°, then +Z"). This is a change from the browser's tags, which
always show axis codes; say if the axis codes should stay in the tags.

## Checks, with the commands and what came back

Driver scripts are in my scratch folder (`...\scratchpad\natd\`: `drive.py` posts to one port only, `shot.sh` runs
the exe with `--port 8787 --home <my home> --report --shot --quit`, `pics.py` takes the same view in both windows
with the `picture` tool). Sessions: the nine-part demo with every pull from `assembly.json` and `guess` on
SkewBody:1, the owner's box (`open_file .../usecases/box/session.json`), the end cap (`.../endcap/session.json`).

**Colours, by program** (`report.caught.colours`, worked out on every result: every pair of pieces whose steel
touches, the halves included, compared colour for colour; every piece's colour through the browser's `forbidden`
hue test):
- the box (8 pieces): 14 touching pairs (slider-10/11 46.2 mm², slider-10/12 9.8 mm², each slider with the
  cavity or core, slider-11/core along an edge 4.5 mm, ...), **same colour: none, red or green: none**. slider-9
  and slider-10 share `#8b46e6` and do not touch.
- the end cap (16 pieces: 10 lifters, 3 sliders, a pin, the halves): 22 touching pairs, **same colour: none, red:
  none, clashes: none**.
- the nine-part demo, every part: same colour none, red none.
- Touching worked out in 4.5 ms (SkewBody side pieces) to 75.6 ms (every pair, halves included, for the check);
  kept by the meshes' content, so a rebuild that leaves the pieces alone costs nothing.

**Nothing names an axis or a way with Ways off** (`report.caught.words_check`, every card and tag of every part read
back with Ways off): demo 61 read, 0 naming an axis or a way out; end cap 33 read, 0.

**`show_way` through the `view` tool with Ways off** (native window on 8787, HookRing:1):
- `view {"show_way": {"issue": 2, "way": 1, "hold": true}}` → `showing_way: {issue 2, lump caught-2, way 1,
  kind lifter, hold true}`; picture `d-showway-native.jpg` (ghost, path and arrow; the browser's
  `d-showway-browser.jpg` for the same call).
- `view {"show_way": "off"}` → `showing_way: null`.
- `{"issue": 9}` → refused: "There is no issue "9" on HookRing:1. Issues: issue 1, ..., issue 6.";
  `{"issue": 2, "way": 3}` → "Issue 2 has 1 proved way; there is no way 3."
- `{"issue": 3}` (once) → playing, and 2.5 s later `showing_way: null` by itself.
- With Issues off and a way shown (`--test caught.issues=0 --test caught.show_way=2:1:1`): only that lump, its
  stripes, lines and way show (`d-showway-issues-off-native.png`).

**The camera and the timeline never move** (`sw2.py`: opening 0.3 and home, then each call below, comparing
`opening`, `look_from` and every piece's offset with the start): `labels` false and true, `issues` false and true,
`ways` true and false, `highlight caught-2` and none, `show_way` hold, `"off"`, and 2 s later: all 11 equal.
A pin click (posted as window messages to my window, `pinclick.py`): `clicked` → "You clicked caught-3, a caught
lump.", highlighted caught-3, opening and look unchanged; a second click: highlighted none.

**Tags through a full circle** (`--spin`, one degree a frame, every frame's tags checked again for overlap with each
other and the pins and for leaving the free space):
- the box at opening 0.4, 1920x1080, 360 frames: 8 to 9 tags a frame, **0 overlaps, 0 on the panels**.
- HookRing with All parts, 600 frames: 3 tags a frame, 0 overlaps, 0 on the panels.
- HookRing with a way held playing, 600 frames: 1 to 3 tags, 0 overlaps, 0 on the panels.

**Frame times**, nine-part demo, All parts on, `--spin 600 --size 1920x1080`, exact faces, vertical sync on, run
twice, before (the tree as it came, built in a copy in my scratch folder) and after, interleaved:

| run | frame work median | p95 | worst | frames over 33 ms (swap to swap) |
|---|---|---|---|---|
| before 1 | 1.26 ms | 1.62 | 2.31 | 0 |
| after 1 | 1.30 ms | 1.57 | 2.09 | 0 |
| before 2 | 1.27 ms | 1.54 | 1.97 | 0 |
| after 2 | 1.19 ms | 1.59 | 2.28 | 0 |

Labels off (same run, `--test caught.labels=0`): median 1.28 ms; labels on, same build: 1.42 ms. A way playing:
1.30 ms. Box with 9 tags: 1.09 ms. LipCup with a lit issue: 1.13 ms. All far under 4 ms.
One hitch was found and taken out: the first hover on an issue cost one frame of 682 ms (shown on the status line),
very likely the GPU making the stripe programs for the lit look. Every look is now drawn once as an invisible speck
when the first result arrives; with a hover 3 s after the result, the slowest frame after the first second was
17.5 ms (`caught.slowest_frame_ms_after_first_second`; that number is not taken with `glFinish`, so it includes
waiting for the screen).

**The core's own tests still pass with the module in**: `--click-test --input-test`: a click in the middle is a
click on HookRing:1, face 29; drags turned the view (yaw −0.82 → −2.06), and `clicks_before` = `clicks_after` = 1
(drags are not clicks); the wheel kept the point under the cursor (drift 0.1 mm).

**Clean build**: `prometheus\native\build` deleted, `build.bat`: 20/20 steps, 0 warnings, 0 errors.

**Quick self-check**: `python -B prometheus/tests/run.py quick --port 8789` (run while my other tests and two other
builders were using the machine): 30/31, `engine-ways-deferred` FAIL ("box odd pull: ways() status is partial");
run again alone (`--only engine-ways-deferred`): PASS, 1/1 in 21.4 s. That check is the engine's, which I did not
touch. A last run of the clean build (All parts, `--spin 600`): frame work median 1.76 ms, p95 2.16, worst 2.9, none
over 33 ms (the self-check was running beside it); colours and words checks as above.

## Pictures (all in `prometheus/native/pictures/`, looked at by me)

Native at 1600x1000 (or 1920x1080) beside the browser in my tab (a narrower pane), same session and view:
- nine-part demo, one part: `d-skewbody-native.jpg` / `d-skewbody-browser.jpg` (two guessed sliders, opening 0.3);
  All parts: `d-allparts-native.png` / `d-allparts-browser.jpg` (the browser shot is fitted, mine from home).
- the owner's box at 0.4: `d-box-native.png` / `d-box-browser.jpg`; the end cap at 0.5: `d-endcap-native.png` /
  `d-endcap-browser.jpg`.
- the ring: `d-ring-issues-on-*`, `d-ring-issues-off-*`, `d-ring-labels-off-*`, open: `d-ring-open-*`.
- the lip cup: `d-lipcup-issues-on-*`, `d-lipcup-issues-off-*`, Ways on: `d-lipcup-ways-on-*`.
- hover cards: `d-card-slider-native.png` (slider-1, "goes sideways, 249.7 mm", "proposed by the engine"),
  `d-card-lump-native.png` (LipCup issue 1, 16,582 mm³, score 27 Hard, the two hold lines, the note).
- a way shown: `d-showway-native.jpg` / `d-showway-browser.jpg`, `d-showway-issues-off-native.png`.

## What does not work, or differs from the browser

- (Fixed after the check, see the last section.) **Lumps show through everything.** They sit in OpenCASCADE's `Topmost` layer at 0.18 (0.4 lit) so they show
  through the part and the halves, as the browser shows them; but they also draw over solid steel in front, a little
  stronger than the browser's faint show-through. In the default layer they did not show at all where the part
  hides them (most of the ring's lumps).
- **Tag anchors** are the pieces' middles, not the browser's test of which point of a piece the eye can see; a piece
  hidden inside solid steel still gets a tag, and middles crowd more, so I added two spots below the browser's six.
  On the end cap at 0.5, 12 of 17 tags are drawn; left out for want of a free spot are lifter-8, lifter-10, the
  cavity and the part (the browser shows the first three), and pin-1 whose point is behind the timeline
  (`report.caught.tags` says why for each). The words "sideways then against the pull" are longer than "+X → −Z".
- **With All parts on**, only the current part shows its caught steel; the browser leaves the other parts' stripes
  on (it seems incidental there); say if they should stay.
- (Fixed after the check, see the last section.) **The view answer's sentence** does not say "Showing issue 2 going out its way 1 ..." as the browser's does: the
  core writes that sentence after the modules; the answer's `showing_way` carries it. A refused `show_way` gets the
  core's generic `do` ("Ask without show_way for now.").
- **Colours in the panel layer**: ImGui is drawn while the view's sRGB conversion is still on, so every colour given
  to ImGui comes out lighter than written (the core's own timeline knob shows it). My module reads
  `GL_FRAMEBUFFER_SRGB` each frame and compensates its own colours; the panels job will meet the same. The general
  fix (turn the conversion off around ImGui's drawing in `overlay.cpp`) is a core change I did not make.
- `--test caught.part=NAME` does not hold: the window's next result puts the tool server's current part back.
  I switched parts with `switch_part` instead.

## What I did not check

- Hover with a real hand on the mouse: the hover path (OpenCASCADE's detection under the cursor, through
  see-through steel, only while the window is in front) was not tried by hand; the card pictures use
  `--test caught.hover`. Pins were clicked through posted window messages, not a real mouse.
- The panels' hooks (`listHover`, `chipLump`/`chipWay`): no panels exist in this tree, so they were not driven.
- A section cut with the stripes: the stripe program clips with the view's planes in code, but the section module
  is empty here, so no cut was ever shown.
- A real 3D mouse; DPI scales other than this screen's 1.5.
- The lip cup's thirteen-piece collapsing core (the end cap's sixteen pieces were checked instead).

## After the check

A second builder took up the checker's five faults (`check-native-d.md`), on ports 8787 (window), 8788 (browser
reference, my own tab, closed after) and 8789 (self-check). Scratch scripts: `...\scratchpad\natd2\` (`crash.py`,
`check.py`, `shot.ps1`, `run.ps1`). Everything started was stopped by process id; port 8765 was never called.

### Fixed

1. **The crash after setting pulls part by part.** Reproduced first: the checker's sequence (open
   `demo/assembly.step`, `switch_part` + `set_pull` for each part of `assembly.json`) killed the window 2.1 s after the
   last `set_pull`, exit code -1073741819. Cause as the checker said: `Scene::install` calls `refresh()` (so `shown()`)
   before `resultArrived()`, and `shown()` indexed the old result's stripe lists with the new result's lumps. Fix, in
   the module only: each part's objects now carry the result they were built for (the part's and lumps' AIS objects,
   held so no new object can reuse their address), and `shown()`, `applyLooks()`, the hold lines and the card use
   them only when they fit the part on screen; until `resultArrived` they are left alone. After: the same sequence 4
   times on fresh homes (three on the first fixed build, one on the final build), alive 40 s after the last pull every
   time.
2. **No diagonal stripes.** Reproduced: `--shot` of HookRing:1 closed from the saved nine-part session showed flat
   purple held faces (`d-ring-closed-before-native.png`). Two tests found the cause: the stripes were displayed (the
   report's new `caught.stripes`: 8 to 11 triangles per lump, all shown), and with the program off the held faces
   came out red, so the program ran but drew no stripes. Its numbers (stripe spacing, colours, look) were pushed as
   uniforms; OpenCASCADE hands those to the GL program once, and when every object using the program is removed (every
   new result removes the old stripes) it frees the GL program and makes it again without them: spacing 0, so no
   stripes, which is why the first result of a window had stripes and later ones did not. Fix: the numbers are written
   into each program's source. And a failure is no longer silent: a printer on OpenCASCADE's messenger catches
   "Failed to compile ... [prometheus_stripes_...]", turns `StripePrs::shaderOk` false, gives the held faces a plain
   red tint and puts a problem in the report. Tested with `--test caught.stripe_break=1` (a line that does not
   compile): problem reported, `stripe_program_ok` false, red tint (`d-ring-stripes-fallback-native.png`). After: the
   hatch shows on lumps 2, 3 and 6 in the shot (`d-ring-closed-after-native.png`, beside `d-ring-closed-browser.jpg`)
   and in a live window after the crash sequence and two part switches (`picture` tool).
3. **Lumps over solid steel in front.** Reproduced: LipCup:1, opening 0.4, home: a purple patch and full red rings
   over the cavity block (`d-lipcup-04-before-native.png`). The browser does draw caught steel faintly where things hide
   it (pm-gl.js step 6b, 0.16, lit 0.30, depth test reversed), but faintly. OpenCASCADE has no reversed depth test for
   one object, so now: the lump stays in the model's layer (solid steel in front hides it like anything else, and its
   pick/highlight too), plus a faint copy without edges in the `Topmost` layer (0.14, lit 0.30), so a hidden lump reads
   faint and a lump in view about as before (the lump's own glass takes the rest of 0.18 / 0.4). After:
   `d-lipcup-04-after-native.png` (a faint tint, no rings) beside `d-lipcup-04-browser.jpg`; on the closed ring the
   lumps behind the wall show as faint red boxes as in the browser. A consequence: hovering where the part's wall is in
   front of a hidden lump now finds the part (nearest first), not the lump; the pins still find every lump.
4. **The view answer's words.** With a small general core change (`calls.cpp`, `module.h`): a module may add a
   sentence to the view answer (`st["view_words"]`) and give its own "do" after a line break, or none, so the tool
   server adds the tool's argument list as it does for the browser. Answers now, native and browser side by side, all
   identical: hold: "Cavity opening. ... Showing issue 2 going out its way 1, until told to stop."; once: "..., once.";
   `{"issue": 9}`: error "There is no issue "9" on HookRing:1." do "Issues: issue 1, ..., issue 6."; `{"issue": 2,
   "way": 3}`: error "Issue 2 has 1 proved way; there is no way 3." do "view needs nothing. Optional: opening, ...".
5. **Leaders and dots across tag words.** Reproduced on the end cap, `look_from [0.2,-1,0.1]`, opening 0.5. Fix: all
   leaders and dots are drawn first and every pill after them, so no leader or dot crosses a tag's words; and a tag
   first tries spots that keep off the other tags' dots, then the old spots (so no tag is lost for it; the report
   marks a tag that had to sit on a dot with `over_a_dot`). After: `d-endcap-side-after-native.png`, 11 tags, no
   line or dot over any words (one tag, lifter-8, sits over another piece's dot). The words "sideways then against the
   pull" are unchanged: shorter words are the owner's call (the first builder asked).

Also: a picked lump's highlight was drawn over solid steel; it is now in the model's layer like the lump
(`d-showway-picked-after-native.png`: issue 2 picked and its way held, closed mold).

### Re-run after the fixes (final code)

- Camera and timeline never move: opening 0.3 and home, then labels, issues, ways off/on, highlight caught-2 and none,
  `show_way` hold, `"off"`, a once-showing and 2.5 s later: all 11 equal (`check.py`).
- `show_way` with Ways off through the view tool: answers above; once-showing ended by itself within 2.5 s.
- Tags through a full turn (`--spin`, 1920x1080): box at 0.4, 360 frames, 9 tags, 0 overlaps, 0 on panels; end cap at
  0.5, 360 frames, 12 to 16 tags, 0 overlaps, 0 on panels; nine parts All parts, 600 frames, 3 tags, 0 and 0.
- Colours on those runs: box 8 pieces, 14 touching pairs, same colour none, red none; end cap 16 pieces, 22 touching
  pairs, none, none.
- Frame times, nine parts, All parts, `--spin 600 --size 1920x1080` (machine shared with two other builders): tags on
  median 1.39 ms, p95 1.74, worst 2.18; tags off 1.68 / 2.11 / 2.55 (noise); box 1.54 ms; end cap 2.22 ms (p95 2.6,
  worst 3.04). No frame over 33 ms in any run. The faint copies add one object per lump (41 objects on the nine parts).
- Clean build: `build` deleted, `build.bat`: ninja ran through "[19/20] Linking CXX executable Prometheus.exe" and "Built:", 0 warnings, 0 errors.
- Quick self-check `run.py quick --port 8789`: 30/31; `engine-ways-deferred` FAIL ("box odd pull: ways() status is
  partial"), and alone twice more: FAIL both times (21 to 23 s). It calls the engine directly (no window), whose
  `ways()` has an 8 s budget and answers "partial" when it runs out; the machine was carrying other builders' builds
  and self-checks (16 Python processes). No Python or engine file was changed here (`git status`: only native files).
  The first builder saw it pass alone; I could not get a quiet machine to show it.

### Not fixed, not re-checked

- Not changed: the tag words with Ways off ("sideways then against the pull") and the anchor being a piece's middle.
- Not re-checked after these changes: hover cards with a real mouse and the pin click by posted messages (the hover
  path changed only in which body is nearest when a hidden lump is behind the part's wall), the core's
  `--click-test --input-test`, the browser pictures of the box, SkewBody and All parts (the colour code was not
  touched), stripes under a section cut (no section module here; the faint copies hide while `section.on`, untested),
  and the panels' hooks.
