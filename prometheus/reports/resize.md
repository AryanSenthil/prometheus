# Job `resize`: the window goes black on resize or full screen (tester comment C-005)

Branch `build/resize`, from draft d843d57. Ports 8809 and 8810. Every number below is from a run made in this job
on this computer (Windows 11, NVIDIA, one 3840 x 2160 screen at 150%), with the housing `incoming\parts\housing.step`
opened and the pull set to +Z in a test session. Changed: `prometheus/native/` only (`main.cpp`, `app.h/.cpp`,
`viewer.h/.cpp`, a new `resize_check.py`, `README.md`, one bullet of `NEXT.md`). Not touched: result, scene, overlay,
panels.

## The cause, as found

1. **Black view.** After a size change the next frame could be an OpenCASCADE "immediate" redraw. That redraw does
   not remake OpenCASCADE's offscreen buffers: it copies its 4x anti-aliased picture, still at the old size, to the
   window at the new size. A multisampled copy must keep its size, so the copy fails with GL_INVALID_OPERATION.
   OpenCASCADE clears the window to black just before that copy, so the view stays black while the panels (drawn
   after it) still show. OpenCASCADE then turns anti-aliasing off for the rest of the run. As long as frames stay
   "immediate" (nothing turns the camera), every frame fails the same way, which is why it looked permanent. Read in
   OpenCASCADE 8.0.1's `OpenGl_View.cxx` (`RedrawImmediate`, `blitBuffers`) from the vcpkg source archive, and seen
   in the window's log once OpenCASCADE's messages were sent there: `FBO blitting has failed [Error
   GL_INVALID_OPERATION] ... MSAA settings should not be overridden by driver!`.
2. **Stretched view.** Once anti-aliasing was off, the same stale copy no longer failed: it was stretched to the new
   size instead. After maximize the model was drawn at the old size and blown up (blocky edges, stripes too wide).
3. **No pictures while the border is held.** Dragging a border or the title bar runs Windows' own message loop until
   the mouse is let go; the window's main loop, the only place that drew frames, did not run. A `picture` waited for
   the release (and fails after the tool server's 20 s).
4. **No pictures while minimized.** The window draws nothing when minimized, so `picture` timed out after 20 s with
   "The window did not answer", no reason given.

Why the panels job saw it only once: whether the first frame after a resize is full or immediate depends on what
else asks for a full redraw that frame (a camera move, a module changing a look). Releasing a border after a drag
reproduced it every time I tried (3 of 3 runs on the unfixed window, below); 30 quick `SetWindowPos` sizes in a row
did not show black in 2 of 2 runs (but see 2: the view was stretched instead).

## The fix

- `Viewer::resized`: a resize also marks the view for a full redraw (`view->Invalidate()`), so OpenCASCADE remakes
  its buffers at the new size before it copies. Minimized (0 x 0) is skipped.
- `main.cpp`: while Windows' sizing or moving loop runs (`WM_ENTERSIZEMOVE` .. `WM_EXITSIZEMOVE`) a frame is drawn at
  each `WM_SIZE`, and a 15 ms timer keeps frames coming (pictures, glides).
- `Viewer::render`: a GL error left pending by other drawing is cleared before the view draws (OpenCASCADE reads
  `glGetError` after its copy and would blame its copy); if OpenCASCADE still reports a failed copy, the view is
  drawn again in full in the same frame. OpenCASCADE's warnings and errors now go to the window's log.
- `App::tick`: a picture asked while minimized is refused at once: "The window could not do that: it is minimized,
  so there is nothing on screen to take; restore it from the taskbar first."

Commits: f34bd61 (the fix), b20f8d2 (the check script, the test setting, shorter refusal), and this report.

## How it was proved

The check: `python -B prometheus\native\resize_check.py --port 8809 --part incoming\parts\housing.step` (it starts
its own tool server and window; default steps `storm,drag,max,restore,min,restore,drag,700x420,1280x720`). The same
check was run on the window built from d843d57 (built from `git archive d843d57` in a scratch folder) and on this
branch. One run each.

| step | d843d57: picture time | this branch: picture time | dark share, both (middle third) |
|---|---|---|---|
| border held, 1st drag | 5.07 s (only after release) | 0.08 s (while held) | 0.6 to 0.7% |
| border held, 2nd drag | 5.86 s (only after release) | 0.12 s (while held) | 0.1% |
| minimized | 20.04 s, "did not answer" | 0.02 s, refused with the reason | - |
| every other step (9) | 0.02 to 0.66 s | 0.04 to 0.09 s | 0.0 to 0.7% |
| check result | FAIL (5 problems) | PASS | |

That run did not catch the black frame on d843d57 (its storm came first). The black was caught by an earlier
script with the same steps in another order (`start, drag, ...`), on d843d57's behaviour (the build before f34bd61
with only the message log added, and d843d57 itself):

