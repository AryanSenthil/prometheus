# Round 4 exact-engine tests

## Read

Read the shared and round briefs, then the round 3 reports in the requested order. Line counts below are from the baseline tree.

| File | Lines | Purpose |
| --- | ---: | --- |
| COMMON.md | 70 | Shared instructions |
| ROUND4.md | 100 | Round-specific testing and reporting instructions |
| next-build.md | 267 | Merge contracts and regression history |
| graze.md | 122 | Half recovery, dust allowance and tilted fixtures |
| ways.md | 119 | Deferred ways and score timing |
| engine.md | 273 | Exact-engine contracts and earlier fixes |
| engine-measurements.md | 138 | Build, judge and replay measurements |
| engine/__init__.py | 449 | STEP cache, worker pool, deadline API and STL export |
| engine/worker.py | 1561 | Opening proof, decisions, memo states and framed worker |
| engine/geometry.py | 421 | Pull frame, steel partition, sweeps and candidate geometry |
| engine/facts.py | 273 | Score measurements |
| engine/chosen.py | 172 | Face mapping, nearest-face and forming calculations |
| engine/directions.py | 114 | Contact-constrained candidate moves |
| engine/cad.py | 165 | STEP read, tessellation and names |
| engine/sheets.py | 141 | Connected shells and grouped sweeps |
| engine/score.py | 78 | Score formula and aggregation |
| engine/__main__.py | 22 | Job-to-STL CLI |
| engine/build.cmd | 8 | Windows CLI launcher |

## Failure modes listed

1. **Tested** by `engine-r4-mesh`. Empty, single-triangle, open, reversed, zero-area, NaN and float32 overflow meshes at a zero budget. A cube with an added repeated-vertex triangle exercises the weld and discard path separately.
2. **Tested** by `engine-r4-scale`. Pull magnitude, zero, NaN and wrong shape. Closed cubes at 0.1 mm and 2 m.
3. **Tested** by `engine-r4-tilted`. Three prior tilted export failures, closure and partition via the strict judge.
4. **Tested** by `engine-r4-budget` and `engine-r4-late-frames`. Zero, negative, 0.001 s, exact deadline, late checkpoint and late terminal frames. Empty ceiling versus a continued build under a larger ceiling.
5. **Tested** by `engine-r4-faces-cache`. Valid cold and warm same-name STEP inputs, empty file, empty NPZ, truncated ZIP, older cache version and another part's archive under the requested filename.
6. **Tested** by `engine-r4-memo`. Identical triangle bytes with and without STEP labels may not share decisions by numeric face.
7. **Tested** by `engine-r4-worker-exit` and `engine-r4-cancel`. Real subprocess early exit, error frame, kill after a complete checkpoint, truncated frame and next build. Controlled late cancellation while collecting the terminal checkpoint.
8. **Tested** by `engine-r4-rebuild`. Two builds at once, independent worker PIDs, order refusal rollback, incremental rebuild and exact replay names.
9. **Tested** by `engine-r4-grazes`. Dust either side of 0.005 mm, real graze geometry against each half, remaining obstruction and failed split export.
10. **Tested** by `engine-r4-ways`. Pending scores, partial budget, deferred build after the caller stops waiting, completion and replay, missing lump or worker, preservation of the original result.
11. **Tested** by `engine-r4-face-distance`. Collinear triangles can report an impossible exact hit by treating every point as lying in their projection.
12. **Tested** by `engine-r4-worker-pool`. A burst of cold warmups can exceed the idle worker limit.
13. **Tested** by `engine-r4-facts`. Opposed contacts leave only the two bore directions, a slot measures its wall distance, and the exact score factors work at the selected endpoints.
14. **Not a defect** for immutable finished engine memos. They live only inside one worker process. Truncated, empty and older disk build archives do not exist at this layer. Same-geometry face provenance is the exception tested in item 6.
15. **Not a defect** for a fixed-budget guess to return fewer proved pieces than a longer guess. The existing engine report documents checkpoint-dependent output. Full strict regressions check that the output still obeys the proof.
16. **Could not be tested** for arbitrary conflicting simultaneous STEP writes or system-level disk faults. Tests isolate one cache in a scratch folder and deliberately replace that cache's files.
17. **Could not be tested** at the app boundary. A search may be superseded by a newer build or a new session while its result is in flight. The engine test stops waiting on a live search and checks what the eventual reply contains. It does not exercise app publication.
18. **Tested** in the existing offline strict selections. Chosen faces over holes, ordering across the same step, cavity order rollback, stable user-supplied names, and CLI JSON/STL round trips on official and hard parts. Each existing suite's own assertions set the coverage.
19. **Could not be tested** for all STEP reader ambiguity. The stepped regressions use valid solids. Shell-only transfer, missing face tessellation, and coincident STEP instances with the same volume and centre were identified in `cad.py`. No shell-only fixture or named coincident assembly was judged here.
20. **Could not be tested** for all search-cache aliasing. The exact build memo is covered at the face-label boundary. The finer direction trial cache in `geometry.py` also compares obstacle volumes. Equal-volume obstacles with different placement were not reproduced through a public decision sequence.
21. **Not a defect** for a thin sliver to remain outside the partition when the measured overlap and total fill loss remain inside the existing proof allowance. The synthetic fixtures check what happens on both sides of the dust threshold. The regular housing run measures the actual reported omission.

