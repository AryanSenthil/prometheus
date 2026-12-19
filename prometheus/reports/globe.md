# Job globe (build round 4, 18 December 2026): the corner globe turns the view, the faint globe follows the part, the Comment card goes

Branch `build/globe`, cut from `build/next` at 6cadee6. Ports 8811 to 8814. Status: **in progress** (this report is
kept current as the work goes).

## The owner's three changes, and the plan

1. **The corner axes become a handle.** A left drag that starts on the corner widget turns the view with the window's
   own turn (`Controller::handleOrbitRotation` in `viewer.cpp`: yaw and pitch, 0.0062 rad per CSS pixel, +Z up, tilt
   stopping at 89 degrees). A press and release that moves no more than a few pixels is still a click and looks
   along the axis under it, as before. A drag never also snaps, and never reaches the 3D view (the press is ImGui's,
   so `main.cpp` keeps the messages from the view and the modules).
   Plan: one small function in `viewer.cpp` that both the view's drag and the corner's drag call; the corner records
   its press and turns once it moved past the threshold; the click only fires when it did not.
2. **The faint globe follows the part.** Today it is drawn at `Viewer::pivot()` (the middle of the free space), so a
   pan leaves it behind. Plan: draw it at the projection of the current part's own centre (the middle of the box the
   radius already comes from), same radius rule, same ink, line weights and fade.
3. **The Comment UI goes.** The pill, the card, the C key, `panels_comment.*`, the comment state in the panels'
   report and the state, the card-only test settings (`panels.comment_out`, `panels.comment_prefill`,
   `panels.no_explorer`), and the lines naming them in `prometheus/native/README.md`, `NEXT.md`, `TESTING.md` and
   `CLAUDE.md`. The `comment` tool, `TOOLS.md`, `checks_comment.py` and `./run feedback` stay.

Test: `python -B prometheus\native\tests\globe_window.py --port 8811 --out <folder>` (a stand-in server, the window
headless, facts read from its report and its section-test record).

## What works

(filled in as each piece is proved)

## What does not work

## Not checked

- No real 3D mouse here, and no real hand on the mouse: every drag is a window message from a script.

## Test runs

## Files changed

## For the owner
