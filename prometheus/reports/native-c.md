# Native window, job C: panels, switches, issue list, timeline, globe (`native-c`)

Built in `C:\Users\<user>\Documents\prometheus\.swarm\b2\nat-c`, ports 8784 (window), 8785 (browser reference),
8786 (self-check). Nothing was run on 8765, no `mcp__prometheus__*` tool was used, nothing was installed or downloaded,
no commit. Every program I started is stopped (by pid) and my browser tab is closed.

## Changes outside my own files

**No core file was changed.** All code is in `prometheus/native/src/modules/panels*`:
`panels.cpp` (the module), `panels_state.h` (`State::panels`), and two new files `panels_draw.h` (css colours,
helpers) and `panels_icons.cpp` (the browser's own icons from `window/index.html`, redrawn point for point).
Other files touched: `prometheus/native/README.md` (a new section "Panels (job C)" only), this report, and 29
pictures `prometheus/native/pictures/c-*.jpg`.

Two things the core does not offer were done from inside the module, so whoever joins the trees should know:

- **sRGB.** OpenCASCADE leaves the frame buffer converting to sRGB, which washed every ImGui colour out (red badges
  came out pink). The module adds a draw-list callback that turns `GL_FRAMEBUFFER_SRGB` off before the panels draw
  and back on after (only if it was on). The other two jobs' ImGui drawing benefits too.
- **Asking for a frame.** The core draws only on events and resets `App::dirty` after a frame, so a module cannot ask
  for the next frame by setting it. The module calls `InvalidateRect(hwnd)` (WM_PAINT sets `App::dirty`) while play
  runs, while a tooltip waits, while the globe fades after a turn, and after a click in a panel changes what the view
  shows. A small core hook (`App::wantFrame()`) would be cleaner; I did not add one.

## What is built (ported from prometheus/window, not redesigned)

Every panel is an ImGui window with no look of its own; everything is drawn with the draw list in the browser's css
sizes times the window's scale, Segoe UI (regular, semibold, bold), the css colours.

- **Parts bar** (B): header "Parts" and count, one row per part (chevron, name, red count badge, dark when a lump
  has no way out), the current part's pieces and lumps under it (colour chip with the role icon, striped when proposed;
  numbered red chip for a lump, "Issue N · 630 mm³"), the eye on each body, the closed strip of dots. Click a part:
  `App::setPart`. Click a body: picks it out. Eye: hide or show. Hovering a row lights the body on the model;
  hovering a body on the model lights its row.
- **Pills**: Labels (L), Issues (I), Ways (W), All parts (A), with the browser's tooltips. They only set the state and
  call `scene->refresh()`; remembered in `build\prometheus-panels.json` beside the exe (written off the window's
  thread). `--all-parts` wins for its run and is not remembered.
- **What is hidden chip**: the browser's words ("Hidden: cavity", "Showing only issue 2 and the part",
  "Issue 2 picked out"), Show all button, gone when nothing is hidden. Esc: first closes opened issue rows, then
  shows all.
- **Corner**: the axes (X, Y, Z ends, negative ends as rings, faded by depth), a click on an end looks from there;
  the home button. **Faint globe**: three great circles round the current part, dashed behind, a little stronger for
  0.7 s after the view turns (background draw list, under every panel).
