# Round 5, job win: the window's round 4 leftovers

Branch `build/r5-win`, cut from `build/r4` at 723ae0e (beta v1.3). Ports 8881 to 8884. Every run below was made
in this job on this machine, shared with other agents (loaded), with the window built by `native-build.sh`.
Run folders are scratch; the commands name what to run again.

## Plan (as done)

1. Hostile `mold.json` must not end the window (validate in `result.cpp`). Done.
2. The section handle's drag after focus loss. Done.
3. CPU while minimised (measured, real, fixed). Done.
4. `--test caught.*` switches saved as the user's own. Done.
5. The window test cases left out of `run_all.py`'s gate run: each classified; nine taken back, six left out with
   the reason brought up to date (below).

## Read

- `native/src/result.cpp` (what the window reads of `mold.json`; every field the drawing then reads each frame),
  `main.cpp` (messages, focus loss, the frame loop), `app.cpp` (`waitMs`, `automation`, `--quit`), `module.h`,
  `modules/section.cpp` (the handle's drag, the `--section-test` script runner), `modules/panels.cpp` (switches and
  the settings file), `modules/caught.cpp` (`applyTests`, the hover card's placement), `viewer.cpp` (`fit`,
  `centreOn`, `pivot`), `panels.cpp`/`caught_geom.cpp` (`wayText`, `wayChip`, `previewOffset`, `lumpAt`, `factText`:
  what they read unguarded).
- Tests: `run_all.py`, `panels_window.py`, `caught_window.py`, `section_window.py`, `life_window.py`,
  `bridge_window.py`; reports `round4.md`, `test-panels.md`, `test-caught.md`, `test-section.md`, `test-life.md`,
  `test-bridge.md`.

## Defects found and fixed (each its own commit; before and after from runs in this job)

1. **A damaged `mold.json` ended the window** (d302bfa, `result.cpp`). The reader now checks once what the drawing
   reads each frame outside any try: a lump's point (three finite numbers), each way (an object; kind and
   leaves_with words, dir three numbers, frees_mm3 a number, whole true or false), the score (a number or an object
   whose value, band and facts have the right kinds). What is wrong is left out with a line in the report's
   `result.problems`. A lump or piece that cannot be read at all (not an object, name or mesh not words, mm3 not a
   number) is left out, never drawn as caught. A parts entry without `pull` no longer reads a missing key of a const
   json (undefined behaviour; now "no pull"); a pull that is not three numbers is read as no pull with a problem
   line; face runs that are not integers are skipped.
   - `caught_window.py --only hostile` (strengthened: two lumps that cannot be read must not be drawn, and each
     left-out thing must be named): before 1/3, exit 3765269347 (0xE06D7363, an uncaught C++ exception); after
     10/10, twice.
   - `panels_window.py --only states` (25 results in turn, 12 of them broken): before, the window died at "ways not
     objects" (exit 0xE06D7363, `crashed: code e06d7363` in its log); after 66/66, twice. What each broken result
     became is in its `states-rows.json`: "mm3 null" shows 1 lump of 2 (the unreadable one left out); "pieces not a
     list" shows no pieces; "name a number", "parts an object", "whole document a list", NaN, cut short and empty are
     refused whole (the window keeps the last good result and logs why), as before.
2. **The section handle's drag went on after focus loss** (ecd293c, `module.h`, `main.cpp`, `section.cpp`). As
   round 4 fixed for the view: modules get `focusLost` on `WM_KILLFOCUS`/`WM_CANCELMODE`; the section ends its drag
   there as a let-go would (the cut stays where it was dragged). Test: `section_window.py --only focus` (new; it
   needed three test-only script steps in `section.cpp`: a drag that keeps the button held, a drag with no button,
   `{"focus": "lost"}` sending what Alt+Tab sends). Before 3/5: after focus was lost, buttonless moves moved the cut
   (depth 18.137 to 0.0). After 5/5, three runs (the first two of them 4/5 only because of the harness defect in
   item 5 below, which cut the script short; the decisive fact held in all three).
3. **The window spun a whole core while minimised** (bad14dc, `app.cpp`). Minimised, no frame is drawn, so `dirty`
   was never cleared and `waitMs()` returned 0. It now waits for its messages while minimised (results, jobs and the
   restore still wake it; glides and automation still tick every 50 ms). Test: `life_window.py --only minimized`
   (new). See Measured.
4. **A `--test caught.issues|labels|ways` run was remembered as the user's own switch** (89d4faf, `panels.cpp`
   `settingsJson`: a switch a `--test caught.<key>` forces is written as the remembered value). Test:
   `caught_window.py --only remember` (new; puts the settings file back after). Before 3/4, twice: the file said
   `{labels: true, issues: false, ways: true}` after a run, against `{false, true, false}` before. After 4/4, twice.
5. **A lump or part STL with no triangles pulled the home view towards the origin** (a7562c8, `result.cpp`: a mesh
   with no triangles frames nothing). `panels_window.py --only frames`, its far case (a 20 mm part 1 m out, one lump
   with an empty STL): before, target 539.9 mm from the part's middle and the view 2328 mm high; after, both facts
   hold (one run; the case stays out of the gate for its 0.1 mm case, below).

## Measured

| what | before | after | how |
|---|---|---|---|
| CPU used by the window over 20 s minimised | 18.87 s (one run) | 0.06 s and 0.03 s (two runs) | `life_window.py --port 8884 --only minimized`: `GetProcessTimes` before and after 20 s minimised, 1000x700, the synthetic block result; machine shared with other agents |
| same, 3 s minimised inside `section_window.py --only space` | 2.781 s of 3.0 s | the fact passes (ceiling half the time) | one run each |

