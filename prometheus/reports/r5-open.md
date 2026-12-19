# Round 5, job `open`: a faster first answer from `open_file`

Branch `build/r5-open`, cut from `build/r4` at 723ae0e (beta v1.3). Ports 8889 to 8892. Every number below comes from
a run made in this job on this shared machine, with the load beside it.

## The plan, and the design chosen

The brief offered three routes: read the STEP once and share the triangles, answer from the quick mold's own reader
(`stepmesh.py`) while the exact read finishes in the background, or a better way that can be proved. Measured first
(in-process, idle machine, `profile_read.py` in this job's scratch folder, one run):

| file | `cad.solids_in` | `cad.names` | mesh at 0.02 mm | faces | stock fallback | `stepmesh` | draft (`from_triangles`) |
|---|---:|---:|---:|---:|---:|---:|---:|
| housing | 0.74 | 0.54 | 0.29 | 0.09 | 0.13 | 0.37 | 0.54 |
| housing-big | 1.02 | 1.02 | 0.66 | 0.15 | 0.24 | 0.76 | 0.88 |
| housing-drafted | 0.49 | 0.60 | 0.62 | 0.11 | 0.26 | fails (spline edge) | 1.51 |
| skew-sliders | 0.07 | 0.09 | 0.05 | 0.02 | 0.03 | fails (ellipse edge) | 0.19 |
| demo assembly (9 solids) | 0.33 | 0.42 | 0.23 | 0.07 | 0.13 | fails (9 solids) | 0.04 (first part) |

What that says:

1. **The triangles are already shared**: the draft is made from the exact read's triangles (`from_triangles`), so
   the first route is done. The read itself is the cost: it parses the STEP file **twice**, once for the solids
   (`cad.solids_in`) and once more for the names (`cad.names`, an XCAF reader).
2. **`stepmesh` reads 2 of the 5 files** (not the drafted housing, the box or any assembly), so answering from it
   would leave the slowest file (the drafted housing) as slow as today.
3. **OpenCASCADE holds Python's lock while it reads**: a pure-Python loop took 1.01 s instead of 0.14 s while the
   housing was read in another thread (`gil.py`, scratch). So an exact read in a background thread stalls the
   draft beside it; the stepmesh route would need a second reader process.
4. **One XCAF parse gives everything the two parses give**: the same solids in the same order, the same names, and
   bit-identical triangles at 0.02 mm on all five files, in 0.41 / 0.78 / 0.51 / 0.08 / 0.23 s against
   0.99 / 1.72 / 1.20 / 0.13 / 0.47 s for the two parses (`xcaf.py`, scratch, one run, idle).
5. **The stock fallback** (two boxes of stock per solid, made with manifold in `engine.read`) is never used on the
   app's own builds (they pass `ceiling`, and `Running` never makes the stock); only the ways search (`build`
   without a ceiling) and the judge use it.

So the design: keep the draft exactly as today (from the exact triangles), and shorten the path to it.

- (a) `engine.read` parses the STEP once (`cad.read`: the XCAF reader gives the solids and their names).
- (b) The app asks `engine.read(path, later=True)`; once open_file's answer is sent, `engine.finish` makes the stock
  fallback on a thread; a build without a ceiling makes it itself if it is not in yet, as it already did for
  triangles it had not read.
- (c) The faces cache file is written by the same `finish`, after the answer.
- (d) OpenCASCADE is imported with the engine when the app starts, so the first open does not pay for it.

Why not the stepmesh route, in one line each: it reads 2 of 5 files; inside the app process it would share Python's
lock with the draft; a draft from its triangles is not today's draft (another tessellation), so the card, the lump
numbers and the pictures could change; and the names in the first answer still need an OpenCASCADE parse.

What the brief's ordering check means here: the parts of the exact read that a tool or the window reads (the solids,
their names and order, the 0.02 mm triangles, the faces) are complete before `open_file` answers, as today; no tool
ever sees a half-read part, so none has to wait. What now finishes after the answer is the rest of `engine.read`: the
faces cache file and the stock fallback. The check asserts that order from the app's own log.

