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
- (b) The app asks `engine.read(..., stock=False)` and makes the stock fallback after the answer, on a thread;
  a build without a ceiling makes it itself if it is not in yet, as it already did for triangles it had not read.
- (c) The faces cache file is written after the answer too, on the same thread.
- (d) OpenCASCADE is imported with the engine when the app starts, so the first open does not pay for it.

(written first; sections below are kept current as the work goes)

## Read

## Failure modes listed

## Tests written

## Measured

## Defects found

## For the owner

## Could not be tested

## Final runs