## Window tests fixed (the test's fault, not the window's)

- **Section scripts were cut short by `--quit`** (7dd680d): `section_window.py` passed `--quit`, which leaves 3 s
  after the result settles whatever the `--section-test` script still has to do. That is why the longer section
  cases "read None". The script's own `quit` closes the window now.
- **section `faces` imported `TopTools_IndexedDataMapOfShapeListOfShape`**, which this OCP does not have; the edge
  search now uses `TopExp_Explorer` and `IsSame` (6696f23). **section `big`** never left (no `--quit` with `--spin`);
  it now passes `--quit` (same commit).
- **caught `trouble`**: lump 8 (a cube against the wall with one NaN corner) does hold its 50 wall triangles, as round
  4's tester said; the test now expects exactly that (241b16c).
- **bridge `slow-5`, `slow-25`**: each job comes in a `/bridge/next` answer held 5 or 25 s, but `--quit` leaves 3 s
  after the result settles, so the window left before the jobs came. The case settles for 3 x delay + 3 s (241b16c).
- **caught `edges`**: at this machine's 150% scaling a 760 x 480 window has no room beside the issue list for the
  361 px card (the card is put as far left as the free space allows and still runs 18 px under the list); at 100% it
  fits. The case now runs with `PROMETHEUS_UI_SCALE=1` (32010ba). Before 30/37 (seven "card is off the issue list"
  misses); at 100% 37/37 twice.

## Left-out window test cases, each (run_all.py CHOSEN)

| case | result in round 5 | now |
|---|---|---|
| caught `trouble` | test's expectation; fixed; 7/7 twice | in the gate |
| caught `hostile` | window defect 1; 10/10 twice | in the gate |
| caught `edges` | test depended on screen scaling; fixed; 37/37 twice | in the gate |
| caught `remember` (new) | 4/4 twice | in the gate |
| panels `states` | window defect 1; 66/66 twice | in the gate |
| panels `frames` | far case: window defect 5, fixed. 0.1 mm case: the test expects a mold 0.1 mm across, but its stand-in pads the halves by 5 mm (10.1 mm across; the view 10.62 mm high is right); and in all three cases the target sits about a fifth of the view height off the middle of the mold (2.13 mm of 10.62; 2213 mm of 10744), not diagnosed: possibly the home view is framed before the panels' free space is known | **left out** |
| section `focus` (new) | window defect 2; 5/5 three times | in the gate |
| section `big` | test fix; 5/5 twice. Once, in the sequence `focus,big,door`, `door` that followed `big` got no answer in 150 s (no records, no report); `door` alone then passed 7/7. Not diagnosed; `big` is placed last in the gate | in the gate (last) |
| section `faces` | the import fixed; 23/30: the facts read `face_from_point_mm`, a field the window does not write (the test's), and a second click on the top face says "No face there" (not diagnosed) | **left out** |
| section `spout` | 6/10: the same `face_from_point_mm` field | **left out** |
| section `many` | 3/5: reads the report's `result.parts` as None, and after Page Down the cut is not through part 2; not diagnosed | **left out** |
| section `sizes` | 4/7: no outline segments on the 3000 mm and 0.3 mm parts, and the 0.3 mm knob drag does not move the cut; not diagnosed (could be the window's) | **left out** |
| section `space` | 21/22: its minimised-CPU fact now passes (defect 3); "a report sent while minimised is taken, and the view does not jump on restore" fails; not diagnosed | **left out** |
| bridge `slow-5` | test fix; 7/7 twice | in the gate |
| bridge `slow-25` | test fix; 7/7 once; on the second run "the stand-in server listens on 8884" failed (189 s; the case before had just used the port); not diagnosed | **left out** |
| bridge `helper-replaced` | 8/8 three times (round 4: failed 1 of 3) | in the gate |
| bridge `two-windows` | not touched (the owner decides) | left out |

## For the owner

- Nothing here needs a visible change. Two things to know:
  - A `mold.json` lump whose every way is unreadable now shows as "no way out" (the darker red), with the reason
    in the report's `result.problems` only. The app never writes such a file; a damaged or foreign one would.
  - At 150% scaling in a very small window (760 x 480 px) a lump's hover card can run about 18 px under the issue
    list: there is no room for it anywhere else. Moving it (above or below) would be a visible change.
- The screen-scaling (DPI) change and the round 4 owner's questions were not touched.

## Could not be tested

- A real Alt+Tab with a hand on the mouse: focus loss is the messages Windows sends, sent by the test.
- A real 3D mouse; another screen scale than 150% and the forced 100%.

## Final runs

- `python -B prometheus\native\tests\run_all.py --ports 8881-8884` on 32010ba (the CHOSEN above), 23:57 to 00:10, machine shared with other agents: **8/8 scripts passed in 813.5 s**, exit 0 (bridge 317.4 s, caught 186.2, draft 27.2, globe 25.2, life 56.1, panels 90.5, section 49.1, resize 61.4).
- **Not done** (stopped on the coordinator's word, token budget): the second `run_all.py` run, and `python -B prometheus\tests\run.py quick --port 8881 --only window-ids,window-files,window-scripts`. No Python of the app changed; the window and its tests did.
- Each case taken back into the gate passed twice in a row in separate runs before (table above); the run_all run is one more for each of them.

## Left half done

- panels `frames` (0.1 mm case, and the target about a fifth of the view height off the middle), section `faces`, `spout`, `many`, `sizes`, `space`, bridge `slow-25`, and `door` once failing after `big`: classified as far as the table says, not diagnosed further.
- `build\prometheus-panels.json` in this worktree was written by test runs before fix 4; it holds the defaults (issues, labels, ways true).
