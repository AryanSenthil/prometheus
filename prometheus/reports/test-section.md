# Round 4 test: the window's section tool and the 3D mouse input (tester `section`)

Worktree `.swarm\b3\t-section`, branch `build/t-section`, cut from `build/next` at 6cadee6. Ports 8831 to 8834 (only
8831 used). **Status: stopped early at the coordinator's word (token budget).** One defect found and fixed with a
before/after run; the window test is written but only its `door` case was run; everything else below is marked as
not run. No whole `run.py quick` was run (the coordinator said to skip it).

## Read

- `prometheus/native/src/modules/section.cpp` (1838 lines at 6cadee6): the whole section module: choosing a face,
  the cut (one clip plane per shown object, capping, outline), the handle, the cut bar, the view tool's `section`
  key, and the `--section-test` script runner. Read every line.
- `section_geo.cpp` (374) / `section_geo.h` (44): faces of a mesh (smooth and flat patches) or of the STEP file,
  `faceAt` (flat or curved, the normal at a point), `nearestOnGeo`. Read every line.
- `section_state.h` (16), `section.h` (14): the shared cut state and the button/bar rectangles.
- The 3D mouse path: `viewer.cpp` `Viewer::message` (WM_INPUT -> `Viewer::spaceMouse`), `Controller::Update3dMouse`,
  `Viewer::applySpace`; `main.cpp` (WM_INPUT routing, the main loop); `app.cpp` (`--space-test`, `frame`, `waitMs`).
  Read those functions; no change made there.