## Read

| file | lines | what it does |
|---|---:|---|
| `prometheus/app.py` | 3,111 | the tool server; `open_file` (1480 on), `open_session`, the drafts, `Engine` (imports the engine off the main thread), the HTTP handler |
| `prometheus/engine/__init__.py` | 520 | `read` (the faces cache, the OCP read, labels, stock), `build`, `Running`, `ways`, `save` |
| `prometheus/engine/cad.py` | 199 | `solids_in`, `triangles`, `faces`, `names` (the XCAF reader) |
| `prometheus/engine/quick/mold.py`, `stepmesh.py` | 856, 301 | the quick mold: `from_triangles` (what the app calls), `quick` and its own readers |
| `prometheus/tests/draft_times.py`, `harness.py`, `run.py` | 89, 286, 194 | round 3's timing script (its parts are under `incoming/`, absent here), the self-check |

## Failure modes listed

1. One parse finds other solids, another order or other names than two parses. Tested: `r5-open-one-parse`
   (five files in quick, every STEP file of the repository in full), triangles compared bit for bit.
2. The XCAF route fails on some file where the plain reader works. Handled: `cad.read` then does the two parses as
   before; tested by making `_document` raise in `r5-open-one-parse` (the demo then opens with 9 unnamed solids,
   which is what `names()` gives when its XCAF read fails).
3. A tool uses the part before it is read (set_pull, faces, clicked, the window's mesh, the replay). Not possible
   in this design: those read the solids, triangles and faces, which are complete before the answer. Tested for
   set_pull straight after open_file in `r5-open-answer-first`; the replay by `app-restart-replay` (quick).
4. A build without a ceiling (the ways search, the judge) finds no stock. `engine.build` already made the stock
   itself when it was missing (`fallback(tri, pull, [])`, the same function); the judge reads with `later=False`, so
   for it nothing changed. Not separately tested beyond the full run's judge and ways checks.
5. The faces cache file is not written, or written wrong, when it is written later. Tested: `r5-open-one-parse`
   (finish writes it; read back equal) and `r5-open-answer-first` (the file exists after the app's finish line).
6. The finish runs before the answer is sent (and slows it). Tested: the order of the log lines; by construction
   the finish thread starts in the HTTP handler after `send`.
7. open_file refused after the read (wrong number of names): the finish still runs after the refusal is sent.
   Not tested.
8. The same file opened twice quickly: two finishes; the second finds nothing left to do (`_unsaved` popped, the
   stock made, under one lock). Not tested beyond the second open in `r5-open-answer-first`.
9. The app is stopped between the answer and the finish: no cache file; the next start reads the STEP again.
   Not a defect.
10. Open CASCADE loaded at start-up costs memory and start-up CPU for an app that opens only cached files. Measured
    (engine import time below); a choice for the owner.

## Tests written

`prometheus/tests/checks_r5_open.py`, wired into `run.py` under `# round 5: open`, both in quick and full:

- **`r5-open-one-parse`** (no app; 6 to 8 s in quick): on five files (the box, the ring, the 45-degree lid, the
  9-part demo, the housing) `cad.read` gives the same number of solids, the same names and bit-identical 0.02 mm
  triangles per solid as `solids_in` + `names`; in full, on every STEP file under `examples/`, `prometheus/` and
  `swarm/`. With the XCAF route made to fail, `cad.read` gives the two parses' solids (unnamed, as `names()` gives
  then). `engine.read(later=True)` on a copy of the box with new bytes writes no cache file and makes no stock;
  `engine.finish` makes both; the cache file read back equals the read that wrote it.
- **`r5-open-answer-first`** (the app; about 10 s): open_file of a copy of the box with new bytes (so the faces
  cache cannot answer), then at once set_pull +Z. The answer starts "Opened", carries the draft (status `draft`,
  lumps) and the card; the parts' names and solid numbers equal what the two-parse read and `part_names` give; the
  log holds the one pull only. In the app's own log the `open_file` line comes before "exact read of ... finished
  after the answer" (order, not time), and then the faces cache file exists. The window's part mesh
  (`bodies/*-0.stl`) is bit for bit the two-parse read's triangles (as float32). The halves of that set_pull (caught
  count and mm3, each piece's name and mesh volume, each lump's volume) equal those of the same pull after the file
  is opened again. The 9-part demo opens with the two-parse read's names, solid numbers and order.

