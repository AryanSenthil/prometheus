# Round 4 tester `panels`: the window's drawing (result, scene, overlay, timeline, panels)

Branch `build/t-panels`, cut from `build/next` at 6cadee6. Ports 8823 to 8826. Every number below comes from a run
made in this job on this computer (shared with about a dozen agents, so every time is a loaded time).

Status: **stopped early on the coordinator's word (token budget)**: one defect fixed and proved, two found and not
fixed (reproductions below), several cases written but not run. The final whole `run.py quick` was skipped as asked.

## Plan

1. Read every line of the area (below) and list the ways it can fail.
2. Write `prometheus/native/tests/panels_window.py` in the pattern of `draft_window.py`: hand-made sessions served by a
   stand-in, the window headless (`--shot --report --quit --timeout`), facts read from the report.
3. Run it on the unchanged build; every failing fact that is a genuine defect gets a small fix in its own commit, with
   the test's result before and after.
4. One `run.py quick --port 8824` at the end.

## Read

| file | lines | what it does |
|---|---:|---|
| `src/result.cpp` / `.h` | 354 / 19 | fetches `mold.json`, the STL meshes, the session's STEP faces; builds `Result` (parts, pieces, lumps, the draft) |
| `src/scene.cpp` / `.h` | 356 / 38 | the AIS objects per part, piece and lump; show/hide (`refresh`), timeline placing (`place`), clicks |
| `src/overlay.cpp` / `.h` | 130 / 18 | ImGui set-up; the thin layer (unused once the panels module sets `replacesThinLayer`) |
| `src/timeline.cpp` / `.h` | 116 / 15 | segments, `pieceU`, `offsetAt`, `describeOpening`, `dirText` |
| `src/mesh_prs.cpp` / `.h` | 184 / 33 | a piece or lump drawn from triangles (welded normals, feature edges, picking) |
| `src/modules/panels.cpp` | 2065 | parts bar, pills, hidden chip, corner, issue list, nav, bottom bar and timeline, status line, tips, Comment card |
| `src/modules/panels_draw.h` | 28 | css colours and draw helpers |
| `src/modules/panels_icons.cpp` | 117 | the browser's icons redrawn |
| `src/modules/panels_state.h` | 32 | `State::panels` |

## Failure modes listed

1. A press on a timeline marker held while a newer result replaces the old one, then let go (stale marker index):
   **tested** (`panels_window.py --only press`), **defect, fixed** (below).
2. Long non-ASCII part names cut with an ellipsis (`fit()`, panels.cpp line 473): **defect found, not fixed** (below).
3. A lump note cut at 44 bytes in the issue row (`shortReason`, panels.cpp line 111) can split a UTF-8 character:
   found by reading; `--only names` passed (1 run) because its cut fell on a whole character; engine notes are ASCII
   (grep of `engine/worker.py`), so not reachable today. Not fixed.
4. mold.json with wrong types in fields the panels read each frame (`ways[]` not objects, `frees_mm3` or `whole`
   null, `because[]` not objects): `wayText`, `wayChip`, `factText` call `json::value()`, which throws, and nothing
   catches it in `App::frame` (main.cpp line 234), so the window would end ("an error nobody caught"). Found by
   reading; the `states` case that serves these was written but **not run**. The real app writes numbers and booleans
   there (engine/worker.py line 1425), so it is hand-made input only.
5. A parts entry without `pull`: result.cpp line 260 reads `(*mp)["pull"]` on a const json, undefined in
   nlohmann when the key is missing (release build: no check). Found by reading; in the `states` case, **not run**.
6. A lump or part STL with no triangles: result.cpp line 327 grows the frame with its `lo = hi = (0,0,0)`, so home and
   fit would take in the origin. Found by reading; `--only frames` written, **not run**.
