# Job globe (build round 4, 18 December 2026): the corner axes turn the view, the faint globe follows the part, the Comment card goes

Branch `build/globe`, cut from `build/next` at 6cadee6. Ports 8811 to 8814. Status: **done**, within the brief; the
whole `run.py quick` was not run (the coordinator asked to skip it for the token budget; the integrator runs it).

Commits, in order:

- `c8fcf77` Test: `globe_window.py` and the report fields it reads (window behaviour unchanged)
- `1bbb976` The corner axes turn the view on a drag; the faint globe follows the part
- `5ec0d34` Remove the Comment pill, card and C key from the window

## What each change does now, and what shows it

Every line below is from `python -B prometheus\native\tests\globe_window.py --port 8811 --out <folder>` (two window
runs: `main`, 49 facts, about 15 s; `space`, 10 facts, about 7 s), on the synthetic `prometheus\tests\parts\quick\housing.step`
(160 x 100 x 34.5 mm) at 1600 x 900, this machine at 150% scaling, a loaded machine (a dozen agents). The test computes
the part's middle and size itself from the STEP file's triangles (the engine's reader) and projects them with the
camera the window reports for the frame the globe was drawn in.

1. **The corner axes are a handle.** A left drag that starts on them turns the view through `Viewer::dragTurn`, the
   turn a drag on the model now also calls (it was inline in `Controller::handleOrbitRotation`; same rate 0.0062 rad a
   CSS pixel, same 89 degree tilt stop, +Z up). The turn is applied in `Panels::draw3d`, before the view draws, so the
   model, the axes and the globe of one frame agree. A press and release that moves no further than the view's own
   click threshold (`AIS_ViewController`'s, 3 window pixels, read through a new `Controller::clickThreshold()`) is a
   click and looks along the axis under it, as before. While a drag turns, no axis end is lit as "hot" and the release
   never looks along one. The press is ImGui's, so nothing reaches the 3D view (main.cpp unchanged).
   - a drag from the corner's middle by -564, 510 px (released over the part, with Section waiting for a face): yaw
     133.6 deg (want 133.7), pitch 59.2 deg (want 59.2); up unit, square to the view, +Z side up; no cut laid, no click,
     no mark, nothing picked out, Section still waiting.
   - a click on the +X end: looks along +X, `looks` 1.
   - a drag that starts on the +Y end, goes out 50 px and back and is let go on the +Y end: the view as before it,
     `looks` still 1 (on the unchanged window it looked along +Y: `looks` 2).
   - Tooltip: "Click an axis to look along it; drag to turn" (was "Click an axis to look along it"). No new pill,
     button, colour or panel.
2. **The faint globe follows the part.** It is drawn round the middle of the current part's own box (the box its radius
   already came from), not round the middle of the free space. Radius rule, ink, line weights and fade are unchanged.
   - centre minus the projection of the part's middle: 0.0 px at the start, at home, after a middle-button pan (the
     part moved 289 px), a right-button pan (277 px), a Shift+left pan (138 px), a wheel zoom (482.1 -> 317.0 mm high),
     and a turn from the corner; limit 3 px. Radius within 0.1 px of the part's half box diagonal x 1.06 on screen.
   - 3D mouse (`--space-test --test space.slide=1`, made-up packets sliding and pushing the cap, recorded after 40):
     0.0 px; the part had moved 351 px from home and the view zoomed 482.1 -> 341.6 mm high.
