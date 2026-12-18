# Brief: section by clicking a face, in the native window (id `native-b`)

Read `prometheus/briefs/native-common.md` first: it holds the rules, the ports and what all three jobs
share. Your files: `prometheus/native/src/modules/section*.{cpp,h}`. Report: `prometheus/reports/native-b.md`.

## What the owner asked for

> "instead of sections just being X, Y, Z, let me be able to click on any face on any mold or any body, and
> then do the section traditionally like that."

He named SolidWorks as what "traditionally" means. The same thing has just been built and checked in the
browser window, in this repository: read `prometheus/briefs/web-section.md` and the top section "Section by
face, and moving" of `prometheus/reports/look.md`, then the section code in `prometheus/window/app.js`. That
is the behaviour to port, with its words, its stops and its signs. The `view` tool in `prometheus/app.py`
already takes the arguments; do not change `app.py`.

## What to build

1. **Choosing.** The Section button and the S key. The window says in a few words that it waits for a face.
   Moving over the model lights the face under the cursor on any visible body. On the part that is the STEP
   file's real face. On a mold piece (a mesh) it is the flat or smooth patch round the triangle, by the same
   rule as the browser.
2. **The cut.** A click lays the cut on that face, through the clicked point, looking into the material. A
   curved face gives the plane touching it at that point, and a small tag says so. The cut is a real clip
   plane (`Graphic3d_ClipPlane`) with the cut faces filled (capping) in each body's own colour, so he sees
   steel, part and air apart, as the browser shows them. Pieces go solid while a cut is on (the core already
   does this from `state.section.on`).
3. **The handle**, without picking any other tool: an arrow to push the cut along its direction (it follows
   the cursor one to one, the distance is shown, typing a number sets it), a ring to turn it, a flip button,
   a double-click on another face moves the cut there, Esc or Section again leaves. The handle is always on
   screen and big enough to grab. The rule that some of the part always stays, and its words ("Stopped N mm
   short…", "Moved N mm…"), as in the browser.
4. **Shortcuts.** X, Y, Z, Pull, Across, View as small chips, as in the browser.
5. **The agent's door.** Every section argument of the `view` tool works with the exe as the window and
   answers with the same fields and words as the browser: `section` (the words), `section_on` ("clicked" or
   a body and a point), `section_depth`, `section_push`, `section_turn`, `section_flip`, and off. The state
   the tools read carries the section as the browser's does.
6. **It never moves the timeline or the camera**, and the switches, the timeline and clicking keep working
   with a cut on. Moving the timeline with a cut on moves the pieces through the cut correctly.
7. **The 3D mouse** keeps moving the view while a cut is on. Do not bind it to the cut.

## Done means

- By hand-like input (the window's own mouse messages, as the skeleton's `--click-test` does): choose, click
  a flat face on the part, on a half, on a slider; a curved face; push, turn, flip, type a number,
  double-click another face, Esc. A picture of each, looked at, beside the browser's picture of the same.
- Each `view` argument above, request and answer shown, on the nine-part demo and on the owner's box.
- The camera and the timeline read before and after: unchanged.
- Push accuracy: a drag of a known number of pixels along the arrow moves the cut by the matching distance.
- Frame times with a cut on, per the common brief.
- A clean build and the quick self-check.