## Tests written

`prometheus/tests/checks_r4_engine.py` runs all checks without an app and accepts optional individual check names. `prometheus/tests/run.py` registers the checks under `# round 4: engine`. Slow cold-cache, tilted STEP, process-lifecycle, rebuild and deferred search checks are full-only in the shared runner. The standalone runner always includes them. Mesh geometry is generated in memory and the STEP cases use existing fixtures.

These times come from two standalone after-fix runs, one execution of each check per run. Each passed twice. Geometry and ways have a 120 s budget per operation, child-worker fault waits are capped at 30 s, and simulated deadlines use a controlled clock. The fresh interpreters had a warm repository faces cache apart from the isolated cache test.

| Check suffix after `engine-r4-` | What it checks | Standalone elapsed s |
| --- | --- | ---: |
| mesh | Invalid geometry refused and duplicate-vertex triangle discarded without losing the closed cube | 0.72–0.73 |
| scale | Pull validation and normalization, plus strict volume and partition on both size extremes | 0.10–0.11 |
| budget | Foreground stationary fallback, decision IDs and exhausted background ceilings | 0.01 |
| late-frames | Both consumers keep the last on-time frame and stop the worker on a late terminal frame | 0.01 |
| cancel | Cancel during final decode cannot publish a result or return the worker to the pool | Under 0.01 |
| worker-pool | Four simultaneous cold warmups respect two idle slots | Under 0.01 |
| faces-cache | Valid disk hit, cold misses, bad archives, old version and distinct geometry with one basename | 2.41–2.52 |
| memo | A memo retains numeric face decisions only for matching face labels | 0.96–1.03 |
| face-distance | Point-to-triangle measurement for a degenerate and an ordinary triangle | Under 0.01 |
| tilted | Three strict STEP passes at the historical tilted failure pulls, with 3, 10 and 2 catches | 2.06–2.34 |
| worker-exit | Four subprocess transport/lifecycle paths, foreground EOF cleanup and a subsequent exact build | 2.24–2.29 |
| grazes | Thin slivers, just-under and just-over dust in a sweep, cavity/core isolation and failed repair | 0.37–0.40 |
| rebuild | Same names and order through replay and a refused step, independent concurrent builds | 2.91–3.03 |
| ways | Zero-budget partial, waits shorter than the build/search, eventual score and one proved way replay per run | 1.86–2.10 |
| facts | Two open directions along a bore axis, a 3 mm wall within 1e-9 mm, 28 hard and sealed zero | Under 0.01 |

## Defects found

The first standalone run on the unchanged engine passed 5 of 13 checks in 12.32 s. The initial budget check used the strict judge, which requires moving halves, on stationary fallback stock. It now checks that stock partitions the block directly. The corrected budget, deadline and cache checks failed 0 of 3 in 2.15 s on the unchanged engine. The worktree cannot write to Git. Each fix will be listed for the coordinator to commit.

Run each reproduction as `python -B prometheus/tests/checks_r4_engine.py <check>`. The baseline is `6cadee6`. Suggested commit boundaries are the rows below.