| run | after the drag | after maximize | OpenCASCADE errors in the log |
|---|---|---|---|
| d843d57, start-screen-storm-drag-maximize | 80.3% dark (94.2% middle) | 93.7% dark, still black | (not logged in d843d57) |
| log only, start-drag-maximize | black, as above | still black | 4 x FBO blitting failed |
| log only, start-drag-turn-maximize | 1 black picture, then the model | the model | 1 x FBO blitting failed |
| this branch, start-storm-drag-drag-maximize-min-restore-drag | 0.0% dark | 0.0% dark | none |

In both fixed runs without the test setting (the script run in the last row and the check above) the log has no
`opencascade:` line, no "drawn again" and no pending GL error.

The repair path: `resize_check.py --port 8809 --part incoming\parts\housing.step --steps drag,max,restore,drag
--window-test viewer.resize_as_before=1` (resize as before the fix): the log shows one `FBO blitting has failed`
and, in the same millisecond, "the view was left black by a failed copy; drawn again in full"; all 7 pictures are
0.0 to 0.1% dark and the check passes. One run.

Stretched view: the middle 700 x 450 px of the maximized screen (3840 x 2054), d843d57 against this branch:
`resize-before-3-maximized-stretched-crop.png` shows blocky staircase edges and stripes about 4.6 times too wide
(drawn at 836 x 882 and blown up); `resize-after-4-maximized-crop.png` is sharp with the stripes at their set width.
Seen by eye, not measured.

Shots, in this folder (git-ignored here, as every picture in `reports\`, so they stay on this computer):
`resize-before-1-after-drag-black.jpg`, `resize-before-2-maximized-still-black.jpg`,
`resize-before-3-maximized-stretched-crop.png`, `resize-after-1-after-drag.jpg`,
`resize-after-2-border-held.jpg` (the picture taken while the border was still held),
`resize-after-3-maximized.jpg`, `resize-after-4-maximized-crop.png`.

Build: `prometheus\native\build.bat`, exit 0, no compiler warning or error in the build logs of the four rebuilds.

Self-check: `python -B prometheus\tests\run.py quick --port 8810`: 30 of 32 passed in 248 s. Failed:
`refusal-names` ("This steel was not worked out within the time budget") and `engine-ways-deferred` ("ways() status
is partial"). Both are the Python engine's time budget, while about a dozen other builders were running on this
machine; the self-check does not start the native window, and this branch changes nothing outside
`prometheus/native/` (`git diff d843d57 --stat`). Re-run alone right after
(`run.py quick --port 8810 --only refusal-names,engine-ways-deferred`): 2 of 2 passed in 28.5 s. One run each.

## Not checked

- **The tester's computer.** The tester's graphics card and screen are unknown. On this NVIDIA card the failure is
  the stale-size copy; another driver could fail differently. The repair (draw again in full on any failed copy) and
  the log lines are there so a tester's log says what happened, but nothing here was run on another card.
- **A real hand on the border.** The sizing loop was Windows' own, started by keyboard (window menu, Size, arrow keys,
  Enter) from a script; a mouse drag runs the same loop, but was not tried.
- **Moving the window between screens of different scaling** (`WM_DPICHANGED`): the size follows, the panels'
  scale and the 3D view's resolution do not; not tried (one screen here).
- **Anti-aliasing after a repair stays off** for the rest of the run: OpenCASCADE switches it off on the failed copy
  and has no public way to switch it back. With the fix the copy does not fail here, so it stays on.
- **A picture while minimized** is refused, not taken. Taking one would need drawing the view and panels offscreen.
- Frame times while the border is held, and the full self-check (`run.py full`).