- `app.py` `view()` and `direction()`/`unit()` (the agent's door to the section).

## Failure modes listed

1. A cut normal of zero length. `sync()` builds `gp_Dir(-n)`, which throws `Standard_ConstructionError` when n is
   zero (this build does not define `No_Exception`); `frame()` has no catch, so the window ends. Reached by
   (a) a face cut on a mesh whose triangles have no area (`faceAt` returns a zero normal), (b) a `section` vector of
   no length: app.py refuses [0, 0, 0] but its `unit()` turns [1e308, 0, 0] into [0, 0, 0] (the square overflows to
   inf). **Tested (door case); defect, fixed** (below).
2. Face cuts on each kind of face (plane, cylinder, sphere, cone, B-spline), a tiny face, a far-side face, an edge,
   empty space, a mold half, a caught lump, a draft lump while checking: **test written (cases faces, spout, draft),
   not run.**
3. A lump with no mesh (`caught-3`, mesh file missing): refused by name. **Test written (faces), not run.**
4. The result changed under the cut (the cut's lump gone): the cut stays, state answers, a push works. **Tested
   (door): holds.**
5. Huge numbers (push, depth, turn 1e300, offset 1e300): clamped. **Test written (faces), not run.** By reading:
   `fitOffset` clamps; turn by 1e300 degrees stays finite.
6. Infinity in a section argument: app.py's `json.dumps` writes `Infinity`, which the window's JSON parser refuses;
   `pollLoop` then drops the whole bridge message, so the job is never answered and the tool call waits for the
   bridge's own timeout. **By reading only, not run** (repro below, for the owner).
7. Mouse: Esc, S, a click in empty space, a second click, a double-click elsewhere, knob drag, the Section button
   twice. **Test written (faces), not run.** Prior evidence: native-b and its checker ran these.
8. No part open; 40 parts (Page Down with a cut on); a 3000 mm and a 0.3 mm part. **Tests written (none, many,
   sizes), not run.** By reading: a part under 1.7 mm deep along the cut gets the 0.05 mm floor of the Part C rule,
   so a cut can hardly show anything on a part thinner than 0.05 mm (not a defect for real parts).
9. Frame time with a cut on connector-insert.step (75,948 triangles): **test written (big: 300 turned frames, the
   report counts frames drawn with the cut on), not run.**
10. 3D mouse: each axis, a button report, another vendor, +-32767/-32768 values, a flood of 3,000 reports, a report
    while minimized, reports during a knob drag, reports with no part. **Test written (space, none), not run.**
    By reading, what each axis does (README says the signs are a guess; not changed): rotation x tilts (pitch),
    rotation z turns about the vertical (yaw), rotation y (roll) is read into `smooth_[2]` but never applied;
    translation x slides left/right, translation z slides up/down on screen, translation y zooms. The code's comment
    says "pushing the cap in zooms", but the cap's push axis is z in OpenCASCADE's convention (`.z` up/down), which
    here slides; this disagreement is for the owner's hand on a real device. Values are clamped to [-1, 1], so
    32767 is full deflection. Only the first of `dwCount` reports in one WM_INPUT is read.
11. Minimized: `Viewer::resized` sets `dirty` on a minimize, `waitMs()` returns 0 while dirty, and `frame()` (the
    only thing that clears dirty) is skipped while iconic, so the main loop may spin at full speed while minimized.
    **By reading only, not measured** (the `space` case measures it: CPU seconds over 3 s minimized). Files are
    tester `life`'s (main.cpp, app.cpp): not changed.

## Tests written

- `prometheus/native/tests/section_window.py` (window test; `python -B prometheus\native\tests\section_window.py
  --port 8831 --out <folder> [--only ...]`): a stand-in tool server, a session folder written per case, the window
  run with `--section-test` and `--report`; nine cases (faces, door, spout, draft, none, many, sizes, big, space; see
  its docstring). Exit 0 only when every fact holds.
  - **Run: `door` only**, twice (once before the fix, once after): 3/7 then 7/7, 12 to 13 s each. The other eight
    cases have never run: they may need fixing of the test itself before they are trusted.
- Test-only plumbing in `section.cpp` (no UI change): `waitFor` takes `"exact": true` (wait for the STEP faces,
  which come about 1.5 s after the result); new steps `{"space": {...}}` (3D mouse reports through
  `Viewer::spaceMouse`, k a frame for n frames) and `{"minimize": {...}}`; records gain `part`, `exact`, `view.up`;
  `--report` gains `section` (the cut, and how many `--spin` frames were drawn with it on).

## Defects found

1. **A cut direction or face of no length crashed the window** (failure mode 1).
   - Reproduction: `python -B prometheus\native\tests\section_window.py --port 8831 --out <folder> --only door`
     (job 4 is `view {"section": {"face": {"name": "caught-2", "near": ...}}}` on a lump whose STL has only
     zero-area triangles; job 5 is `view {"section": {"normal": [0, 0, 0], "point": null}}`, what app.py sends for
     `section=[1e308, 0, 0]`). Through the real app: `view section=[1e308,0,0]` (not run here).
   - Cause: `section.cpp` `cutOnFace` took `faceAt`'s zero normal, and `section()` took `unit3([0,0,0])` = zero;
     `sync()` then built `gp_Dir` from it (throws), uncaught in `App::frame`. Log: `crashed: code e06d7363`.
   - Fix: refuse both in `section.cpp` with words the tools already use ("That body has no faces to cut on.",
     "That direction has no length." / "Give a direction that points somewhere."). Commit `Fix: a cut direction or
     face of no length crashed the window (section)`.
   - Test before: door 3/7 (the window died at job 4; jobs 4 to 6 unanswered). After: 7/7. The zero-direction job
     alone was not run before the fix (the window had already died at job 4); its crash is by reading (same throw).

## For the owner

- Failure mode 6 (Infinity): `view section_push=1e999` over HTTP or MCP likely leaves the call unanswered until the
  bridge times out. Fix would be in app.py (refuse non-finite numbers) or the window's bridge (answer a job it
  cannot read). Not run, not fixed.
- Failure mode 11 (busy loop while minimized): measure first with `--only space`; if real, the fix is in tester
  `life`'s files.
- Failure mode 10: the 3D mouse's push axis slides rather than zooms; to be judged with a real device.

## Could not be tested

- A real 3D mouse (none connected), a real hand on a real mouse.
- Everything marked "not run" above, for lack of budget.

## Final runs

- `section_window.py --port 8831 --only door`: before the fix 3/7 (12 s), after 7/7 (13 s); one run each, loaded
  machine. No `run.py quick` (skipped at the coordinator's word). Every window and stand-in started here stopped
  (the test kills its window by its own process handle; the stand-in is closed in `finally`).