| Defect and reproduction | Cause and fix | Before and after |
| --- | --- | --- |
| Invalid stock input, `engine-r4-mesh` | `worker.py:220` constructed stock directly from a native solid that might be open, empty, inverted or unrepresentable. `geometry.py:169` checks finiteness, shape, closure and orientation for both the fallback and exact part. Native mesh errors become input errors. | Before, reversed geometry returned 12 triangles and open and empty inputs raised native errors. After, all invalid meshes in the check raise an input error and the repeat-vertex cube passes strict. |
| Remote coordinates round away the part, `engine-r4-mesh` | `worker.py:153` cast world coordinates to float32 without checking the change. The cast now rejects out-of-range coordinates and displacement exceeding the strict judge's 0.1 mm part tolerance. | A 10 mm cube at a 100,000,000 mm offset came back with volume 512.0000002384186 mm³ against 1,000 mm³ expected. A focused run still failed before the precision fix after adding input validation. After, the offset is refused. |
| Pull norm underflow and overflow, `engine-r4-scale` | `geometry.py:20` used an unscaled norm and the stock route in `engine/__init__.py:379` skipped pull validation. Both routes now check the input and unusually large or small directions are rescaled first. | Before, the norm divided by zero at 1e-200. After, the frame matches to 1e-14 and both cube scales pass strict with 1e-6 volume relative tolerance. |
| Process started for an exhausted ceiling, `engine-r4-budget` | `engine/__init__.py:388` launched a process before checking whether the hard ceiling left any wait time. It returns a completed stopped handle when the collector's existing 0.07 s reserve already consumes the ceiling. | Before, the 0 s ceiling tried to take a worker. After, no worker starts for any of the three ceiling examples. |
| Late frames treated as current, `engine-r4-late-frames` | `engine/__init__.py:54,241,296` accepted data from a nonempty queue even with no time left. The reader timestamps complete frames. Both consumers keep only frames received before their deadline. | Before, both receivers accepted late results. After, the two receiver modes agree across eight 10 s simulated deadline cases. |
| Cancel could kill a returned worker, `engine-r4-cancel` | `engine/__init__.py:296` returned the worker to the idle pool before unpickling and committing its result. The terminal result and idle handoff now commit under the cancellation lock. | Before, controlled cancellation during final decode found the worker already in the pool. After, the cancellation stops it and suppresses the result. |
| Faces cache can lose or substitute a part, `engine-r4-faces-cache` | `engine/__init__.py:148` loaded a ZIP by filename without validating provenance and structure. The versioned archive now records the source digest, checks face ranges and owns the underlying file even when NumPy fails opening the ZIP. | Before, empty metadata returned no solids, the foreign archive returned the other part and truncation raised BadZipFile. After, the valid cache hits disk and all five invalid-cache scenarios recover from STEP. The version bump regenerates old disk caches on next use. |
| Numeric face decisions leak across mesh sources, `engine-r4-memo` | `worker.py:1235` keyed decisions on triangle bytes and pull only. The memo key now also identifies the face labels and metadata. | Before, an unlabeled refusal was replayed on the STEP-labeled build. After, unlabeled, labeled and unlabeled requests on one worker refuse, make and refuse the same numbered decision. |
| Collinear triangle reports zero distance, `engine-r4-face-distance` | `chosen.py:108` used the plane projection for a zero-area triangle. Degenerate faces now measure distance to their segments only. | Before, 0 mm against 0.559017 mm from the control point. After, agreement within 1e-12 mm. |
| Foreground EOF leaves a worker running, `engine-r4-worker-exit` | `engine/__init__.py:241` raised before stopping the worker. It now takes the stop and replacement path before surfacing the same early-exit error. | Before, the four real process faults completed, then simulated foreground EOF raised with the worker unstopped. After, all four and foreground cleanup pass. |
| Concurrent warmups leave excess idle workers, `engine-r4-worker-pool` | `engine/__init__.py:122` checked the pool before spawning but inserted without rechecking. It now checks live idle capacity again before retaining the process. | Before, four simultaneous warmups retained all four against the limit of two. After, the pool retains two and the other two stop. |

## For the owner

- The existing full `engine-official-guess` check expects 0.0 mm³ caught over the nine official STEP cases. The unchanged baseline and both changed full engine selections left 204.9 mm³ within the CLI's 8 s build budget. All nine passed strict geometry on all three runs. This reproduces the variable guess result already recorded in `next-build.md`. The test and the interactive budget are unchanged.

