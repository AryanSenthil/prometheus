# Job `parts`: five more synthetic part families, at the tester's scale

Started by Codex Sol (a plan only; its run stopped when its credits ran out), done by a Claude agent on
18 December 2026. No app or engine code was touched, so `run.py quick` was not run (this job has no port).

## What there is

- `prometheus/tests/parts/make/`: `shapes.py` (OCP helpers, self-contained), one generator per family
  (`make_front_shell.py`, `make_connector_insert.py`, `make_flip_cap.py`, `make_pump_housing.py`, `make_tray.py`),
  `make_all.py` (makes them and writes `cases.json`), `measure.py` (quick mold and exact engine).
- `prometheus/tests/parts/families/`: the five STEP files (0.28 to 1.62 MB each) and `cases.json`: per part the
  engineer's pull, every undercut built in (where, caught on which pull, the expected tool and its direction),
  the expected lump count, and the triangle count as the app reads the file.
- `prometheus/reports/parts-measured.json`: every number below, per lump.

Remake: `python -B prometheus/tests/parts/make/make_all.py` (about 20 s for all five on this machine). Each STEP file is
written, read back, and checked to be one valid solid of the same volume (within 0.1 %). Every case below was
checked that way.

## The parts

Triangles are counted with the app's reader (`engine.cad.triangles`, 0.02 mm, 0.2 rad), which is what `open_file` meshes.

