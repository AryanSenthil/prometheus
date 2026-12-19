# Round 4 tester `app2`: the tool server's tools (part 2) and the three doors

Worktree `.swarm\b3\t-app2`, branch `build/t-app2`, cut from `build/next` at 6cadee6. Ports 8839 to 8842. Every
number below comes from a run made in this job on this (shared, loaded) computer, with the command beside it.
Status: **in progress** (this report is written first and kept current).

## Plan

1. Read every line of my area (below), list every way it can fail.
2. Probe each failure mode against a fresh app (`harness.App`, own port, fresh `--home` in a temporary folder), with
   a stand-in window (a thread that long-polls `/bridge/next` and answers on `/bridge/done`) where a window is needed.
3. Fix genuine defects, each in its own commit, with a test that fails before and passes after.
4. Checks in `prometheus/tests/checks_r4_app2.py`, wired into `run.py` (slow ones full only).
5. One `run.py quick --port 8840` at the end.

## Read

(filled in below as read)

## Failure modes listed

(filled in as probed)

## Tests written

## Defects found

## For the owner

## Could not be tested

## Final runs