## Measured

Command, per tree: `python -B prometheus\tests\open_times.py --port 8889 --runs 1 <file>`, run for "before" in an
export of 723ae0e (`git archive 723ae0e prometheus examples swarm`, with this job's `open_times.py` copied in) and for
"after" in this worktree at b44cc50, **interleaved**: for each of 3 runs and each file, before then after, so both see
the same load. 19 December, 00:10 to 00:45; the full self-check ran on port 8890 during part of it. Load is
`Win32_Processor LoadPercentage` sampled just before each open (it swings 0 to 100 within seconds on this machine).

What the three kinds mean, exactly:
- **cold**: a fresh app process (`harness.App`, new `--home`), its engine imported first (the call waits for the
  app's log line "engine ... imported"), and this STEP file's faces cache file deleted first. After the open the
  script waits for the app to write the faces cache file (after the answer, since this job) before stopping it.
- **cache-warm**: another fresh app process, engine imported, the faces cache file there.
- **warm**: the same process as cache-warm, the same file opened a second time (the engine's memory cache).

`open_file` over HTTP, seconds, runs 1, 2, 3 (median); "read in" is the answer's own figure (the read, before the
draft wait); `draft_s` is the draft wait after it.

| file | kind | before: `open_file` | after: `open_file` | before: read in | after: read in | load % before / after |
|---|---|---|---|---|---|---|
| housing | cold | 4.92, 4.44, 4.82 (**4.82**) | 4.23, 2.86, 2.68 (**2.86**) | 4.06, 3.64, 3.95 (3.95) | 2.06, 2.02, 1.86 (2.02) | 8 45 42 / 0 49 51 |
| housing | cache-warm | 3.14, 2.63, 2.86 (**2.86**) | 2.48, 1.73, 1.59 (**1.73**) | 2.29, 1.87, 2.08 (2.08) | 0.95, 0.80, 0.75 (0.80) | 2 28 2 / 65 2 53 |
| housing | warm | 0.79, 0.78, 0.83 (0.79) | 0.92, 0.80, 0.86 (0.86) | 0.01 | 0.01 | 40 40 7 / 73 34 10 |
| housing-big | cold | 9.03, 6.42, 7.93 (**7.93**) | 5.25, 4.57, 5.58 (**5.25**) | 7.80, 5.45, 6.59 (6.59) | 3.88, 3.41, 4.29 (3.88) | 29 14 25 / 5 51 22 |
| housing-big | cache-warm | 4.13, 2.90, 4.67 (**4.13**) | 2.52, 1.79, 3.09 (**2.52**) | 2.90, 2.04, 3.31 (2.90) | 1.36, 0.94, 1.60 (1.36) | 1 18 45 / 37 20 9 |
| housing-big | warm | 1.42, 1.08, 1.18 (1.18) | 1.27, 1.44, 1.45 (1.44) | 0.02 | 0.02 | 31 27 19 / 2 12 22 |
| housing-drafted | cold | 7.46, 6.35, 6.64 (**6.64**) | 5.09, 4.25, 4.71 (**4.71**) | 5.87, 4.83, 5.09 (5.09) | 3.11, 2.68, 2.78 (2.78) | 55 4 17 / 15 10 17 |
| housing-drafted | cache-warm | 4.49, 3.77, 4.31 (**4.31**) | 2.84, 2.97, 2.91 (**2.91**) | 2.54, 2.26, 2.49 (2.49) | 1.03, 1.00, 0.95 (1.00) | 2 16 11 / 88 43 19 |
| housing-drafted | warm | 2.01, 1.58, 1.78 (1.78) | 1.82, 1.94, 2.06 (1.94) | 0.02 | 0.02 | 30 0 2 / 7 7 35 |
| skew-sliders (small) | cold | 171.25, 1.73, 2.11 (**2.11**) | 0.89, 0.68, 0.71 (**0.71**) | 161.76, 1.41, 1.80 (1.80) | 0.44, 0.34, 0.34 (0.34) | 100 4 8 / 100 9 3 |
| skew-sliders | cache-warm | 4.61, 1.72, 1.82 (**1.82**) | 0.42, 0.42, 0.41 (**0.42**) | 3.02, 1.47, 1.57 (1.57) | 0.17, 0.16, 0.16 (0.16) | 100 1 73 / 100 28 21 |
| skew-sliders | warm | 5.69, 0.23, 0.23 (0.23) | 0.25, 0.22, 0.25 (0.25) | 0.01 | 0.01 | 100 13 26 / 97 0 0 |
| demo assembly (9 parts) | cold | 5.60, 5.23, 5.33 (**5.33**) | 3.47, 3.49, 3.49 (**3.49**) | 3.49, 3.08, 3.17 (3.17) | 1.32, 1.33, 1.36 (1.33) | 68 2 3 / 63 17 20 |
| demo assembly | cache-warm | 3.65, 4.16, 4.03 (**4.03**) | 2.56, 2.62, 2.54 (**2.56**) | 1.58, 2.10, 1.94 (1.94) | 0.51, 0.51, 0.45 (0.51) | 17 21 36 / 36 40 2 |
| demo assembly | warm | 2.08, 2.11, 2.13 (2.11) | 2.13, 2.15, 2.12 (2.13) | 0.03 | 0.03 | 1 6 4 / 25 79 0 |

The draft wait is unchanged (the same draft from the same triangles): housing 0.76 / 0.76 s median before / after
cold, the big housing 1.14 / 1.21, the drafted housing 1.45 / 1.85, the box 0.24 / 0.27, the demo 2.06 / 2.06 (it
waits the whole 2 s and names 4 or 5 of its 9 drafts as coming, before and after). Warm opens do the same work in both
trees (a memory hit, then the draft); their small differences are the draft's time under load, not a change.

**The same answer, before and after**, in all 9 opens of each file in each tree: the same parts with the same names,
solid numbers and order (the demo's nine: Lid:1, Spout:1, SkewBody:1, HookRing:1, LipCup:1, GroovePost:1,
MountBlock:1, SnapHook:1, RibPlate:1, solids 0 to 8), the same draft pull and lump count (housing 11, big 11,
drafted 14, box 2), the card, no errors. In all 15 cold opens after, the app wrote the faces cache file after its
answer (`cache_written` true).

**Where the time went, and what moved to start-up.** The app's engine import (its log line, before the first open)
went from a median 1.20 s (0.85 to 1.78, 30 starts) to 2.39 s (1.90 to 5.54, 29 starts, and one of 95.44 s during a
machine stall), because Open CASCADE (`engine.cad`) and `engine.worker` now load there instead of inside the first
`open_file` (the cache-warm "read in" before, about 2 s for an `np.load`, was mostly importing `engine.worker` for
the stock). So from the app's start to the first answer, when the open comes at once, the gain is smaller (medians,
import plus `open_file`): cold housing 6.03 to 5.08 s, big 9.13 to 7.51, drafted 7.88 to 7.26, box 3.27 to 3.22,
demo 6.56 to 5.89; cache-warm about equal (3.91 / 3.99, 5.13 / 4.89, 5.34 / 5.22, 3.01 / 2.97, 5.22 / 5.26). When the
engine is already imported, as when an agent opens a file after the window has started, the table above holds.

**Outliers kept in the table**: the box's first "before" cold open took 171.25 s and the 95.44 s import "after" were
whole-machine stalls (load 100; the same happened in an earlier baseline attempt, 123.94 s on a cache-warm housing
"before", and once an app that did not listen within 40 s). An earlier baseline run on the base alone (runs 1 and 2,
not interleaved, stopped by such a stall) gave cold housing 4.27 / 4.64 s, big 5.60 / 6.28, drafted 4.69 / 5.51.

**The brief's numbers (3.5 / 4.1 / 5.8 s)**: on this evening's machine the same opens took 4.82 / 7.93 / 6.64 s
cold before (median) and 2.86 / 5.25 / 4.71 s after.

## Defects found

None: this is a speed job. Found on the way, not changed: round 3's `prometheus/tests/draft_times.py` names its
three housings under `incoming/parts/`, which this checkout does not have, so it cannot run as committed; the new
`prometheus/tests/open_times.py` names the parts where they are now.

## For the owner

- **Open CASCADE now loads when the app starts** (with the engine, on its background thread), so the first open of
  a new file does not pay for it. The cost is at start-up and in memory even if every file opened is already in the
  faces cache. The engine's import time before and after is under "Measured". If you prefer the old way (Open
  CASCADE only when a new file is read), it is one line in `Engine._load`.
