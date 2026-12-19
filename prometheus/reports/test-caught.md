# Round 4 test: the window's caught-steel module (`caught`)

Build round 4, 18 December 2026. Tester `caught`. Branch `build/t-caught` (cut from `build/next` at 6cadee6),
ports 8827 to 8830. Brief: `.swarm\b3\briefs\ROUND4.md` and the job message. Status: **in progress** (this file is
written first and kept current).

## Plan

1. Read every line of `prometheus/native/src/modules/caught.cpp`, `caught_geom.cpp/.h`, `caught_prs.cpp/.h`,
   `caught_state.h`, and what they lean on (`result.cpp` readers, `scene.cpp` install/hidden/highlight, the panels'
   issue list for the numbers). Keep a numbered list of every way it can fail.
2. Write `prometheus/native/tests/caught_window.py` in the pattern of `draft_window.py`: hand-made sessions served by
   a stand-in tool server, the window headless with `--shot --report --quit --timeout`, facts from the report.
   Cases by lump count (0, 1, 2, 60, 200), kind (draft, exact, no way out, mixed), mesh trouble (none, empty,
   degenerate, NaN, far away), crowding, hover near each edge of a small window, a stale index, Ways, a section, spin,
   and a red-pixel count where no caught lump is.
3. Fix genuine defects only, each in its own commit with a test that fails before and passes after.
4. One `run.py quick --port 8828` at the end.

## Read

(filled in below as read)

## Failure modes listed

(numbered; each marked tested / not a defect / could not be tested)

## Tests written

## Defects found

## For the owner

## Could not be tested

## Final runs
