# Test report: the self-check and its checks (round 4, job `t-selfcheck`)

Branch `build/t-selfcheck`, cut from `build/next` at 6cadee6. Ports 8859 to 8861 used. Every number below comes from
a run made in this job on the shared, loaded machine (about a dozen other agents). **Stopped early at the
coordinator's word (token budget)**: the planned third quick run, the full run, the runner tests (Ctrl-C, `--only`,
`--port` errors) and `run_all.py` were not done. What is below is what was proved before the stop.

## Read

| file | lines | what it does |
|---|---|---|
| `prometheus/tests/run.py` | 139 | the list of checks, the loop, PASS/FAIL lines, the total, exit 0 only if all passed |
| `harness.py` | 160 | `App` (the app on a spare port, fresh `--home`), `Fail`, `need`, `scratch` temp folders |
| `checks_app.py` | 361 | flow, refusals, names, restart, angled pull, three doors, every tool, safety |
| `checks_engine.py` | 309 | the nine and twelve cases through the strict judge, wall sliders, cavity step, names, ways deferred |
| `checks_harden.py` | 399 | network paths, request paths, big part, hostile sessions, bridge, small doors, first sentences, order, direction words |
| `checks_background.py` | 117 | the long build on its own app with `--budget 2` |
| `checks_draft.py` | 111 | the draft at open, look, try, keep, stale |
| `checks_merge.py` | 38 | the quick mold's names and the cavity's note in the answer |
| `checks_comment.py` | 124 | the comment tool in-process with a fake window |
| `checks_window.py` | 195 | ids, files, a structural read of the browser window's scripts |
| `checks_quick.py`, `checks_quick_pictures.py` | 317, 166 | the quick mold against the judge's floors, cold time, meshes, card, pictures |
| `prometheus/app.py` (parts) | 3071 | `BUDGET` 8 s, `DRAFT_WAIT` 2 s, `wait_ways`, `caught`, `open_file`, `main`'s port check |
| `prometheus/engine/__init__.py`, `__main__.py`, `worker.py` (parts) | | the worker process, its budget, how it ends on a closed pipe |

## Failure modes listed