7. A result that cannot be read (NaN from Python's `json.dumps`, a type error) keeps the old picture on screen with no
   words once a result was shown (app.cpp `onStatus` adds the problem only before the first one). Found by reading,
   not run; the real server writes mold.json whole (`temp.replace`) and serves it from memory, so cut-short and
   replaced-while-read cannot happen from it.
8. One, nine, many parts; 640x400, 900x1600, 3840x1000; draft, checking, checked, stopped, stale; empty results;
   missing, empty and corrupt meshes; 2 m and 0.1 mm parts: cases `one` (run, pass), `nine`, `many-*`, `states`,
   `meshes`, `frames` written; only `one`, `press`, `names` and `many-640x400` were run.

## Tests written

`prometheus/native/tests/panels_window.py` (window test, not wired into `run.py`):
`python -B prometheus\native\tests\panels_window.py --port 8823 --out <folder> [--only ...]`. A stand-in server
publishes hand-made results and hands the window `state` jobs; facts come from `--report`, the `state` answers, the
`--section-test` record, the exit code and the window's own log lines (by process id). The settings file beside the
exe is set to the defaults per case and put back after.

| case | asserts | runs and results |
|---|---|---|
| `one` | 1 part, 2 pieces, 3 lumps read; rows 1 to 3; title "3 caught"; "lowest 80"; parts bar rows; no switcher; no status line; no crash | 2 runs, 9/9 both (3.4 to 3.9 s) |
| `press` | the press lands, the newer result is shown while held, the window leaves normally, the script ends, no crash in the log, the cursor stayed over the window | before the fix 1 run 3/6; after 2 runs 6/6 (7.8, 7.9 s) |
| `names` | issue-row words with a non-ASCII note are whole UTF-8 | 1 run, 4/4 |
| `many-640x400` | 40 long and non-ASCII names drawn whole, 60 rows, 200 pieces | 1 run on the unfixed build: the window wrote an **empty report** (see defect 2); the harness then read it as `{}` (fixed in the harness) |
| `nine`, `many-900x1600`, `many-3840x1000`, `states`, `meshes`, `frames` | see the script's docstring | **not run** |

Report fields added for the test (panels.cpp, commit cecf365, a few lines): `panels.parts` (the open parts bar's rows
as drawn), `panels.switcher` (the switcher's name as drawn), and `state` answers carry `panels.drawn` (a copy of the
report's `panels`).

**Caution for the integrator**: `panels.drawn` in the `state` answer copies strings drawn by `fit()`. Until defect 2
is fixed, a cut non-ASCII part name there is invalid UTF-8, and `json::dump` in the bridge's send thread would throw
on it (a crash on an agent's `state` call). Take cecf365 only together with a fix of defect 2, or drop the
`st["panels"]["drawn"]` line.

## Defects found

1. **Stale marker index crashes the window** (fixed, 4ef9e10). Reproduction: `python -B
   prometheus\native\tests\panels_window.py --port 8823 --only press` (press on issue 1's timeline marker, a newer
   result with no lumps lands, let go). Cause: panels.cpp `drawTimeline`, on release `p.caught[down_.mk - 1000]`
   for a marker index taken at the press; past the end once the result changed. Before: 3/6, exit 3221225477
   (0xC0000005), "crashed: code c0000005" in the log. After: 6/6, twice.
2. **A long non-ASCII name cut with an ellipsis is broken UTF-8** (not fixed). panels.cpp line 473, `fit()`:
   `do t.pop_back(); while (back is a continuation byte)` stops with the character's lead byte still there, so the
   result ends in a lone lead byte before the "…". From reading (not seen in a picture): ImGui's decoder then draws
   replacement glyphs instead of the ellipsis, and nlohmann's `dump` throws on such a string. Seen once:
   `panels_window.py --port 8823 --only many-640x400`, on the build of cecf365 (the `fit()` code is the same at
   4ef9e10), left an **empty report file**; that `dump` threw on the new `panels.parts` field is the likely cause, not
   proved (the exit code of that run was not recorded). Fix (one loop): pop continuation bytes, then the lead byte;
   then rerun `--only many-640x400,many-900x1600,many-3840x1000`.

## For the owner

Nothing that needs a visible change.

## Could not be tested

The cases marked not run above (stopped for the token budget); a real hand on the mouse (all input is scripted
window messages); another screen scale (the press case uses `PROMETHEUS_UI_SCALE=1`).

## Final runs

Whole `run.py quick` skipped on the coordinator's word. Last runs: `panels_window.py --port 8823 --only press,one`
on 4ef9e10: press 6/6, one 9/9 (loaded machine).