| part | triangles | engineer's pull | built-in undercuts, expected tooling |
|---|---|---|---|
| front-shell, 150 x 74 x 18, 1.8 wall | 41,028 (tester's shell: 38,224) | +Z | 4 snap hooks, barbs inward above the rim (lifters, inward); 2 button holes in the +Y wall (one +Y slider); USB-C slot in the -X wall (-X slider). Lens window and seat, 121-hole grille, 6 bosses, rim tongue pull straight. Expect 7 or 8 lumps |
| connector-insert, 70 x 14 x 12, 2 x 25 seats at 2.54 mm | 75,948 (tester's insert: 75,136) | +Z | 50 lance windows, one per seat, from the nearest long wall; the window's top is the retention ledge. Comb slider -Y (row y 3.5), comb slider +Y (row y 10.5). Expect 50 lumps |
| flip-cap, 30 mm cap, lid molded open | 5,680 | +Z (axis Z) | thread as 3 closed rings (not a helix): 3 annular lumps, collapsible/unscrewing core or strip; lid snap bead 0.5 mm: 1 annular lump, stripped. No straight move frees any of them. Expect 4 lumps |
| pump-housing, 90 x 70 x 40 on a flange | 6,944 | +Z | inlet port -Y (slider), outlet port +Y (slider), relief bore 55 mm deep from +X (slider). The relief bore breaks 1 mm into the outlet bore (not planned; found by the quick mold, kept because real relief passages do that), so expect 2 connected regions, freed by 3 sliders |
| tray, 200 x 140 x 32, 1.4 wall | 2,868 | +Z | none: walls, 5 ribs and rim all drafted 1 degree toward +Z. The control: anything caught is a false alarm |

Not built: a real helical thread (rings stand in for it), and nothing at the tester's triangle count for the
cap, pump and tray (the brief gave no count for those).

A wart, not an undercut: the pump's four flange holes nick the body sides by 0.5 mm (small blind notches that open
downward). Fixing it would have meant a second exact build of that part, so it stays and is written in the
generator and `cases.json`.

## Quick mold (Codex Sol's prototype, `incoming/sol/quickmold.py`, budget 2 s)

`python -B prometheus/tests/parts/make/measure.py quick`: one fresh process per part, cold, one run each, nothing
else of this job running alongside (other jobs were loading the machine). The quick mold meshes the part itself,
more coarsely than the app (its own triangle count is in the JSON: 19,120 for the shell, 28,340 for the insert).

| part | quick pull (rank of engineer's) | lumps (expected) | what they are | cold s (read) |
|---|---|---|---|---|
| front-shell | +Z (1) | 7 (7 to 8) | exactly the 7 built in, each with the right tool and direction: 4 lifters inward, -X slider, +Y sliders. Hook volumes 81 to 176 mm3 against 148 designed (the 1.1 mm gap is under 2 grid cells) | 3.15 (2.74) |
| connector-insert | +Z (1) | 51 (50) | the 50 windows plus a 0.58 mm3 sliver at seat x 9.0. Only 3 of 50 got a way out (2 sliders and 1 lifter, -Y); 47 got "none", and many are named "in the +X wall" (they are in the -Y and +Y walls) | 4.62 (3.64) |
| flip-cap | +Z (1) | 49 (4) | the 3 thread annuli, right (153, 160 and 360 mm3, action none); the bead annulus came apart into 46 pieces (104.6 mm3 in all, about 100 designed; 24 lifters, 22 none) | 2.93 (2.45) |
| pump-housing | +Z (1) | 2 (2 to 3) | inlet, -Y slider, right; outlet joined with the relief bore, one 6,301 mm3 lump, no way out proposed | 2.75 (2.38) |
| tray | +Z (1) | 0 (0) | nothing caught: no false alarm on 1.4 mm walls with 1 degree draft | 1.75 |

On the insert, a second run with a 10 s budget (inline Python calling `quick(..., budget=10.0)`, one run, with
the exact builds running at the same time) gave a way out toward the correct side for all 50 windows (32 sliders,
18 lifters). So the 47 "none" at 2 s come from the budget: the read alone took 3.6 s. They are not wrong answers.
Every part was over the 2 s budget cold on this loaded machine (1.75 to 4.62 s), mostly reading.

## Exact engine (one build per part, engineer's pull, 120 s budget)

`python -B prometheus/tests/parts/make/measure.py exact`: one process, the parts one after another, one build each,
`ways=False`. No build reached the budget. The machine was loaded by other jobs; a quick-mold run of mine overlapped
the last builds.

| part | read s | build s | lumps | built-in undercuts found | anything else |
|---|---|---|---|---|---|
| front-shell | 5.40 | 12.74 | 8 | all 7: hooks 4 x 147.8 mm3, USB 53.6, buttons 2 x 35.3 | the whole top half, 1,929,325 mm3: "Move 1 bites part by 0.0250 mm" |
| connector-insert | 3.37 | 6.77 | 50 | all 50, 6.55 mm3 each | nothing |
| flip-cap | 0.78 | 0.78 | 4 | 3 thread annuli (165, 165, 371 mm3), the bead as one lump (104.7) | nothing |
| pump-housing | 0.45 | 3.99 | 3 | inlet 3,596 mm3; outlet with relief 6,333 | the whole top half, 1,339,652 mm3: "Move 1 bites part by 1.0000 mm" |
| tray | 0.31 | 0.32 | 0 | (none built) | nothing |

The two whole-half lumps are the finding worth a look, because they show the tester's symptom (the whole block
red) without the budget running out. What was checked: every downward-facing triangle on both parts, as the app
meshes them. On the shell, apart from the expected faces (barbs, holes, bottom fillets), the only ones are near-vertical
facets (normal z between -0.0001 and -0.0012) on the gusseted bosses round x 95. That fits a meshing effect about
the size of the 0.02 mm tolerance biting by 0.025 mm, but it is not proved. On the pump the only 1 mm dimension in
the geometry is the 1 mm overlap of the relief and outlet bores. Not checked: which faces the engine found biting,
and whether either goes away with a fix. That is engine work, outside this job.

## Not done

- No helical thread; no triangle-count target for the cap, pump and tray.
- The quick mold ran once per part, cold; no warm runs and no repeat runs, so there is no spread on the times.
- Exact builds used the engineer's pull only, without the decisions (sliders, lifters) the engineer would add, so it
  is unchecked whether the proposed tools free the lumps in the exact engine.
- The two whole-half bites are not diagnosed.