1. **Processes left after a pass**: tested. Quick run 1 and 2 (unchanged code, `TEMP` pointed at a folder of mine):
   no process on my ports after either, **but one home folder left each time** (`prometheus-selfcheck-*` with
   `app.log` holding an engine worker's traceback). Defect 1, fixed.
2. **A kill of run.py** (TerminateProcess, as Task Manager or a CI timeout does): tested by hand
   (`killtest.py`, scratch): 3 s after the kill, `app.py` (launcher pid 99044, app 85012, two engine workers) still
   held port 8860; a second `run.py quick --port 8860` then failed every app check with "port 8860 already answers"
   (exit 1). Defect 1, same fix (the job dies with run.py). **The after of this case was not run** (stopped early).
3. **The port given already taken**: tested (case 2 above). run.py does not test the wrong program: each app check
   fails with "port N already answers; something else is using it". Not a defect. Untidy: every app check repeats
   the same failure, and each refused start made an empty home folder (fixed in the same commit, not separately
   proved).
4. **Engine workers outliving a stopped app**: tested by `selfcheck-stop-mid-build` (below).
5. **Ctrl-C / an exception in a check**: read, not run. `atexit` stops the app; the `scratch()` temp folders
   (`harness.TEMP`) are removed only at the normal end of `main`, so after Ctrl-C they stay. Not fixed.
6. **No per-check ceiling**: read. No check can hang forever (every HTTP call, subprocess and wait has a timeout),
   but the bounds add up (a tool call 240 s, `mcp.py` 180 s, the quick workers 900 s). Not a defect; for the owner.
7. **`--port abc`**: read: `int()` raises, a traceback and exit 1 (the same code as "a check failed"). Not run.
8. **`--only` unknown name, `--list`, exit codes**: read; `--only` refuses an unknown or empty name with exit 2;
   `--list` works (run, above); exit 0 only when every check passed (runs above). Not run with a bad name.
9. **Order dependence**: `long_build` and `stop_mid_build` stop the shared app; run.py starts it again for the next
   check (seen working in the runs). `doors-every-tool` and `doors-refusal-has-do` share one cached set of calls;
   each computes it if alone. Not run in other orders.

## Flaky checks (from round 3's reports and my reading; none failed in my two quick runs)

| check | cause (file:line) | status |
|---|---|---|
| `app-angled-pull` | `checks_app.py:188`: `set_pull` median must be under 2.0 s. Measured here 1.33 s (run 1), 1 pull. Also `caught` waits only `BUDGET` (8 s, `app.py` `wait_ways`) for the ways, and the app's own ways search is cut at 8 s (`search_ways`), so on a slow machine it answers "not all known yet". The `pending` status straight after `set_pull` already proves the ways were deferred, without a clock. | not changed (no run failed) |
| `app-draft` | `checks_draft.py:35`: needs the draft in `open_file`'s answer, but `open_file` waits only `DRAFT_WAIT` 2 s (`app.py:40`) and says `drafts_coming` otherwise, which TOOLS.md allows (`look` returns it). Also `draft_s <= 3.0`. Passed here: draft in 0.21 s (run 1). | not changed |
| `engine-official-guess` (full) | the cases are built by `python -m prometheus.engine` at its 8 s default budget, three at once (`CASE_WORKERS`); a guess the clock stops leaves steel caught (204.9 mm3 in round 3), so the total depends on speed. | not changed; full not run |
| `engine-ways-deferred` | fixed in round 3 (120 s ceiling); passed here (odd pull complete in 7.5 s, run 1). In full, the odd-pull replays go through `Box.judge` at the 8 s default (ways.md says so). | full not run |
| `quick-cold`, `quick-pictures`, `safety-big-part`, `safety-hostile-sessions` | ceilings on time (2 s, 3 s, 10 s, 10 s); measured 0.88 s, 1.17 s, 0.03 s, under 1 s. | not changed |

## Tests written

- `prometheus/tests/checks_r4_selfcheck.py`, check `selfcheck-stop-mid-build` (full only, about 12 to 25 s): stops
  the shared app, starts its own with `--budget 2`, opens `examples/housing-big.step`, sets +Z (the build goes on in
  an engine worker), reads the app's process tree from the Windows process snapshot (not from the harness), cleans
  up, and needs every process of that tree gone within 15 s and the home folder removed. Run through a scratch
  driver that calls the function as run.py does: before 1 run FAIL, after 1 run PASS (below). Not yet run inside a
  whole `run.py full`.

## Defects found

1. **The self-check leaves its app's home folder in %TEMP% after every run, and a killed run.py leaves the app on
   the port.** Reproduction: `run.py quick --port 8859` with `TEMP` set to an empty folder: after the run that folder
   holds `prometheus-selfcheck-*/app.log` (run 1 at 21:39, run 2 at 21:52; the log ends with an engine worker's
   `OSError: [Errno 22]` traceback). Cause: `harness.py` `App.start` used a plain `Popen` of the venv launcher;
   `terminate()` stops the launcher and, through it, `app.py`, but the engine workers `app.py` started run on until
   they next write, keep `app.log` open, and `rmtree(ignore_errors=True)` silently leaves the folder; when run.py is
   killed nothing stops `app.py` at all. Fix 48da4f3: the app starts suspended inside a Windows job object with
   KILL_ON_JOB_CLOSE (`harness.Job`), `stop` ends the whole job, `cleanup` retries `rmtree` for up to 5 s; the port
   is probed before a home folder is made. Test: `selfcheck-stop-mid-build`. Before (the 6cadee6 export,
   `drive.py ... stop_mid_build`, port 8860): **FAIL** "the stopped app's home folder is still there: ['app.log']".
   After (port 8861): **PASS** "4 processes ... gone with all of them, and its home folder is removed"; the temp
   folder empty and no process on 8859 to 8862 afterwards. A first after-run without the `rmtree` retry still failed
   (the processes were gone, the file was let go a moment later), hence the retry. Not re-proved after the fix: the
   kill-of-run.py case (2 above).

## For the owner

- `app-angled-pull`'s 2.0 s bound and `app-draft`'s premise that the draft is always in `open_file`'s answer depend on
  the machine's speed; both have a signal that does not (the `pending` ways status; `drafts_coming` plus `look`).
  Changing them was planned, not done.
- The app's background ways search is cut at the 8 s `BUDGET` and keeps `partial` as final (round 3's ways.md
  proposal of its own ceiling): a slow machine gives the engineer fewer proved ways. Not changed (not a test fix).
- `engine-official-guess` in full compares a total that depends on whether the guess finished inside 8 s.

## Could not be tested / not done

- `prometheus/native/tests/run_all.py`: **not written** (stopped before it). Planned: discover every `*.py` in
  `prometheus/native/tests/` not starting with `_` plus `prometheus/native/resize_check.py`; read each script's
  options (argparse `--help`, else the `sys.argv` lookups in its source; `resize_check.py` reads `sys.argv` itself
  and takes `--port` and `--out`); one port each from `--ports`, a taken port passed over; each script in a
  `harness.Job` so a ceiling or a leftover window/server is stopped with the whole tree; PASS/FAIL line per script,
  a total, exit 0 only when all passed. `harness.Job` (in 48da4f3) is the piece it would reuse.
- The third quick run and the full run; Ctrl-C (an `_thread.interrupt_main` driver was planned); the after of the
  kill case; `--port abc`; a bad `--only` name.

## Final runs

| tree | command | result | seconds | notes |
|---|---|---|---|---|
| 6cadee6 | `run.py quick --port 8859` (run 1, 21:35) | **40/40** | 238.0 | one home folder left in TEMP; no process left |
| 6cadee6 (harness edited on disk during the run; run.py had loaded the old one) | `run.py quick --port 8859` (run 2, 21:47) | **40/40** | 271.1 | one home folder left in TEMP |
| 48da4f3 (working tree before commit) | `run.py quick --port 8861 --only window-ids,app-flow` | 2/2 | 10.5 | after the fix: the app starts and stops through the job |
| 48da4f3 | `run.py --list` | lists 41 checks, `selfcheck-stop-mid-build` full only | | |

The required final runs (`quick --port 8860` twice, `full --port 8861` once) were **not run**: stopped by the
coordinator.