3. **The Comment UI is gone.** The pill, the card, the C key, their code (the card in `panels.cpp`, `sendComment`, the
   speech-bubble icon, the remembered name line), the `comment` entry of the panels' part of the `state` answer and of
   the report, and the card-only settings `panels.comment_out`, `panels.comment_prefill`, `panels.no_explorer`.
   `fetchFileName` (the title's file name, not comment code) moved from `panels_comment.*` to `panels_title.*`. The
   pills' room to the right now reaches the home button (it used to stop at the Comment pill), so they switch to
   icons later; the corner itself looks as before.
   - after C, H still homes the view (on the unchanged window the open card took the H); the report and the `state`
     answer have no `comment`.
   - The `comment` tool, its TOOLS.md entry, `checks_comment.py` and `./run feedback` are untouched in behaviour. The
     tool asks the window for `state` and `picture` through the core's bridge calls (`calls.cpp`), which did not change.
   - Words that named the card or the C key, changed: `prometheus\native\README.md`, `NEXT.md`, `TESTING.md`,
     `CLAUDE.md`, `prometheus\TOOLS.md` (two phrases), `prometheus\package\feedback.py` (the no-comment line),
     `prometheus\package\READ ME FIRST.txt`, and one refusal sentence in `app.py` ("still in the card or the chat" ->
     "still in the chat").

## Test runs

| run | command | result |
|---|---|---|
| before (hooks only, `c8fcf77`) | `globe_window.py --port 8811 --out <scratch>\before1` | **FAIL**: main 36/49, space 9/10. The 14 failures are exactly the three changes' facts: globe off the part by 169 to 884 px (start, home, three pans, zoom, turn, mid-slide), corner drag turned 0 deg, drag back looked along +Y, C took the H, comment in report and state |
| after changes 1 and 2 (`1bbb976`) | same, `mid1` | main 46/49 (only the three Comment facts fail), space 10/10 |
| after all (`5ec0d34`), run 1 | same, `after1` | **PASS** main 49/49, space 10/10, exit 0 |
| after all, run 2 | same, `after2` | **PASS** main 49/49, space 10/10, exit 0 |
| draft window | `draft_window.py --port 8812 --out <scratch>\draft` | PASS: draft 15/15, checking 17/17, checked 9/9, stale 8/8 (26 s) |
| resize | `resize_check.py --port 8813 --part prometheus\tests\parts\housing.step` | PASS: every picture came back, none dark (60 s) |
| `run.py quick --port 8814` | not run | skipped at the coordinator's word (token budget); `checks_comment` and `checks_window` were therefore not run here. Neither names the card or the C key (grep) |

## What the test hooks added (no UI change)

- Report: `panels.globe` (shown, centre, radius, what it is round, the part's middle, the camera) and `panels.corner`
  (middle, rect, each axis end, `looks`, `turns`, scale).
- `--section-test` (section.cpp, test runner only): a point `{"report": [...path]}`; a drag's `"to"`, `"button":
  "middle" | "right"`, `"shift"`, `"back"`; a `{"wheel": P, "notches": n}` step (marked wheel messages now pass the
  test's own filter); each record carries `panels.globe` and `panels.corner`; the test file gets the window's whole
  report at its end. section.cpp is another job's file: these lines only touch its test runner.
- `--test space.slide=1` (app.cpp): `--space-test` sends translation packets (report id 1) instead of a twist.

## Not checked

- No real 3D mouse: the slide was made-up packets through `Viewer::spaceMouse`. No real hand on the mouse: every drag,
  click, wheel and key was a window message from the script. How the corner drag feels in a hand is not known.
- "The centre-pin drag" in the brief: I found no such control in the window. The globe is drawn from the camera each
  frame, so it follows any camera move; the pans tried are middle, right and Shift+left drags and the 3D mouse slide.
- One part, one window size (1600 x 900), 150% scaling. Not tried: All parts on, a part switch, a narrow window.
- After the wheel zoom the part's middle is off the window's right edge (x 1797 of 1600); the globe is then drawn off
  screen with it. That is the rule asked for; whether the owner wants a hint toward an off-screen part is his call.
- `run.py quick` (see above).

## For the owner

- A drag on the corner turns about the middle of the free space, exactly as a left drag on the model does (the one
  turn, as the brief asked). After a pan the part is not at that middle, so it swings round it; Fusion's cube turns
  about the model's centre. Turning about the part's middle would be a change to the window's one turn, for your word.
- The tooltip now says both ("Click an axis to look along it; drag to turn"). Revert to the old words if you prefer.
