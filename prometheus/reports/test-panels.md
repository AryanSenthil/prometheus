# Round 4 tester `panels`: the window's drawing (result, scene, overlay, timeline, panels)

Branch `build/t-panels`, cut from `build/next` at 6cadee6. Ports 8823 to 8826. Every number below comes from a run
made in this job on this computer (shared with about a dozen agents, so every time is a loaded time).

Status: **in progress** (plan written first; sections fill in as runs are made).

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

(filled in as they are tested)

## Tests written

## Defects found

## For the owner

## Could not be tested

## Final runs
