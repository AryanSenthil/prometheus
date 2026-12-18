# Report: a new look, a components bar, Fusion's timeline (id `look`)

## Section by face, and moving (brief `web-w`)
Checked on my own app (port 8783, its own home in my scratch folder) in my own browser-pane tab, fronted while measuring (a tab in the background gets no animation frames, and my first timing run, taken that way, is thrown away). Window 1362 × 1219 CSS pixels at 1.5× pixels, 60 frames a second. Data: the nine-part demo with every pull from `assembly.json` (HookRing current, 6 caught, All parts on) and the owner's box (`demo/usecases/box/session.json`, 20 decisions replayed, 8 pieces). Real clicks, drags, keys and typing where it says so; scripted pointer events elsewhere. Files changed: `window/app.js`, `window/index.html`, `window/style.css`; in `app.py` and `TOOLS.md` only the `view` tool. Pictures: `reports/web-w-*.jpg` (taken with the app's own `picture` tool). Tab closed and app stopped afterwards.

**Part A: section by face**
- **Section (or S)** now waits for a face: the cut bar opens with "Click a face to cut on it" and the chip says "Choosing a face to cut on". Moving over the model fills the face under the cursor faintly in the accent blue with a darker outline, on whatever body it is: the part, a half, a slider, a caught lump (`web-w-choosing-a-face-curved-lit.jpg`, the round boss on the box). It is drawn over the model, so it shows on see-through tooling too. While choosing, the hover card is not shown. Dragging still turns the view.
- **Click a face:** the cut lies on it, through the clicked point; the side towards the eye goes, so you look into the material. Flat face: that face's plane. Curved face: the plane touching it at the clicked point (square to the smooth normal there), and a small tag by the handle says "Curved face: the cut touches it where you clicked". Checked with real clicks: the box's inside floor (flat, +Z), the round boss (curved; the engine's `faces` calls that face a cone, radius 4.5).
- **How flat is decided:** the window's faces are smooth patches of the mesh, and one patch can hold a flat face plus slightly slanted faces running on from it (the cavity's front face shared a patch with faces up to 11 mm off its plane). Flat means the triangles lying in the clicked triangle's own plane (corners within 5 µm) make up at least a third of the patch's area; then only those are lit and the cut lies in that plane. Results: cavity front 99.9% in plane, flat; box outer walls and slider faces 100%, flat; the boss 0.1%, curved. A small flat land that is under a third of a larger rounded patch would be called curved (the cut is still in its plane, only the tag is wrong). Not seen, not ruled out.
- **Then, without another tool:** the arrow pushes, the ring turns, the flip button keeps the other side, a double-click on another face moves the cut there (the first click's pick or mark is taken back), Esc or Section again leaves. The Face chip goes back to choosing while the cut stays. X, Y, Z, Pull, Across, View stay as chips. The bar shows "On a face of slider-9 · turned 23°" and a number box: the distance from where the cut was laid ("mm in" for a face cut, into the material). Typing a number and Enter sets it. While dragging, the tag by the knob shows "+12.4 mm in" or "turned 12°".
- **Push is one to one:** the plane follows the cursor exactly along the arrow as it shows on screen, worked out from the press point so it cannot drift. Real drag on the box floor cut: 34 px up with the arrow at 0.868 of full length and 2.879 px per mm gave 13.606 mm; 34.05/(0.868 × 2.879) = 13.62. When the arrow points almost at the eye (under 0.2 of its length) up and down pushes at the screen's scale.
- **The handle:** a ring of fixed size on screen (62 px) lying in the plane, a knob and a 56 px arrow; hit sizes knob 15 px, arrow 10 px, ring 9 px. It sits at the clicked point; when that is off screen or under the issue list or the cut bar, at the nearest point of the plane that shows. Drawn over the model, so the model never hides it.
- **Never moves the timeline or the camera:** box at 0 open, home view: before Section, after the click on the floor, after the real push drag and after the real ring drag: timeline 0 and the eye (from [0.59204, −0.6345, 0.49688], target [0, −4.514, 14], 423.35 mm high) identical in every reading. Ring at 0.3 open: after laying a cut by a scripted click, timeline 0.3 and the eye identical.
- **Switches with a cut on:** on the ring with a face cut, each of Labels, Issues, Ways, All parts flipped and back: timeline, eye and cut (normal, offset, depth) identical in all 8 readings. Pictures with the caught view on: `web-w-caught-view-cut-on-ring-face-near-issue-2.jpg` (caught steel's cut in its red stripes, pins 1 to 6), `web-w-caught-view-cut-all-parts-and-ways-on.jpg`.
- **Pictures:** flat face on the part, laid and pushed 1 mm (`web-w-part-flat-face-laid.jpg`, `-pushed-1mm`); on a half (`web-w-half-flat-face-laid-by-tool.jpg`, `-pushed-30mm`, and `web-w-half-face-ring-open-0.3-pushed-20mm.jpg`); on a slider by double-click, pushed 12 mm (`web-w-slider-flat-face-by-double-click-pushed-12mm.jpg`); curved, typed 3 mm in (`web-w-curved-face-typed-3mm-in.jpg`); turned 23° by a real ring drag (`web-w-curved-face-turned-23deg-by-ring.jpg`); then flipped with the button (`web-w-curved-face-turned-then-flipped.jpg`); through the view tool on the last clicked face (`web-w-view-tool-on-clicked-face-pushed.jpg`).
- **The `view` tool** (checked over HTTP on 8783): new `section_on`: `"clicked"` (the face clicked last) or `{"name": piece, lump or the part, "near": point}` (that body's face nearest the point; `near` may also be `"clicked"` or `"issue 2"`), and `section_depth` (mm from where the cut was laid). `section_turn`, `section_push`, `section_flip` combine with it. Answers carry `section.face` (`name`, `role`, `flat`, `point`, `normal`, `moved`), `depth`, `turned_deg`. Checked: cavity near [0, −300, 40] → its front face, flat, depth 0; then depth 30; HookRing near "issue 2" → flat face, cut through the caught lump; "clicked" after a click on the boss → curved, then push −2 → depth 2 (push is along the normal, which looks out of the material, so a negative push goes in); turn [0, 30] and flip → turned 29.53°. Refused in words: an unknown name (lists what is on screen), `section` and `section_on` together, a malformed `section_on`, "clicked" with nothing clicked yet. Today's arguments unchanged. In the window, `prometheus.section({pick, face, depth})` and `prometheus.faceNear(name, point)` and `pickAt(x, y)`, `project(point)` for checks.
- **Kept from before:** the Part C rule (some of the part always stays). If a face cut would take the whole part away, the cut stops where 3% stays and the tag says "Moved N mm so some of the part stays". Not met in these checks.

**Part B: what felt junky, measured, then fixed.** Delay is from the mouse move to the end of the frame that shows it (the next animation frame, the GPU finished); the screen adds its own frame or two, which a page cannot measure. Frame work is one full redraw, GPU finished. All in ms, median / 95th percentile / worst.

| | before | after |
|---|---|---|
| Ring, All parts: frame work | 1.7 / 2.4 / 2.4 | 2.0 / 2.5 / 2.9 |
| Ring: turn delay (90 moves) | 8.8 / 15.6 / 16.2 | 8.7 / 15.0 / 20.0 |
| Ring: pan delay | 10.3 / 17.1 / 18.3 | 8.7 / 15.1 / 18.1 |
| Ring: zoom delay | 7.3 / 15.1 / 17.8 | 8.6 / 14.8 / 15.3 |
| Ring, cut on: frame work | 1.6 / 1.9 / 2.1 (tab not in front) | 2.0 / 2.7 / 2.8 |
| Ring, cut on: turn delay | not measured in front | 9.3 / 16.4 / 18.8 |
| Box: frame work | 1.5 / 1.8 / 1.9 | 2.0 / 2.5 / 2.9 |
| Box: turn / pan / zoom delay (median) | 9.6 / 7.8 / 7.9 (worst 21.1) | 10.2 / 10.7 / 8.0 (worst 21.6) |
| Box, cut on: frame work; turn delay | 1.4 / 1.8 / 2.1; 11.1 / 16.4 / 17 | 2.2 / 3.0 / 3.1; 10.2 / 16.1 / 19.3 |
| Box: hover check (pick) | 0.3 / 1.1 / 1.7 | 0.3 / 0.9 / 1.4 |
| Box: choosing a face, curved face lit: frame work | (new) | 2.8 / 4.0 / 4.0 |
| Box: pushing the cut, delay | not measured | 10.6 / 16 / 20.6 |

So the drawing is not what feels junky here: every frame is done well inside one 60 Hz frame, before and after. The faults were in how the mouse is read:
1. **A shaky click was taken for a drag.** 4 px or more between press and release: the click was lost and the view turned 0.3 to 0.7°. After: under 6 px is always a click, and a quick press (under 260 ms) that moved under 12 px is a click too, with the view put back. Measured: 2, 4, 5, 6, 8, 10 px all clicks, view unchanged; 14 px a turn; 8 px held 350 ms a turn. The click lands where the button went down.
2. **A lost release left the view turning.** If the release never arrives (the window loses the mouse mid drag), plain moves with no button kept turning it: 42.6° from 100 px. After: a lost capture, or any move with no button held, ends the drag: 0° after the loss.
3. **The view turned about the middle of the screen, not about what he grabbed.** After zooming in on a point, a turn swung it away: 6 wheel notches then a 42° turn slid the grabbed point 116 px (another point, 24 px); 12 notches, 279 px. After: the turn is about the point under the cursor at the press (or the middle of the part over empty space): 0 px in both scripted cases, and 0.4 px after a real drag of 72° and 36°. The faint globe sits on that point while turning and goes back 0.7 s later.
4. **The cut's handle could be off screen.** Cut X, 12 notches in towards a corner: the handle was at (−568, 1859), out of reach. After: drawn at (262, 1076) on the plane, inside the window.
5. **Pushing lagged behind the cursor at steep angles** (a damping factor under 0.625 of the arrow's length, applied step by step). Box, 40 px drags: expected 23.15 mm, got 22.23; expected 35.43, got 22.23. After, on the ring: x, y, z (60 px) and three steep directions (40 px) all exactly as expected (for example 25.84 expected, 25.84 got).
6. **The handle was small, and its square scaled with the part** (knob 11 px, arrow 8 px, rim 7 px). After: fixed size on screen, see Part A.
7. **Hover was checked at most every 70 ms and the last move could be dropped** (found by reading the code: a move within 70 ms of the last check was ignored with nothing to catch up), so the card or the lit face could stay on the wrong body when the mouse stopped. After: every 30 ms, and the last position is always checked.
8. **Not fixed, said here:** a trackpad's two-finger scroll only zooms, and panning needs Shift+drag (a guess which scrolls are a trackpad would be wrong for some mice; not tried on a real trackpad). The view stops at straight up and straight down (Z stays up, as before). With All parts on, other parts on the cut-away side vanish but their floor shadows stay (seen in `web-w-caught-view-cut-all-parts-and-ways-on.jpg`; older than this job). Zoom already went to the cursor (unchanged).
9. **Panels:** a press on a panel, a chip, a pill or the timeline never reaches the model, and the name tags, pins and hover card let the press through to the model; a drag that starts on the model keeps going over panels and outside the window (the canvas holds the pointer). Checked by reading the code and CSS and by the scripted lost-capture case, not with a real drag leaving the window.

**Self check and safety:** `python -B prometheus/tests/run.py quick --port 8786`: 31/31 passed in 154 s. On 8783: own JSON 200, foreign Origin 403, foreign Host 403, non-JSON 415, path escape 404 (two forms).

**For the app side (not mine to change):** the `clicked` tool says "You clicked a flat face (face 32)" after a click on the box's boss, but the engine's `faces` lists face 32 as a cone, radius 4.5, and the `face` it returns is the floor plane (8278 mm², +Z). The window's own reading (curved) agrees with the engine's face list.

**Not checked:** a real trackpad, touch, a pen; a real drag that leaves the window or loses focus (only the scripted lost-capture case); a real 3D mouse (not part of this job); the 520 px width (the cut bar's words hide below 640 px, so the "Click a face" words would not show there); a face cut that hits the Part C stop; laying a cut on another part's face with All parts on (those faces are not offered while choosing, and a click on one then says there is no face there); the MCP door (HTTP only); faces of guessed pieces; the twelve-step lip cup.

### After the check (`check-web-w.md`, verdict "partly")
A second builder took the six faults, reproduced each on a fresh app on port 8783 (own home in a scratch folder, own browser-pane tab, fronted for timing), fixed the cause, and checked it again. Data: the nine-part demo (HookRing, pull +Z, 6 caught) and the owner's box session. Files touched: `window/app.js`; in `app.py` only the refusal words for `section_push`; in `TOOLS.md` only the `view` row. Tab closed, app stopped by process id.

1. **Fixed: the `view` tool was silent when a push stopped.** Reproduced: HookRing near "issue 2", `section_push` −6, −1, `section_depth` 5 all gave depth 0.762 and only "Mold closed. Section on.". Cause: every move of the cut was clamped by the Part C rule in five places, silently, and the one place that made words (`setDepth`) put them in a note that `view` threw away. Now every move goes through one function that keeps how far short it stopped; the answer's `section` carries `stopped_mm`, and the words come back in `say`. After: `section_push` 6 into that face: "Stopped 5.2 mm short, so some of the part still shows.", depth 0.762, `stopped_mm` 5.238; `section_depth` 5: "Stopped 4.2 mm short…", `stopped_mm` 4.238; a push of 0.3 that fits says nothing. The window says the same: the cut bar shows the sentence after typing, flipping or a chip, the handle's tag says "Stopped here so some of the part still shows", and the line read aloud after a drag adds it.
2. **Fixed: laying a face cut with `section_flip` moved it in silence.** Reproduced: box, cavity near [0, −300, 40] with flip: depth 32.67, point y −46.357, `moved` 0, no tag. Cause: `moved` was worked out when the cut was laid, before the flip, and the window's "Moved N mm" tag only showed at depth 0, which a moved cut never has (so it could never show). Now `moved` is worked out after the flip, in mm from the face (+ into the part), and the tag shows when the cut is where it was laid. After: "Moved 32.7 mm into the part so some of the part stays.", `moved` 32.67, and the tag on the model (`web-w-after-flip-moved-tag.jpg`). With `section_depth` 10 and flip: depth 32.67 (10 is out of reach, it would take the whole part), "Stopped 22.7 mm short…", `stopped_mm` 22.671. The flip button by a real click on a plain cut of the same face: the bar reads "Stopped 32.7 mm short, so some of the part still shows." and the handle tag says so.
3. **Fixed: the "Curved face" tag ran over a name tag.** Reproduced on the box with a real click on the boss: the words were drawn at a fixed place beside the knob, after the name tags, with no test. Now the handle's words try eight places round the knob and take the first clear of every name tag and pin drawn that frame. After, real click on the boss: words box y 514 to 533, the "skew-sliders · pull +Z" tag at y 550 to 570, no overlap in `state().drawn` (`web-w-after-curved-tag-clear.jpg`). If no place is clear (a crowded corner), it falls back to beside the knob and `drawn.cutWords.clash` says so; not met.
4. **Fixed: "−29.3 mm in".** Cause: the arrow on the handle pointed out of the material (towards the eye) while the number counted into it, and `section_push` counted along the arrow, so push 5 read depth −5. Now, for a face cut, the arrow points into the material, the number counts the same way, and `section_push` adds to the depth (into the material); a cut out of the face reads "18.2 mm out", never a minus "in". Other cuts are as before (along their normal). Real drag on the boss cut, 40 px against the arrow: box "18.2" with "mm out", said "…18.2 mm out from the face.", camera unchanged. Typed 5 with "mm out" showing: depth −5 (5 mm out); typed −3: depth 3, "mm in". Typed 500: "Stopped 474.6 mm short…", depth 25.41. HookRing: `section_push` 6 goes in, −6 goes out (depth −6). This changes the sign of `section_push` for face cuts only; face cuts are new in this job, so no older use is broken. TOOLS.md says it.
5. **Fixed: an issue card stayed up while choosing a face.** Cause: the card shows for the picked-out body as well as the hovered one, and a click on an issue row picks it out; only the hover was cleared while choosing. Now no card shows at all while choosing (the lit face is the only thing under the cursor), and a click on empty space while choosing lets go of what was picked out, as it does without a cut. After, real clicks: S, then issue 5's row: picked out caught-5, card hidden; a click on empty space: nothing picked out, card hidden, "No face there…". I did not see the card before the fix myself; the cause is read from the code (the card is drawn for `S.selected` unless a way is playing).
6. **Not an app fault, now explained.** Same build, same frame, 90 scripted moves on the ring, measured to the next animation frame: a move sent right after a frame waits a whole frame, 16.8 / 17.9 / 22.5 ms (the checker's number); a move sent at a random moment in the frame waits half a frame on average, 10.0 / 15.1 / 17.2 ms (the first report's number). Frame work stays about 2 ms, so every move is drawn in the next frame either way. A real mouse's moves are lined up with frames by the browser, which neither script copies; the true delay a hand feels also includes the screen, which a page cannot measure.

**Checks run again:** `python -B prometheus/tests/run.py quick --port 8786` 31/31 passed in 143.5 s (a first run had 30/31: `engine-ways-deferred` failed once, then passed alone in 21 s and in the full quick run; it is an engine check and nothing I changed reaches the engine). Safety on 8783: own JSON 200, foreign Origin 403, foreign Host 403, text/plain 415, path escapes 404 (two forms). Timeline and camera: box at 0.3 open, a `view` read then four section calls (lay with flip, push, depth, flip): opening 0.3 and the eye identical in all five.
**Not checked again:** the pictures and cases of Part A that these changes do not reach (flat face on a half and a slider, turn by the ring, caught view with a cut); the Part B timings (the drawing code did not change, only the words beside the handle); the 3D mouse push (it now records a stop like the others, untried); a real trackpad; widths under 640 px, where the cut bar's words hide, so "Stopped…" would show only on the handle there; the MCP door.

## Toggles and the way out (brief `toggles`)
Checked on my own app (port 8771, own home) in my own browser-pane tab, on the nine-part demo session (box with one lump caught, the lip cup, the ring with its six lumps caught). Tab closed and app stopped afterwards. Pictures: `reports/toggles-*.jpg`. The ring, box and cup pictures were taken before the score words changed to the owner's own, so they still say "Routine"; `toggles-partC-*` and `toggles-all-parts-*` show "Plain".

**Switches** (pills beside Labels, remembered across a reload in localStorage, also `?issues=0|1&ways=0|1&all=0|1`):
- **Labels (L)**: as before.
- **Issues (I)**, on: pins, stripes, the lines for what holds the steel, the faint lump bodies and their cut faces, and the issue list. Off, all of that goes. The red markers on the timeline and the issue rows in the parts bar stay, so he still knows there is something.
- **Ways (W)**, off by default. Off: no chips, no proved-way block in an opened row, no green arrow, no "way out:" or "no way out" in the hover card, and no axis words in the list or cards. The lines for what holds the steel now say "above, along the pull" instead of "(+Z)". Some facts are reworded with Ways off: "A lifter frees all of it" becomes "One piece can free all of it". Any other fact or note that still holds an axis word is left out. On: everything as before.
- **All parts (A)**: every part where it sits in the file, quieter, with its tooling closed round it as faint glass. The current part stays the one the tools and the timeline act on. A click on another part makes it current. Other parts' glass tooling never takes a click.
- Checked: page text of the issue list, cards and marker titles with Ways off on the ring, box and cup: no "+X/±Y/±Z", 0 chips, 0 way blocks, 0 arrows. With Ways on: 6, 1 and 2 chips and arrows. Timeline proof (box at 0.3): flipping each of the four switches and back left the opening (0.3), the cavity (0 / [0,0,0]) and the eye (direction, target, 423.35 mm high) identical in all 6 readings.
- What else I would have made a switch, but did not: the globe, the floor and shadow, and the timeline's caught markers. They are quiet already, and four switches is what he asked for.

**Part C, the vanishing part.** Not reproduced from his own clicks. Most likely cause: the section cut could be pushed to the far end of the whole tooling's travel. That took the whole part away while the cut tooling stayed on screen. Section off brought it back, which fits "a way I could toggle the mode on and off… oh, there it is". The cut was also kept across a part switch, where a smaller part could end up entirely on the cut-away side. On the box with a −X cut, the old limit let the plane sit anywhere from x 40 to 720; the part spans x 320 to 440. Fixes:
- The cut can never take the whole part away: at least 3% of the part's depth stays. This is checked at every draw, so a part switch or a rebuild is covered too. A push of −1000 mm now stops at x 436.4.
- One chip under the pills says in words what is hidden, picked out, cut or being played, with **Show all**. Examples: "Showing only the part", "Showing only slider-1 and the part · Issue 1 picked out", "Cut through the mold", "Playing a way out for issue 2". Show all and Esc clear hidden bodies, the pick, the cut and any preview. The chip goes when nothing is left (checked).
- Picking (issue row, marker, pin, bar row) never hides anything. Checked with real clicks.

**Part D, the `view` tool** (app.py: only `view`; TOOLS.md: its row):
- `show_way {issue (2, "issue 2" or "caught-2"), way, hold}` or `"off"`: plays that way on the model whatever Ways says. It plays once, or until "off" when hold is true. Wrong numbers are refused in words.
- `ways`, `issues`, `labels`: true or false; anything else is refused.
- `section` may be `"across"` or `"face"` (kept as words), plus `section_turn [deg, deg]`, `section_push` mm and `section_flip`. "issue 2" works in show, hide, highlight, section_through and show_way.
- The answer adds `switches` and `showing_way`.
- Checked through HTTP: show_way with Ways off (`toggles-ring-show-way-ways-off.jpg`), a bad issue number, a non-boolean switch, and section across through "issue 2" turned [10, 20] and pushed −2.
- App safety checks: own JSON 200, foreign Origin 403, foreign Host 403, non-JSON 415, path escape 404 (two forms).

**Part E, score words** (the owner's own, from one table at the top of app.js; old and new engine codes both work: clever and moderate, break and revise):
- Plain: one ordinary slider or lifter frees all of it.
- Moderate: there is a way, with a catch: it frees only part, or the steel is thin, or the travel is long.
- Hard: no single piece frees it; it would take several pieces working together.
- Revise: nothing gets it out; revise the part, split it or change the feature.

The meaning shows on hover and at the top of an opened row. The word "clever" no longer appears anywhere in the window files (only as an engine code in the alias table).

**For the engine side to reword** (they hold axis words or name the answer):
- `facts.py` `blocked_by` "Along {direction} only other tooling is in the way…": with Ways off the window says "Along one way…" instead.
- `frees` "A {slider|lifter} frees…": reworded in the window.
- Any lump `note` with axis words is left out with Ways off; none were seen on these parts.
- The tool answers' `say` lines still carry axis words (not shown in the window).

**Not checked:** his exact click sequence for Part C (see above); twenty parts; All parts with a section on (the cut works on the current part only); touch; MCP; a real 3D mouse. When an issue is hidden with its eye and then highlighted by the agent, it is picked out while hidden.

## Section from all angles (brief `section`)
Checked on my own app (port 8771, home in my scratch folder) in my own browser-pane tab, with real drags and with scripted pointer events. Test data: the saved session with the box's six sliders and the lip cup's collapsing core (my replay gives the cup 12 pieces and 2 caught lumps, not 13 pieces), and the ring with its six lumps freed as six lifters. Only `window/` files changed (`app.js`, `pm-gl.js`, `pm-mesh.js`, `index.html`, `style.css`). Pictures: `reports/section-*.jpg`. Tab closed and app stopped afterwards.

**Part A: the cut**
- **Any angle.** Chips: X Y Z, Pull (the cut contains the pull), Across (across the pull), View (faces the eye as it is now), Face (parallel to the face clicked last, a hair inside it, so the first look shows that wall), and flip. Without a sign the cut face looks at the eye. A short readout says "faces −Y 39° · +27.6 mm". The depth slider is gone.
- **Turning and pushing with the mouse (one quiet control).** While the section is on, a faint dashed square lies in the plane with a knob and an arrow on its normal. Drag the arrow (or the knob) and the plane follows the arrow; drag the square's rim (or Alt+drag anywhere) and it turns like a ball under the hand; Alt+wheel pushes. The cursor changes over the handle. The camera and the timeline do not move. Checked with real drags on the box: push 5 → 30.9 mm, then a turn to −Y 39°.
- **3D mouse, later:** `prometheus.nudge({turn, slide}, {target: 'cut'})` turns the plane (turn x, y about the screen's right and up) and pushes it (slide z). The device's second button flips the cap between steering the view and steering the cut (`section({steer: true})` does the same). Checked with made-up input only: the plane turned to +X 2° and moved 1.4 mm, the view's yaw did not change. Untested on a real device, as before.
- **Filled cut faces.** Each piece in its own colour, a shade lighter than its skin. The part hatched like a drawing (dark 45° lines fixed to the part). Caught steel in its red stripes. A crisp dark outline round every cut face. Every cut on the box (X, across the pull, along the pull turned 35° and pushed, parallel to a clicked wall with the mold open, as you look at 0.5 open), the ring (across the pull through all six lifters, Y through a lifter) and the cup (X, across the pull through the lifters, pin and caught steel) came out filled, none hollow. Guessed pieces stay see-through and get no cut face, as proposals.
- **It holds.** Cup at 0.4: before and after turning the cut on, the timeline (0.4), pin-1 (1 / +124.4 mm) and the eye were identical. Then with the cut on, undo slider d14 (rebuild) → timeline 0.22, bring it back → 0.35: pin-1 read 1 / +124.4 mm, the eye and the cut (+Z, 5 mm) were identical in all readings. The timeline number moves only because the number of steps changed (the anchoring rule as before).
- **Agent:** `prometheus.section(...)` still takes `false`, `true`, `'x'`, a vector, `{normal, offset, point, flip}`, and now also the words `across`, `view`, `face`, `{turn: [deg about screen right, deg about screen up]}` or `{turn: {axis, deg}}`, `{push: mm}`, `{steer}`. It answers with the normal, its words ("+X 18°"), the offset and the point the plane passes through. `view` in the window passes every key of `section` through. **For the app (not done, app.py not mine):** the `view` tool would need `section` to accept the words `across` and `face` as well (today it turns them into a vector first; `face` must stay a word so the window uses the last click), and three new optional arguments passed inside `section`: `section_turn` → `turn: [a, b]` degrees, `section_push` → `push` mm, `section_flip` → `flip: true`. Its answer could add `section.words`.
- **Wall thickness on hover.** Over a cut face the hover card starts "on the cut: wall N mm here", and the circle is drawn on the cut. It is the largest circle that fits in that body's cut and covers the point (local thickness, in the plane: an oblique cut reads the wall as cut, not its true normal thickness). Checked against an independent shortest chord found by 3D ray casting on the mesh: cup wall 4.765 vs 4.775 mm, lifter-4 4.107 vs 4.109, core 12.478 vs 12.500.
- **Redraw while dragging the plane, lip cup** (60 scripted drag steps on the knob, the GPU finished each frame): 10.0 ms median, 13.6 ms at the 90th percentile, 21 ms worst at 800×600 (1.5× pixels); 14.8 / 18.1 / 32 ms at 1362×1219. The outline itself costs 0.1–0.4 ms; most of the rest is the tags (about 8 ms with them, 7.6 ms without them at the large size).

**Part B: the five fixes (before and after pictures `section-fix*`)**
1. Pins and tags keep clear: tags are placed round the pins. Cup closed: 2 overlaps of 13 tags before, 0 after, still 13 tags.
2. Marks in the cavity where a slanted slider bore passes through: the bore came as dozens of thin strips, each outlined dark. Faces narrower than 1.2% of the body and smaller than (3% of it)² now draw their edges only where they are a silhouette, like a smooth wall. The dense lines are gone; the bore still reads as a slightly darker hole (its walls face away from the light), and the slider's nicks on the core top are still visible as small notches, because they are real steel.
3. Ring open: tags of pieces hidden inside solid steel are left out (tried at the middle and eight points on the skin; the part, see-through steel and cut-away steel hide nothing). Ring open: 8 tags piled on the cavity before, 3 after; closed ring still 9; cup closed still 13.
4. The floor and its shadow sit under the closed mold: ring z −83.9 → −20.3, box −118 → −30, cup −77.5 → −12.5. The grid is now drawn first, so a half that travels below the floor covers it instead of sinking into it.
5. A pin is clickable: a click picks out its lump and opens its row (when the result has scores, as a click on the lump does), and hovering a pin is hovering the lump. Before: the click went through to the part.

**Does not work, or weak:** with tags on, a drag frame on a big window takes about 15 ms, so 60 frames a second is not certain there. A turn on the rim at a grazing angle can feel stiff. The handle square can sit over the hover card. Face uses the last click's point, so a click on a tiny face gives a small cut.
**Not checked:** a real 3D mouse; touch; the app's `view` tool with the new section words (needs the app change above); `section` on a part with a guessed piece; the 520 px width with the cut open (the readout is hidden below 640 px); MCP.

## Demolding score (brief `score`, Part W)
Built against hand-made data, because the engine side is being built at the same time. I copied my result folder of the nine-part demo and added `score` exactly as the contract gives it. HookRing has scores 86, 62, null, 34, 86, 71, and a part score of 34. GroovePost is `break` 0 with no ways. Spout is a single null. MountBlock has no score at all. The script is `mkscore.py` in my scratch folder, and the copy was deleted afterwards. Checked with real clicks in my own browser tab on port 8771, and with headless Edge for the pictures (`reports/score-*.jpg`).
- **Row:** pin number, size, then a four-step ink meter, the number and its band word (plain, clever, hard, break). The green chip has left the row. Colours are ink and greys only: no caught red, no way-out green, no piece colour.
- **One click down:** clicking a row, a timeline marker or the lump on the model opens that row in place. It shows the `because` sentences, the reason, then the proved ways as chips with the same resting preview (or "No proved way out."). Several rows stay open together; opening one closes nothing; clicking an open row's head closes only it. Checked: rows 1 and 4 clicked, then marker 3, leaves all three open (`state()` shows `open: true` on each). Open rows are kept by name across a new result. The hover card also leads with the score.
- **Header:** "6 caught · 3,780 mm³ · lowest 34". It uses the part's `score` when sent, else the lowest scored lump, and adds "· 1 scoring" while a lump is null.
- **Null:** dots and an italic "scoring" in place of the number, and "Being scored with the ways out." when opened. Checked: when the next result gave that lump 74, the row showed 74 and the open rows stayed open.
- **No score (older result):** per lump with no `score` field, the row is exactly as before (green way chips on the row, "a way out to decide" in the header). Checked on MountBlock.
- **Parts bar:** I kept only the count, and put the lowest score in the count's tooltip. A second number on every row would crowd the bar, and the header says it as soon as the part is open.
- **Timeline holds (bridge mode, HookRing, opening 0.58):** add a lifter → 0.3867, undo → 0.58, switch part and back → 0.58. The core read 0.16 / −10.18 mm and the eye was identical in all 4 readings.
- **Not checked:** a real `score` from the engine (field names are taken from the brief only); more than 6 issues with many rows open (the list scrolls, and opening scrolls the opened row into view); touch. The pins on the model are not clickable themselves; a click on the lump body is. A click on the striped part face marks the face, as before.

## Owner's comments, second round (brief `caught-colours`)
Checked on my own app (port 8771, home in my scratch folder) in my own browser-pane tab, plus headless Edge in result mode for the pictures. Only `window/` files changed. Pictures: `reports/round2b-*.jpg`.

**A. Caught steel (C as the base, A's stripes, B's lines).**
- From C: numbered pins on the model (round red = a way out to decide, dark square = no way out, small hollow = a speck), the issue panel (size, reason, way-out chips; resting on a chip plays a green ghost of the lump going out that way), the same number on the timeline marker and the parts-bar row, the count on each part's row. Below 900 px wide the panel starts folded to its header line, because open it covered the model at 800×600.
- From A: stripes only on the part's own faces that the caught steel lies against (computed in the page, cached; 1–2 ms on the ring). Diagonal red stripes for "a way out", dark red for "no way out"; the lit issue's stripes get bolder and the others fade. The lump is no longer a red body: it is faint glass (stronger when lit), and it shows faintly through the part when buried (the sealed pocket).
- From B: per issue a hollow arrow in the engine's own direction (a lifter's lean, then out with its half), in a green that no piece may take, and thin red lines along ±pull ending in a short bar where the part stops it. At rest: the best way, faint, and one line each way. Hovered or picked: every way with its words, and lines from about 30 points. The hover card adds B's "part above (+Z) in the way after 0.1–17.4 mm".
- Dropped: A's tint of every face by what forms it, and its legend (the owner wants only the undercut shaded). B's thick soft columns and landing patches (too busy on the ring). C's red lump body and C's slider/lifter-coloured chips and ghost (now the way-out green, so caught never looks like a piece). Option D entirely ("just white").
- Seen: ring (6 issues, one lit), skew part-way open, skew with one freed and one still caught plus a ghost, lip cup (the share is marked "part of it" and "frees N%"), RibPlate speck (0.038 mm³, small hollow pin), sealed pocket (dark square, "no way out", x-ray).

**B. Colours that never clash.** `variant()` is gone. Cavity `#3d7be0` and core `#119aa6` are fixed on every part (core is a little bluer than before, further from the way-out green). Side pieces are coloured like a map from fixed sets; red, pink, red-orange (hue ≥318° or ≤24°) and green (90–165°) are never offered. `prometheus.paletteCheck()` checked all 29 colours: none forbidden. Touching is worked out in the page: face on face, facing each other, or meeting along an edge more than about a speck long. Pairs are cached by mesh content, so a rebuild costs 9–32 ms on the 13-piece cup (71 ms on a first load of the cup). A piece keeps its slot by its decision id, remembered in localStorage across reloads, and moves only if a touching neighbour forces it.
- Box (SkewBody, 4 wall + 2 hole sliders): touching pairs are only the -Y wall slider with each hole slider (43.6 and 19.6 mm²). The wall sliders do not touch each other (a gap of more than 0.5 mm in the independent check).
- Lip cup (13 pieces): the pin touches all 10 lifters, each lifter touches its two ring neighbours, and halves A and B meet along a 40 mm edge. That makes 21 pairs.
- Ring (6 lifters): no pair touches.
- All three agree with an independent Python check that samples points on the result STL files. In all 3 palettes on all 3 parts, `state().colours.broken` was empty: no touching pair shares a colour and nothing is forbidden.
- Undo: the box with d11 undone, the ring with d33 or d36 undone, and the cup with d9 undone (11 kept, 0 moved). Every remaining piece kept its colour although names were renumbered. A page reload also kept them (this needed the localStorage fix; before it, a reload recoloured).
- Palettes (switch "Colours 1 2 3", keys 1 2 3, `?palette=`): 1 by kind (amber family for sliders, violet for lifters, slate for pins and ejectors); 2 map (six hues, any kind, the tag says the kind); 3 quiet (steel tints). **My pick: 1, by kind.** A family still tells slider from lifter at a glance, and its 5 shades cover every touching set seen (the cup needs 3). Map reads crisper per piece but loses the kind. Quiet sits too close to the part's own warm grey.

**C. Turning the view.** The Orbit and Pan buttons are removed. The cluster is zoom (lit means a drag zooms; click again to turn), fit, and 3D mouse. A drag turns, Shift+drag slides, the wheel zooms (unchanged). The globe is three thin great circles and an outline round the part, centred on the turning point. It is very faint, dashed behind, and stronger for about 0.7 s while turning. Seen in the pane during a drag.

**D. 3D mouse: untested on a real device (none here).** `prometheus.nudge({turn, slide})` works in the camera frame about the turning point and is smoothed. Checked with made-up input: half a turn for 1 s changed yaw by 0.87 rad with the target fixed, slide z halved the view height, and it settles to 0 on release. Turn z (roll) is ignored because this view keeps +Z up. `prometheus.spaceReport(id, bytes)` is a pure parser, checked with made-up reports for the 12-byte layout (id 1), the 6+6 layout (ids 1 and 2), buttons (id 3) and an unknown id (null). The dead zone held a small report at zero. The button asks WebHID for vendors 0x256F and 0x046D (multi-axis usage only) and reopens a device allowed before. In the pane the chooser came back empty and said "No 3D mouse chosen."; without WebHID it says so. **The axis signs and speeds are guesses** (`SPACE.map` in app.js) and need one try on his SpaceMouse.

**Timeline proof (HookRing, opening 0.58):** add a lifter → 0.4971, undo → 0.58, switch part and back → 0.58. lifter-2 read 0.48 / [1.81, −3.13, 28.65] and the eye was identical in all 4 readings.

**Not working / not checked:** a real 3D mouse; touch; twenty parts; colour-blind reading. A pin can cover the part's own tag. Stripes on small holes are only a few pixels. A lump whose way-out arrow points at the eye gets no arrow. Neighbours are worked out for side pieces only (halves never share their colours anyway). Test-only result-mode parameters were added: `highlight`, `preview`, `zoom`, `palette`.

## Chosen sliders in the app
- Tools: `add_slider` (`faces`: "clicked" | numbers | points; `direction`: numbers, words, or "face" = straight out of the chosen faces; `step`, `cut`, `why`), `add_core_pin` (`bore`: "clicked" | face number, or `at` + `diameter_mm`; `direction`, also "hole"/"-hole" along the bore on the pull side; `step`), `faces` (`facing`, `min_area`, `limit`). `free_lump` takes `step` and `cut`.
- `clicked` gives `face_number` and `marked` (every Shift-clicked face). Marks are kept by the engine's face number and survive a rebuild (the window draws the part from the file's own triangles, `bodies/`, so triangle numbers are `read()`'s; the engine's saved part.stl has the same triangles in another order).
- Window: pieces with the same step share one timeline segment and one bracket; the hover card says what a chosen slider or pin forms, and the faces it forms light on the part in its colour.
- `faces` also gives `open_ahead`, the share of a face with nothing of the part in front of it. I added it because the front wall (face 6) is not `outermost`: its bosses stick out further. Its answer names the large flat faces that are at least 90% clear in front.
- Fixed along the way: parts are drawn from `bodies/<file-key>-<solid>.stl`. The old name, `bodies/<solid>.stl`, was the same for every file, so the browser's cache could show another file's body (I saw this happen). A `view` that arrives with a new result now waits until that result is on screen; before, it could answer from the previous one. A click's normal is now the triangle's own, not the shading normal, which was +Z on some cylinder triangles. A refused decision now begins with "Not made:".

Checks: through `tool.py` and HTTP on port 8766 with the window open; times are seconds in the app.
- **Owner's box from `faces`, no clicks (SkewBody:1, pull +Z):** set_pull 0.90. `faces {min_area:1000}` (0.44-0.49) named faces 0, 2, 4, 6 as outer walls, plus 19 and 42. The four walls, one call each with `"face"`:
  - Face 0 (-X): whole face, 1,960 mm², 0.45 s.
  - Face 2 (+Y): 3,080 mm², 0.44 s.
  - Face 4 (+X): 1,960 mm², 0.45 s.
  - Face 6 (-Y): "forms 2,785 of 2,810 mm²" plus the engine's reason (bosses), 0.79 s.

  Then the two hole lumps by `way 1`: 0.69 s, then 0.37 s, nothing caught. Picture taken: `look3-box-picture-tool.jpg`.
- **One wall by a real click:** undid the +X wall slider (rebuild 1.2 s), clicked the wall in the window, `clicked` said face 4. `add_slider {faces:"clicked", direction:"face"}` gave "forms the whole face, 1,960 mm², leaves +X", 0.26 s.
- **Refusals:**
  - Wrong direction (face 2 moved -Y): refused with the engine's reason, 0.01 s.
  - Faces 2 and 4 with "face": the face 2 + 4 pair came from the run before the 0.85 tightening. It went through as +Y 32° and the engine refused it ("side pieces already made take it"). Now it is refused before any build, as the two faces look different ways; this check was not run again after the change.
  - Face 999: refused at once.
- **LipCup:1 collapsing core:** the 13 decisions from `cs_cup4.py` through the tools: halves A and B as sliders on face 0, the pin by `bore: 3, direction: "hole", step 1`, five narrow lifters (step 2, cuts), five wide lifters (step 3). 0.29-1.20 s each, all made, 0 caught. The timeline shows 7 segments. Step 2 has 5 pieces in one bracket, and at 0.5 all five read out 0.5. Picture: `look3-cup-step2.jpg`.
- **Timeline proof (LipCup:1, pin half out, 0.3571):**
  - Undo a step-3 segment: opening 0.3571, pin 0.5 / +62.2 mm.
  - Undo slider A, which leaves before the pin: opening 0.25, pin 0.5 / 62.2.
  - Add a +Y slider: 0.3571.
  - Undo it: 0.25.
  - Bring slider A back: 0.3571.
  - Bring the segment back: 0.3571.
  - Switch to SkewBody:1 and back: 0.3571.

  The pin read 0.5 / 62.2 mm and the eye was identical in all 8 readings.
- **Marks:** two faces marked (1 and 3); `clicked` listed both before and after a rebuild.

What does not work, or is weak:
- An undo renumbers pieces (the engine names them in order), so "slider-4" can mean another piece after an undo. Decisions by id stay right.
- A decision that is not made stays in the list as in force; the agent should undo it.
- `open_ahead` is sampled at triangle centres, so a big wall made of two triangles reads 1.0 even with a boss standing on it.
- The step-2 bracket's number can sit under the playhead.
- The ring of 15 pieces on the cup gives many tags; overlapping ones are dropped.

Not checked:
- `keep` of a guessed chosen slider (guess makes lump pieces only).
- `cut` on `add_slider`. It is passed through, but I only exercised cut on lifters.
- `add_core_pin` with `at` and `diameter_mm`.
- Hovering in the live window to light the formed faces: seen once, on the -X wall, which faced away from the eye. The card text was checked.
- MCP.

## Owner's comments, first round (done; the sections further down describe the first pass and are partly superseded)
Checked on the nine-part demo (`demo/assembly.step`, every pull from `assembly.json`), the ring and the skew part, on port 8766 in the browser pane, with real clicks and drags. Pictures: `reports/look2-*.jpg`.

Proof, numbers from `view`: SkewBody:1 at 0.3 (cavity 0.6 out, +52.8 mm) through slider -Y (a share), undo, `way 1`, a second slider, two undos: cavity 0.6 / 52.8 in all 7 readings, timeline 0.3 → 0.533 → 0.3 → 0.533 → 0.65 → 0.533 → 0.3. HookRing:1 through a lifter and an undo: cavity 0.6 / 38.16 mm all 3 readings. Switching SkewBody → HookRing → Lid → SkewBody: timeline 0.3 every time, eye direction identical in all 11 readings. Nav checked: pan moved the target and kept the yaw, zoom drag 308.7 → 185.4 mm high, fit restored 308.7, orbit turned the yaw; opening stayed 0.

Not working / not checked: in the bar's collapsed strip the dots have no names until hovered; the ring's lifter tags can still cover the cavity; nine parts only (not twenty); touch; MCP not re-run after these changes (tool list is served by the app).

1. Look 2 only: dial, keys 1-3, `?look=` and the numbers for 1 and 3 removed.
2. Caption chip in the bottom left removed from the window (and from `picture`). Hover card unchanged; tool answers keep `say`.
3. One component at a time: only the current part and its tooling are drawn; bar and switcher list and step through all parts. Part rows have no eye; piece rows keep theirs. `view` show/hide now takes piece and lump names only.
4. Every caught lump is a red square marker after the moving pieces and a short gap; the playhead's range is the moving pieces. Hovering a marker is hovering that body (card, ways-out arrows); click picks it out.
5. Navigation cluster bottom centre above the timeline: orbit, pan, zoom (lit = what a plain drag does), fit. Shift+drag, middle and right buttons, wheel unchanged.
6. Labels kept.
7. Parts keep the file's own names ("Lid:1") everywhere; only build folders use the safe form. `switch_part` accepts either.

Changed: `window/index.html`, `style.css`, `app.js`, `pm-gl.js`; `app.py`; `TOOLS.md`. Engine, judge, briefs untouched. Checked in a real browser (the built-in pane on port 8766, and headless Edge for the saved pictures). Every program I started is stopped.

## Part A: the look
- Light ground with a soft gradient, a faint floor grid that fades out, a soft blurred shadow under the closed mold (and under other parts). No reflections.
- One saturated colour per role (cavity blue, core teal, slider amber, lifter violet, ejector green, caught red, the part warm neutral), the same in the model, the timeline markers, the tags and the parts bar.
- Dark-slate outlines on silhouettes and creases. Closed mold stays tinted glass with an outline; solid once open (unchanged rule).
- Chrome: rounded white panels, pills for Labels and the look dial, the line of words as a caption chip, system sans-serif.
- Tags: `slider-1 · +X 20°`, `caught-1 · 288 mm³`, `lid · pull +Y 45°`, each on a short leader. Placed greedily (selected first, then lumps, pieces, the part); a tag that would overlap one already placed is left out. Labels pill or key L. Tags are in the `picture` JPEG too.
- Dial: 1 drawing, 2 middle (default), 3 studio. Keys 1 2 3, `?look=`. One table of numbers (`LOOKS` in app.js: ground, light, outline width, shadow, glass, saturation).
- Fit and Home frame the closed mold and the cavity and core at full travel; side pieces may leave the frame. Also on a part's first build, if the eye was never moved.

## Part B: parts bar and switcher
- Left bar: eye, name, red mark per part; the current part opens to its pieces and lumps (chip, name, eye). Other parts are drawn as quiet plain bodies; clicking one in the model makes it current. Collapses to a strip of dots (button or B); starts collapsed below 640 px.
- Switcher at the right of the bottom bar: `‹ name 2 of 3 ›`, keys `[` `]`. Bar, switcher and the app agree: a pick in the window posts `/bridge/part`, the app's current part follows and mold.json is rewritten, so the agent's next tool and a reloaded window mean the same part. Part changes glide the eye to the part; the timeline does not move.
- `open_file` without names uses each solid's `name` from `engine.read()` when present (cleaned, duplicates numbered), else the file name numbered (`pair-1`, `pair-2`). Tested with fake names; the real `name` field is not in my worktree.
- Every part is written as an STL at open, so unbuilt parts show and are listed (`file_parts` in mold.json).
- `view` takes `show` / `hide` (part names, piece or lump names, or "all"), answers with `hidden`. A new file clears what was hidden.

## Part C: the timeline
Five transport controls at the left (start, step back, play/pause, step forward, end), one 24 px marker per piece packed from the left with its role icon and colour, empty bar to the right, a playhead dragged continuously (one marker width = that piece's whole travel; 2 px snap to boundaries, Alt turns it off). The marker under the playhead is ringed, passed markers fill, guesses are dashed. Hover shows name, role and direction; click picks the piece out and leaves the playhead. Clicking empty bar does nothing. Scrolls sideways when full. Checked with real mouse drags and clicks: a drag gave 0.854 (core 0.708 out, not stepped); a marker click selected `core` with the opening still 0.3.

## Proof the timeline holds (numbers from `view`)
- skew-sliders at 0.3: through slider -Y (a share), undo, slider `way 1`, a second slider and two undos, the cavity read out 0.6 / +52.8 mm Z in all 7 readings; timeline number 0.3 → 0.533 → 0.3 → 0.533 → 0.65 → 0.533 → 0.3; the eye was identical in all 7.
- six-hook-ring at 0.75: through a lifter, a guess (8 pieces), keeping 2, three undos, the core read 0.5 / -31.8 mm in all 7 readings; eye identical.
- Speed: tool calls unchanged (`view` 0.01 s); loads in the window 24-39 ms; a full redraw with tags 1.5 ms of script (0.5 ms without).

## Pictures
`reports/look-{skew,ring,lid}-{closed,open}-{1,2,3}.jpg`, `look-multi-{800,520}-{open,collapsed}.jpg` (three-parts.step), `look-picture-tool.jpg` (from the `picture` tool). Note: `prometheus/.gitignore` ignores `reports/*.jpg`, so they will not show in `git status`.

## What does not work, or is weak
- On the ring the lifters ride out inside the cavity, so when open they are hidden and their tags sit on the cavity (engine order, as before).
- The floor (grid and shadow) is at the lowest point of the whole travel, so with a core moving down the shadow sits well below the closed mold.
- Racing: if the engineer switches part in the window while the agent's build is running, that build's answer is about the old part but the window and the next tool are on the new one.
- Marks on faces are still lost on a rebuild (as before).

## Not checked
The real `name` from the engine and `demo/assembly.step` (another worktree); twenty parts (only 3); touch; a hidden pane during a part glide (the code jumps straight there when hidden, not watched); Claude Code over MCP with the new `view` arguments (tool list is served by the app, so it should follow).

**Colour set chosen (17 Dec, evening).** The owner picked set 1, by kind. The switch, keys 1 2 3, `?palette=` and the Map and Quiet sets were taken out; `prometheus.palette()` now always answers 1. Checked in the window: no switch on the page, 17 colours, none red, pink or the way-out green.

**Sliders on a purple-to-pink gradient (17 Dec, evening).** The owner preferred the purple and pink shades to the amber and brown. Sliders now run from deep violet (hue 259) to pink (hue 306), ordered so neighbouring slots sit far apart; lifters moved to indigo (hue 232 to 235) so the two kinds still tell apart; pins stay steel. All 17 colours pass the red and way-out-green rule. Checked on the box with six sliders. Lifters were not on screen in his session, so their new shades are checked by number only.