- **Issue list** (Issues on and something caught): "6 caught · 3,780 mm³", "lowest 82" (or "score", or "· N
  scoring"), fold button; rows with the number, size, four-step ink meter, score, band word (Plain, Moderate, Hard,
  Revise), chevron; hover on the score gives the band's meaning; a click opens the facts and picks the lump out.
  With Ways off nothing names a way or an axis (the browser's `factText`/`shortReason` rules ported); with Ways on,
  green way chips. Unscored lumps get the browser's plain row.
- **Bottom bar**: transport (start, back, play/pause on Space, forward, end), the timeline (one 24 px marker per
  piece with its drawn icon, step brackets with the step number, caught lumps after a gap, rail and fill, the
  playhead; detail card on hover; click picks out; the playhead and rail drag, Alt drags without snapping), the part
  switcher with `[` `]` when there are two parts or more, and a slot at the right end for the Section button
  (`state.panels.sectionX/Y/W/H`, the section job draws there).
- **Nav cluster** above the bar: zoom drag (lit: a left drag zooms, through the view controller's gesture map), fit,
  3D mouse (green once a device has spoken).
- The window title is the file's name: "assembly.step · Prometheus".
- `state.covered` is set every frame from the panels, as `measure()` does in app.js.

## Checked, with the command and what came back

Pictures: native ones from the `picture` tool (the whole window), browser ones are screenshots of the browser window
on port 8785 (the same session, same tool calls). The screen here is 150% (144 dpi); `--size 1600x900`.

1. **Frame, parts bar, switches, globe, timeline closed / half / open**, nine-part demo, SkewBody:1 with the two
   guessed sliders: `c-nine-closed-native.jpg` / `c-nine-closed-browser.jpg`, `c-nine-half-*`, `c-nine-open-*`.
   HookRing:1 with six lumps: `c-hook-closed-native.jpg` / `c-hook-closed-browser.jpg`. The owner's box:
   `c-box-half-native.jpg` / `c-box-half-browser.jpg` (step-2 bracket with its number). End cap: `c-endcap-closed-*`
   (16 pieces, four step brackets, the pin icon). Hidden chip: `c-hook-hidden-cavity-native/browser.jpg`,
   `c-hidden-only-issue-2-native.jpg`. Issue row opened: `c-hook-row2-open-native/browser.jpg` (same words line for
   line). Ways on: `c-hook-ways-on-native.jpg`. All parts: `c-all-parts-native.jpg`. Bar closed:
   `c-bar-closed-ways-on-native.jpg`. Timeline hover card: `c-timeline-hover-card-native.jpg`. Hover a row lights the
   body: `c-hover-row-lights-model-native.jpg`. I looked at every one.
2. **Each switch by key and by the view tool, state before and after, timeline and camera** (`t_switch.py`, opening
   set to 0.3 first): L, I, W, A each flipped and flipped back, `opening_same: True, camera_same: True` for all four.
   `view {"labels"|"issues"|"ways": ...}` the same, all True. **`view {"all_parts": true}` is refused by the tool
   server** (`prometheus/app.py`: "The call to view has all_parts, which it does not take."); the window side would
   take it (`calls.cpp` handles the key) but the tool never sends it. Not changed (outside the native window); the
   browser window has the same gap.
3. **Remembered between runs**: B and W pressed, window killed, started again: switches `ways: True`, bar closed
   (`c-restart-remembered-bar-closed-ways-on.jpg`); the file read `{"bar_open": false, "ways": true, ...}`. Set back
   by key afterwards.
4. **A new result leaves the timeline and camera**: SkewBody at 0.4 and look_from [1, -0.3, 0.5]; `set_pull` (a
   rebuild) then `guess`: opening 0.4, look_from [0.86387, -0.25916, 0.43193] before and after both.
5. **Dragging** (`t_drag.py`, posted mouse messages with the cursor put at the same place): playhead dragged to four
   places, opening equal to the position under the cursor each time (0.3125, 0.6319, 0.5000, 0.0000; the playhead is
   drawn from the same number, so it stays under the cursor; the timeline is set from the cursor in `draw3d`, before
   the model draws, so model and playhead agree in the same frame). A press on the empty bar: opening unchanged.
   A drag from the parts bar header and one from the transport: look_from unchanged. A drag from the model across
   the issue list: turned -177.6°, which is exactly 750 px at the core's 0.0062/1.5 rad per pixel, so it kept turning
   over the panel. Play: Space, 2 s, opening 0.346 (4 segments at 1.6 s), paused, stayed. Transport: end 1.0, start
   0, forward 0.25, 0.5, back 0.25. Parts bar row click: HookRing:1 became current, opening stayed 0.3. Eye: hidden
   `HookRing:1/cavity`, and back. Issue row click: highlighted caught-2; Esc closed the row (still picked out), Esc
   again: highlighted none, hidden none. Axes: a click on the Z end gave look_from [0, 0, 1]; home gave the home
   direction.
6. **Wheel**: at 1280 x 720 the parts list scrolls under the wheel and the model does not zoom
   (`c-wheel-over-parts-list.jpg`); over the model it zooms (`c-wheel-over-model.jpg`).
7. **Sizes and scalings**: 1280 x 720 and 2560 x 1440 at 150% (the screen's) and at 100% (`PROMETHEUS_UI_SCALE=1`,
   which draws the panels at 1.0 on this 150% screen; the 3D view stays at the screen's): the longest state (HookRing,
   Ways on, row 2 open, chip showing): `c-size-1280x720-150pct.jpg`, `c-size-2560x1440-150pct.jpg`,
   `c-size-1280x720-100pct.jpg`, `c-size-2560x1440-100pct.jpg`. Nothing overlaps or falls off; the parts list and
   issue list scroll when they do not fit.
8. **Frame times**, `--spin 600 --size 1920x1080 --all-parts`, nine-part demo, 41 objects, 27,946 triangles, vertical
   sync on, a shared tool server started first (`spin.py`). Frame work (draw view and panels):

   | run | median | p95 | worst | frames over 33 ms (swap to swap) |
   |---|---|---|---|---|
   | before (the skeleton, HEAD, built separately), run 1 | 1.67 ms | 2.09 | 2.78 | 1 (38.3 ms) |
   | before, run 2 | 1.65 ms | 2.05 | 2.63 | 0 |
   | after (panels), run 1 | 1.68 ms | 2.21 | 4.01 | 0 |
   | after, run 2 | 1.86 ms | 2.37 | 2.93 | 0 |
   | after, run 3 | 1.60 ms | 2.21 | 5.17 | 0 |

   Under 4 ms median, no frame over 33 ms with the panels. Two other builders were using the machine; the one long
   frame was in the skeleton's run. Idle: 0.20 s of CPU in 5 s with nothing happening.
9. **Clean build**: `build` folder removed, `prometheus\native\build.bat`: 0 warnings, 0 errors.
10. **Quick self-check**: `python -B prometheus/tests/run.py quick --port 8786`: `quick: 31/31 checks passed`.
11. **Core tests still hold with the panels** (clean build, box session): `--click-test --input-test`: turn 300 px
    yaw -0.82 to -2.06, tilt stops at ±1.5533, wheel drift 0.181 mm, clicks 1 before and 1 after the drags (drags are
    not clicks), the click test got a face record; no problems in the report.

## What does not work or differs

- **Words line**: not shown by default. The brief asks for one, but the owner had the browser's caption chip removed
  (`reports/look.md`, owner's comments 2), so I followed the browser. It is there as a setting: `"words": true` in
  `prometheus-panels.json` shows the last sentence in a quiet chip above the bar (drawn, not looked at in a picture).
  The file's name is in the window's title bar instead of a top bar; the part switcher is in the bottom bar as in the
  browser.
- `view {"all_parts": ...}` is refused by `app.py` (above).
- The "what is hidden" chip does not say "Cut through the mold"; the cut is the section job's and Show all does not
  touch it.
- The browser's way-out preview (a ghost leaving while the cursor rests on a chip) is not drawn here; the chip under
  the cursor is published in `state.panels.wayLump/wayIndex` for the caught job ("showing a way").
- The timeline marker's card is the panels' own; when the caught job's hover cards arrive, they should skip a body
  whose hover came from a panel (`state.panels.hoverFromPanel`), or there will be two cards.
- With the parts bar closed the turning centre (the middle of the free space) moves while the model stays, so the
  globe is no longer centred on the part. The browser moves the model instead. That is the core's framing rule; I left
  it.
- Tests drive the window with posted messages and the real cursor put on the same spot, with my window set topmost;
  once, a single posted move right after raising the window did not register as a hover (a second move did). A hand's
  mouse sends many moves; I believe this is the test, not the window, but it is not proved.

## Not checked

- A real hand on a real mouse and a real 3D mouse (all input was posted messages).
- A real 100% screen: 100% was emulated with `PROMETHEUS_UI_SCALE=1` on this 150% screen.
- The `words` chip on screen; keyboard focus of other windows while typing elsewhere.
- Hovering way chips with Ways on and an opened row (chips drawn and seen; hover not driven).
- Joining with the section and caught jobs' trees.

## After the check

A second builder took the checker's four faults (`reports/check-native-c.md`), reproduced each one, and fixed the ones
that were real. Ports 8784 (window), 8785 (browser reference), 8786 (self-check). Every change is in
`src/modules/panels.cpp`, plus a few lines under "Panels (job C)" in `native/README.md`. **No core file changed.**
Pictures: `native/pictures/c-after-check-*.jpg`. The screen is 150%, so 900 x 520 window pixels is 600 x 347 css pixels.

1. **Layout below the required sizes: fixed.** Reproduced at `--size 900x520`: the full pills ran into the corner, the
   292 px issue list sat over the model, and the timeline lost room to the full part switcher
   (`c-after-check-900x520-before.jpg`). The cause: the port left out the browser's narrow rules. Those are style.css's
   `@media (max-width: 899px)` and `(max-width: 640px)`, plus app.js's start states (`issuesShut` when narrower than
   900, `barOpen` when 640 or wider). I put the same browser window at 600 x 347 css beside it: there it shows icon-only
   pills, a folded 210 px list, a closed parts bar, the switcher with no "N of M" and an icon-only Section. Ported, in
   css pixels (window pixels over the scale):
   - under 900: the issue list is 240 wide at top 96 and starts folded;
   - under 640: the list is 210 wide, the pills show icons only, the part name is 110 at most with no "N of M", the
     Section slot is 30 wide (`state.panels.sectionW`; job B's button should show only its icon when it gets 30), the
     chip moves to top 42 with the browser's max width, and the parts bar starts closed. That last one lasts only for
     this run. The remembered `bar_open` stays the engineer's choice and changes only when he presses B or the toggle.
   - Two guards the browser does not need, because its flex layout cannot overlap: the pills switch to icons whenever
     the full row would reach the home button and axes, and the "what is hidden" chip never runs into the corner. The
     issue list's header line ("lowest 82") is cut with an ellipsis as in the browser instead of running under the fold
     button. If a parts bar is opened in a very narrow window, the issue list gives up width before it overlaps the bar.
   Result: `c-after-check-900x520-fixed.jpg`, `c-after-check-700x420-fixed.jpg` (both started with `--size`, HookRing,
   caught-2 picked out), and `c-after-check-900x520-list-open.jpg` (the list opened). No panel meets another. The
   folded list still lies over the model's edge. The browser does the same, because its `measure()` keeps
   `inset.r = 0`. At 700 x 420 the timeline's last chips scroll, as the browser's `#tl` does with `overflow-x: auto`.
   They are clipped at the timeline's own edge, 6 px before the switcher, and do not run under it.
   The required sizes again, with the longest state (HookRing, Ways on, issue 5 hidden, row 2 opened):
   `c-after-check-size-1280x720-s150.jpg`, `-2560x1440-s150`, `-1280x720-s100b`, `-2560x1440-s100`. Nothing
   overlaps or falls off. One change follows from the browser's rules: at 1280 x 720 and 150% the window is 853 css
   wide, so the issue list is now 240 wide and starts folded, as the browser's is.
2. **Two tips at once on the timeline: fixed.** Reproduced at 1600 x 900, HookRing at 0.2, with the cursor resting
   on the cavity marker's lower edge (`c-after-check-two-tips-before.jpg`). Cause: a marker answers from 9 to 36 px down
   the bar, while the rail's grab zone starts at 35 and the playhead's grab zone runs to 12, so at the edges both
   answered. The marker drew its card and the rail asked for its tip. Fix: the marker under the cursor wins and the
   rail and playhead are not "hot" there. That matches the browser, where markers sit above the rail. The same spot now
   shows the card alone (`c-after-check-two-tips-fixed.jpg`). The rail alone still gives its tip, seen in a picture.
   The tip "Drag to open the mold. Alt+drag stops anywhere." is the native window's own; the browser has no tooltip on
   the timeline (only an aria-label). I kept it because it does not overlap anything now.
3. **Framing and pinker lumps: framing not real; colour not fixed (not this job's).** End cap, home view, the native
   window at 1600 x 900 and the browser at 1067 x 600 css, the same size on this screen. The box measures 221 x 222 px
   in the native window and 220 x 221 px in the browser, both in pictures 1100 px wide
   (`c-after-check-endcap-framing-native/browser.jpg`). The core's `Viewer::fit` and the browser's `fitHalfH` agree when
   the two windows really are the same size. The checker's 60% most likely came from a browser tab of a different css
   size. The lumps (`c-after-check-hook-colour-*`): native lumps are flat pink-red behind the see-through cavity. The
   browser's are a darker red with stripes and numbered pins. That is the caught view and the piece colours (job D,
   `caught*`) and the core's materials (`mesh_prs.cpp` already sets `#e5483f` as sRGB). The panels draw nothing on the
   model, so I left it.
4. **"( W )" with spaces: not real.** The browser's own tooltip is "…talk over  ( W )"
   (`window/index.html` line 69). Every key tip in the browser is written that way, and the port copies it.

Re-run after the changes (the "Done means" items they could touch):
- Switches by key and by `view`: all flipped and back with `opening_same: True, camera_same: True`.
  `view all_parts` is still refused by the tool server, as before.
- A rebuild (`set_pull` [0,0,1] on SkewBody at 0.4) left opening 0.4 and look_from [0.86387, -0.25916, 0.43193].
- Drags (`t_drag.py`): 16 of 16 playhead drags put the opening under the cursor in four later runs. Two earlier runs
  each had one bad drag, while another builder's window (nat-d) was starting and taking the cursor. The empty bar did
  nothing; drags from the parts bar header and the transport left the camera alone; a drag from the model across the
  issue list turned 177.6°.
- Panels (`t_panels.py`): row click, eye, the chip, Esc order, issue row, the Z axis end and home all came back as
  before.
- Frame times, `--spin 600 --size 1920x1080 --all-parts`: median 1.89 and 2.31 ms, worst 3.88 and 5.14 ms, 0 frames
  over 33 ms.
- Clean build (the `build` folder removed): 0 warnings, 0 errors. The remembered settings file was put back afterwards.
- Quick self-check on 8786: 30/31. Only `engine-ways-deferred` failed ("box odd pull: ways() status is partial").
  Run alone three times it passed once and failed twice. It is a pure engine check with a time budget (`checks_engine.py`
  line 266), and two other builders were loading the machine. It does not touch the native window or any file I
  changed. The checker saw the same failure and passed it alone twice.

Not done, or not re-checked:
- Unscored issue rows in a narrow window: the browser also moves their way chips onto their own line
  (`.is .chips { margin-left: 26px }` under 900). Not ported. The demo's lumps are all scored.
- The wheel over the lists, the `--click-test --input-test` core tests, a real hand, a real 3D mouse and a real 100%
  screen were not re-run.
- Seen once, not followed up: shrinking a running window from 900 x 520 to 700 x 420 with `SetWindowPos` left the 3D
  view black (the panels kept drawing) until restart. Starting with `--size 700x420` draws fine. This is below the
  required sizes and in the core's resize path (no panels code touches GL beyond the sRGB switch). I did not check
  whether the build before these changes does the same.
