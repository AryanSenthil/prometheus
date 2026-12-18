# Check of web-w (section by face, and moving)

Checker's own app on port 8784 (own home in my scratch folder), own browser tab, self-check on 8788. Box session (`demo/usecases/box/session.json`) and the nine-part demo (`assembly.step` with every pull from `assembly.json`, HookRing current, All parts on). Real clicks, drags, keys and typing for the section by hand; scripted pointer events for the timing and the lost release. Tab closed, my app stopped by process id. Nothing of the builder was running on 8783 or 8786 (only TIME_WAIT leftovers on 8783). Port 8765 and the `mcp__prometheus__*` tools never touched.

Verdict: partly. The main thing works and I found nothing that breaks it. Two small faults and some rough edges are listed below.

## What holds (seen myself)

- Section or S waits for a face: the bar says "Choosing a face to cut on" and the chips say "Click a face to cut on it". The face under the cursor lights (cavity top face, the round boss).
- A click on a flat face lays the cut on its plane through the clicked point (box inner wall: normal -Y 2 degrees, "flat": true, depth 0). A click on the boss gave a plane touching it, "flat": false, with the tag "Curved face: the cut touches it where you clicked".
- Real drag of the knob pushed the cut (depth -29.3 for a 39 px drag, number box followed). Real drag of the ring turned it 13.5 degrees. The flip button flipped it and kept the plane. Esc left the section. Typing 20 then Enter in the number box set depth 20 exactly; typing 5 on a stop-limited cut showed "Stopped where some of the part still shows."
- A double-click on a face moved the cut there (cavity top face, then the cavity's +X wall).
- Timeline and camera never moved: box at 0, readings before and after the face click, push, ring turn, flip, Esc all identical (eye [0.59204, -0.6345, 0.49688], target [0, -4.514, 14], 423.35 mm). Nine-part at opening 0.4: before and after a `view` section_on plus push, identical. With a cut on, each of Labels, Issues, Ways, All parts flipped and back: timeline, eye, cut normal and offset identical in all 8 readings.
- Moving:
  - Shaky click: a real press-and-release 3 px apart on the boss counted as a click (cut laid), camera unchanged.
  - Lost release: scripted pointerdown, 5 moves, then 20 moves with no button held and no pointerup: yaw stayed where the last real move left it (before the lost release -7.258, after -7.258).
  - Turn centre: on the nine-part, zoomed in 6 notches, a 3D point picked under the cursor stayed at the same pixel (749.1, 609.5) before, during and after a 40-step drag.
  - Zoom goes to the cursor (target moved to the cursor point).
  - A drag that starts on the Parts panel and one that starts on the chip bar did not move the camera. A drag on the model that ends at the very edge of the window kept turning and ended cleanly (view stopped at straight down, as the report says). A plain hover afterwards did not turn it.
- Frame times, re-measured with `drawNow` (frame work, median / 95th / worst, ms): box with cut 1.5 / 3.3 / 6.7 (report: 2.0 / 2.5 / 2.9; my worst is an outlier, the median agrees); nine-part All parts 2.2 / 2.8 / 3.0 (report 2.0 / 2.5 / 2.9). Delay from move to the end of the next animation frame, 90 moves: 16.7 / 17.7 / 23.2 on the nine-part. That is one frame at 60 Hz. The report's 8 to 11 ms median looks about half of what I see; my method waits for the whole next frame, so the two are not the same measure, but I could not reproduce their number. Nothing here feels slow.
- The `view` tool (over HTTP on 8784): section_on with `{name, near}` works for the cavity, slider-9, the core and HookRing with near "issue 2" (flat face through the caught lump). section_push, section_turn, section_depth and section_flip work. Refusals come back in words: unknown name (lists what is on screen), section with section_on, a body with no point, section_on as a number, and "clicked" with nothing clicked.
- Quick self-check: `python -B prometheus/tests/run.py quick --port 8788`: 31/31 passed in 150.7 s.
- Safety on 8784: own JSON 200, foreign Origin 403, foreign Host 403, text/plain 415, path escapes 404 (three forms).
- Approved things: I saw no change in the colours, name tags, hover cards, parts bar, timeline, globe or the four switches. I did not compare them pixel by pixel against the old build.
- Git: `git status --short` shows only `prometheus/TOOLS.md`, `prometheus/app.py`, `prometheus/reports/look.md`, `prometheus/window/app.js`, `index.html`, `style.css` modified, plus the untracked `prometheus/briefs/web-section.md`. The pictures `reports/web-w-*.jpg` exist (13) and are ignored by git. In `app.py` the hunks are only in the `view` tool code (lines 1637 to 1699) and its entry in the TOOLS list. CRLF endings are kept in app.js and app.py. Nothing outside the allowed places changed. One small note: the second changed line in `TOOLS.md` is the line listing the window's own JavaScript API, not the `view` arguments; it is a doc line and harmless.

## Faults and rough edges

1. The `view` tool does not say when a cut was stopped. HookRing near "issue 2": section_push -6, section_push -1, section_push -3 and section_depth 5 all come back with depth 0.762 and the same words ("Mold closed. Section on."), and `face.moved` stays 0. The window itself does say "Stopped where some of the part still shows." when you type the number by hand, so only the agent door is silent. Steps: start the app, open the nine-part demo with pulls, `view {"section_on":{"name":"HookRing:1","near":"issue 2"},"section_push":-6}`; read `section.depth`.
2. Same silent stop when laying a cut with section_flip: `view {"section_on":{"name":"cavity","near":[0,-300,40]},"section_flip":true}` on the box. The face is at y -79 (outside the part), the flipped cut takes all of the part, so it was moved to depth 32.67, point y -46.357, and `moved` is 0 and no words say so. The window showed no "Moved N mm" tag either (the report says this case was never met). Also `section_depth: 10` with `section_flip` returns depth 32.67, not 10, for the same reason.
3. The "Curved face: the cut touches it where you clicked" tag can sit on top of a name tag. On the box, after clicking the boss, it ran over the "skew-sliders pull +Z" label so the two texts overlapped (small and plain, but visible).
4. With a cut on and the ring picked, the sign of depth is awkward: pushing the knob toward the eye gave "-29.3 mm in" and section_push 5 gives depth -5. The report explains the sign, but a number box that reads "-29.3 mm in" is odd for an owner.
5. A double-click on the coloured cut cap of a piece (not a real face) did nothing. Also with a double-click while choosing, the cut ended on the cavity's outer glass wall, not on the slider behind it. This is how the pick works (nearest face to the eye), so it is only a thing to know.
6. A card for "Issue 5" stayed on screen in choosing mode after I clicked a row in the issue list (the report says the hover card is hidden while choosing). I could not tell if it was a stale card from the list row or from the model; a simple click on empty space did not clear it.
7. Report says the view tool's delay is 8 to 11 ms median; my measure gives one frame (16.7 ms median). Not a fault in the app.

## Not checked

- A real trackpad, touch, pen, a real drag that leaves the window and loses focus (I only did a real drag to the edge and the scripted lost release). A real 3D mouse. Widths under 640 px. The lip cup. Guessed pieces. The MCP door.
- The 13 report pictures were not compared one by one; I looked at my own screenshots of every case listed above instead (flat face on the part, curved face, pushed, turned, flipped, All parts on with a ring face cut, the issue cut through `view`).
- Another part's faces with All parts on (the report says they are not offered; I did not try to click one).
- I did not exercise the caught-view red stripes with a cut closely beyond the ring pictures; the Issues switch flipped with a cut on and the cut stayed the same.

## One side effect of my own

My `curl` for the own-JSON 200 check called `undo`, which removed the last decision on my own test session (RibPlate's pull); I put the pull back by hand. This only touched my own scratch home on 8784.