- **What the first answer still waits for**: the one STEP parse, the 0.02 mm triangles and faces, then the draft
  (up to 2 s). Going faster than that means a draft from other triangles than the exact engine's (the quick mold's
  own reader, which reads 2 of the 5 files measured), so a draft that can differ from today's. Not done; your call.

## Could not be tested

- An unloaded machine: about a dozen agents share it; every number has its load beside it.
- A file on which the XCAF reader fails where the plain reader works: none in the repository (all 71 agree, in
  full), so the fallback was tested by making the XCAF route fail on purpose.
- That the new checks fail on the base commit: not run (the coordinator's stop came first). By construction they
  cannot pass there (`cad.read`, `engine.finish` and the app's "exact read ... finished after the answer" line do not
  exist at 723ae0e), but that was not shown by a run.
- The window itself (no native build or window test run in this job; nothing in `prometheus/native/` changed, and the
  window's part mesh, `bodies/*.stl`, is checked bit for bit against the old read by `r5-open-answer-first`).

## Final runs

- `python -B prometheus\tests\run.py full --port 8890` at b44cc50 (the code is the same at the tip; later commits
  are the report): **80 of 81 in 483.9 s**, the machine shared and my interleaved timing run on 8889 going at the
  same time. `r5-open-one-parse` passed on all 71 STEP files (83 solids) in 58.2 s; `r5-open-answer-first` in 9.7 s.
  The one failure, `engine-official-guess` ("9 cases pass strict but caught 204.9 mm3, engine.md says 0.0"), is the
  intermittent one round 3 listed (`next-build.md`, failure 2). Rerun alone, `run.py full --port 8891 --only
  engine-official-guess`, twice on each tree, alternating: base 723ae0e FAIL (204.9) then PASS (0.0); this branch FAIL
  (204.9) then PASS (0.0). Not caused by this job.
- `python -B prometheus\tests\run.py quick --port 8889`: started before the coordinator's stop; **39 checks had
  passed and none failed** when this report was written (the run was not waited for; the coordinator runs quick and
  full on the merge).
- Earlier, `run.py quick --port 8890 --only r5-open-one-parse,r5-open-answer-first`: 2 of 2 (6.0 s and 10.2 s), and
  `--only r5-open-one-parse` again after the fallback test was added: pass, 8.1 s.

## Done and not done

Done: the one-parse read (`engine/cad.py` `read`, `_document`, `_names_in`), `engine.read(later=True)` and
`engine.finish`, the app starting the finish after `open_file`'s answer is sent (`Tools.then`, `Tools.answered`,
`finish_read`, the handler), Open CASCADE and `engine.worker` imported at start-up, the two checks, `open_times.py`,
the measurements. Not done: the run of the new checks on the base commit; waiting for the whole final quick run.
Safe to merge as far as checked: no tool can see a half-read part, because everything a tool or the window reads is
complete before the answer, as before; only the stock and the cache file come after it.
