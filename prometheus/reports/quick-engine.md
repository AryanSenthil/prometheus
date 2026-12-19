# Job `quick-engine`: the quick mold as an engine module

Status, 18 December 2026, evening: built and judged; final numbers below. The algorithm is **Codex Sol's** quick-mold
prototype (`quickmold.py` and `stepmesh.py`), the winner of the head-to-head judged earlier the same day. This job
moved it into `prometheus/engine/quick/` without changing anything the judge measures, and added what the app
needs beside it (CONTRACT.md section 1).

Every number here comes from a run made in this job, on this machine, while seven other builders were working on
it. Timings are therefore slower than the coordinator's quiet-machine figures for the same code; where speed is
compared, Sol's prototype was run alternately with the module under the same load.

## What is where

| file | what |
|---|---|
| `prometheus/engine/quick/__init__.py` | exports `quick`, `from_triangles`, `write_meshes`, `card`, `pictures` |
| `prometheus/engine/quick/mold.py` | Sol's `quickmold.py`: the reader, the packed-column grid, the ranking, the lumps, the names, the moves; plus `from_triangles`, the part description and the lump numbering |
| `prometheus/engine/quick/stepmesh.py` | Sol's fast STEP reader for planes, cylinders and spheres, unchanged |
| `prometheus/engine/quick/meshes.py` | `write_meshes`: one closed binary STL per lump |
| `prometheus/engine/quick/card.py` | `card`: the part card |
| `prometheus/engine/quick/pictures.py` | Codex Sol's pictures module from `build/pictures` (3e5b7b3), copied unchanged |
| `prometheus/tests/checks_quick.py` | five checks, wired into `run.py` (quick and full) |
| `prometheus/tests/checks_quick_pictures.py`, `tests/fixtures/pictures-housing.npz` | the pictures check and its fixture, unchanged |
| `prometheus/tests/parts/quick/` | the three housings, the 21 tilted copies with `cases.json` (8.9 MB, synthetic), and `exact.json`, the exact engine's lumps for the 70 judged cases |

## The interface, beyond BUILD.md's shape

`quick` and `from_triangles` return exactly BUILD.md's dictionary, plus keys the app and the card use:

- each lump: `n` (its balloon number, from 1 in list order; lumps come biggest first), `name` (short kind and
  number, unique: `snap ledge 4`, `side hole 2`, `undercut 3` when unnamed), `size_mm` (extent across, across and
  along the pull), `box` (centre and half sizes along the grid's axes);
- the result: `grid_mm` (the fine grid's cell), `frame` (the grid's axes, rows), `part` (size, volume, how much of
  its box it fills, flat and round shares of the area, main axes, round holes and bosses counted), `named` (were
  faces known), `cells_key` (where `write_meshes` finds the lump cells in this process).

Everything is plain JSON (checked: `json.dumps` of the housing's result).

## What works

**The judge, unchanged, against the module.** The judge (`judge_quick.py`, byte-identical to the coordinator's
`.swarm\quickmold\bench\judge_quick.py`) was run from the worktree root against a one-line shim
(`from prometheus.engine.quick import quick`, in a file named `quickmold.py`), full mode, with the coordinator's
bench parts (byte-identical to the ones committed here). It took 84 s.

| | Sol's prototype (sol-judge-report.json) | this module |
|---|---|---|
| engineer's pull first, upright / tilted | 21/22, 21/22 | 21/22, 21/22 |
| engineer's pull in top 3, upright / tilted | 22/22, 22/22 | 22/22, 22/22 |
| caught volume within 30 % | 65/67 | 65/67 |
| caught count within one | 67/67 | 67/67 |
| big lumps found | 125/138 | 125/138 |
| proposals the exact engine accepted | 112/112 | 112/112 |
| crashes | 0 | 0 |
| exact engine could not build | window-housing-tilted, louvre-panel-tilted, skew-turned-tilted | the same three |

Row by row, all 114 pull and caught rows (rank, top 1, top 3, volume, count, big lumps found, quick lump count and
volume) and all 112 action rows (case, kind, freed share) are identical to Sol's report.

**Same output as Sol's code, part by part.** A scratch comparison ran Sol's `quickmold.quick` and the module on
every test part (3 housings, 21 tilted), pull free and pull given: pull, ranked pulls, and every lump's point,
volume, feature words, action and decision were identical in 47 of 48 runs. The one difference (drafted housing,
pull free, first call) is the budget clock: that part reads through OpenCASCADE in about 2 s, so the 2 s budget
is spent before the side moves are scanned and the number of directions tried depends on timing. With a 30 s
budget, or warm, the two are identical there too.

**Regression checks in `run.py`** (all five in `quick` and `full`; 17.9 s together in quick mode):

| check | what it holds |
|---|---|
| `quick-pull` | the judge's pull test on its 44 engineer cases: top 3 on 44, first on 42 (floors: Sol's 44 and 42) |
| `quick-caught` | the judge's caught test on its 67 buildable cases against `exact.json`: volume 65, count 67, big lumps 125 of 138 (floors: Sol's). In `full` the exact engine rebuilds all 70 first and the check fails if `exact.json` no longer matches it |
| `quick-cold` | housing in a fresh process, import plus draft, best of two, under 2.0 s (what `open_file` waits) |
| `quick-meshes-card` | the housing's result has every contract field and is JSON; 11 STLs, each closed, each enclosing its lump's `mm3` to 0.5 %; the card is at most 40 lines, numbers every lump, names the snap ledges, side holes, window and slot, and ends with the draft line. In `full` also: `from_triangles` on `engine.read`'s triangles gives the same pull and lump names |
| `quick-pictures` | the pictures check on the housing fixture, from the new home |

`exact.json` was written by `python -B prometheus/tests/checks_quick.py --reference` (70 exact builds, 5.7 s in six
processes) and agrees with the judge's own exact totals on all 70 cases (lump count, and volume within 0.5 mm3).

**`write_meshes`.** Merged voxel boxes: each lump's cells become one surface (every cell face with no lump cell
beside it, two triangles, outward), so each STL is closed and encloses exactly the lump's `mm3` (checked by
`quick-meshes-card`: closed, volume within 0.00 %). Housing: 11 files, 29,208 triangles, 1.4 MB in all, the largest
252 KB, written in 0.06 s. Big housing: 11 files, 656 KB. When the cells are not in this process (a result that
went through JSON), it writes each lump's box instead and says so in `mesh_kind: "box"`.

**`pictures.draw`** runs from its new home: `python -B -m prometheus.tests.checks_quick_pictures` from the worktree
root passes (11 balloons in each of the four views, no overlaps, 1.06 s to draw).

## Still being measured

- Cold times, five fresh processes, median and worst, Sol and the module alternately, after the last speed-ups.
- `from_triangles` against `quick` on the path, cold.
- The judge on the `from_triangles` path (the app's own triangles), proposals included.
- `run.py quick --port 8792`, all checks.

## What does not

Not known yet beyond the limits under "Not checked".

## Not checked

- Customer parts, B-spline parts: none exist on this machine.
- The window, `open_file`, `look` and `try`: other jobs.
