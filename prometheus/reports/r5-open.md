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

## Final runs