## Could not be tested

- The whole quick and full suites require an app server, which this sandbox cannot start. The selected `run.py` commands only chose checks with `needs_app=False`.
- A native hard crash that takes down the operating system, low-memory allocation failures, an interrupted filesystem write below the ZIP layer, and concurrent edits to a STEP source during OCP transfer were not induced. Bad ZIP data and process failures were tested with local fixtures.
- The measured part sizes were two cubes with edge lengths 0.1 and 2,000 mm. This does not establish an accuracy envelope for detailed parts of either size. A caller-supplied mesh can still spend its foreground wait preparing stationary stock, as documented in the existing engine report.
- The unavailable-ways test supplies a missing worker identity. It does not simulate app session deletion, app cache-file loss, or a stale app publication after the user moves on.

## Final runs

Use the configured project Python and `-B`. These commands are from the repository root. The machine was shared. Two point samples from the total processor counter read 34.8% and 69.2% during the regression work. There was no imposed load. The timings below are wall time.

| Command or selection | Result | Limit |
| --- | --- | --- |
| `python -B prometheus/tests/checks_r4_engine.py` on an isolated copy of `6cadee6` with the final check module | **5/15** in 14.85 s, exit 1. All ten checks associated with fixes failed. | Same check budgets as above |
| Same standalone command on the changed engine, twice | **15/15** in 14.41 s and **15/15** in 13.83 s, both exit 0. | Same check budgets as above |
| `checks_engine.official_guess(dict(full=True))` in the isolated baseline | **9/9 strict**, 204.9 mm³ caught vs 0.0 expected, check failed in 37.31 s. | One CLI build per official case, 8 s engine budget, 300 s outer timeout |
| First `run.py full --port 8843 --only <engine checks>` | **21/22** in 163.0 s. The existing official guess check was the only failure, 9/9 strict and 204.9 mm³ caught. The facts check was added after this run started. | Eight existing checks and fourteen new ones, no app |
| Public build/save and strict judge on `prometheus/tests/parts/housing.step` at +Z | Strict pass, 3.765 s build, both half moves checked, 11 caught lumps totaling 4,587.043 mm³, fill difference 0.066800 mm³. Cavity reported 0.0668 mm³ of omitted slivers below 0.005 mm. | One build, ways off, 120 s budget, populated cache |
| `python -B prometheus/tests/graze.py housing --judge` | Strict pass again, 0.218 s read and 3.860 s build. Same fill difference, caught count and volume, and two opening moves. | Regular housing only, +Z, ways off, 120 s budget, populated cache |
| Final selected `run.py quick --port 8843 --only "$engine,$quick"` below | **18/18** in 78.6 s, exit 0. Official and hard checks judge the first three cases of each set per mode. | Eight existing engine checks and ten new quick checks, no app |
| Final selected `run.py full --port 8843 --only "$engine,$quick,$slow"` below | **22/23** in 146.2 s, exit 1. All 15 new checks passed. Official halves 9/9 strict at 15,348.6 mm³ caught, hard halves 12/12 at 23,227.5 mm³ and hard guess 12/12 at 1,000.0 mm³. The only failed check was the pre-existing official guess volume expectation, 9/9 strict at 204.9 mm³ caught vs 0.0 expected. | All official and hard cases, 8 s per CLI build and 300 s case timeout. Eight existing engine checks and fifteen new ones, no app. |

Reproduction from PowerShell in the repository root.

```powershell
$engine = 'engine-official-halves,engine-official-guess,engine-hard-halves,engine-hard-guess,engine-wall-sliders,engine-cavity-step,engine-names,engine-ways-deferred'
$quick = 'engine-r4-mesh,engine-r4-scale,engine-r4-budget,engine-r4-late-frames,engine-r4-cancel,engine-r4-worker-pool,engine-r4-memo,engine-r4-face-distance,engine-r4-grazes,engine-r4-facts'
$slow = 'engine-r4-faces-cache,engine-r4-tilted,engine-r4-worker-exit,engine-r4-rebuild,engine-r4-ways'
python -B prometheus/tests/run.py quick --port 8843 --only "$engine,$quick"
python -B prometheus/tests/run.py full --port 8843 --only "$engine,$quick,$slow"
```
