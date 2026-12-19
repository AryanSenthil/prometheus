# Job `mesh`: a watertight surface for each draft lump from its voxel cells

Started by Codex Sol (the plan only; its run stopped when its credits ran out), done by a Claude agent on
18 December 2026, 18:35 to about 19:10. Branch `build/mesh`. No ports were used.

## What there is

| file | what |
|---|---|
| `prometheus/engine/quick/lumpmesh.py` | the surfaces, the STL writer and reader, the check, and the contract's `write_meshes` |
| `prometheus/tests/lumpmesh_check.py` | the check on hand-made cells, the three housings and the tilted parts |

`lumpmesh.py` imports only numpy and the standard library. It does not change the quick mold: the cells come from
quick-engine's store (`mold.CELLS[result['cells_key']]`) or from the grid's own module's `_components`
(Sol's `quickmold.py`). `Grid`, `_components` and `_component_anchor` are used as they are.

- `surface(cells, pitch, frame, origin, center=0) -> (n, 3, 3)`: one lump in part coordinates (mm). A cell
  `i` is the cube of side `pitch` round `(i * pitch + origin) @ frame.T + center`, where `Grid.points` puts it
  plus the part centre. `surface_indexed` gives the same as vertices and indices; `surface_info` gives cells,
  cells added and rectangles.
- `lump_surfaces(result, grid=None, center=None)`: every lump of a `quick()` result in `result['lumps']`
  order, from the kept cells, or from the `Grid` the result was measured on (the part centre is then worked out
  from the lumps' `at`). Raises `ValueError` when the lump count or a lump's `mm3` does not match its cells.
- `write_meshes(result, folder, prefix='draft')`: the contract's function, a drop-in for quick-engine's
  `meshes.write_meshes`, with the same names (`draft-<n>.stl`), the same `mesh_kind` (`voxels`, or `box`
  when the cells are not kept in this process) and the same box fallback.
- `write_stl`, `read_stl`, `check(triangles)`: watertight, oriented, pinched vertices, zero-area triangles,
  volume. Corners are welded where their float32 coordinates are equal, as an STL reader (and the window's
  `mesh_prs.cpp`) welds them.

How a surface is made: (1) a repair fills an empty cell wherever two lump cells meet only along an edge
(chessboard square: an edge of four triangles) or only at a corner (a pinched point), and the same for two empty
cells inside the lump, until none is left; (2) every exposed cell face, merged into rectangles (runs along one
axis, then equal runs on neighbouring rows stacked); (3) each rectangle edge split at every surface corner lying
on it, so there are no T-junctions; (4) two triangles per plain rectangle, a fan from the centre when an edge was
split. The grid's frame is right-handed (`_frame`), so the triangles still face out in part coordinates.

## To use it at the merge

In quick-engine's `prometheus/engine/quick/__init__.py`, replace `from .meshes import write_meshes` with
`from .lumpmesh import write_meshes`. Nothing else changes. Checked in a copy of this branch with quick-engine's
`prometheus/engine/quick/` and `prometheus/tests/parts/quick/` laid over it (commands below). quick-engine's own
STL test (`stl_facts` in its `checks_quick.py`, run on files written by `lumpmesh.write_meshes` for the housing)
passes: 11 STLs, closed, volume 0.00 % from `mm3`. I did not change quick-engine's files and did not run its
`run.py` check (that needs a port).

## What works, with the numbers

All numbers come from `python -B prometheus/tests/lumpmesh_check.py` in this worktree. It used Sol's
`incoming/sol/quickmold.py`, which finds the same cells as quick-engine's module (same counts in both runs). The
machine was shared with other agents, so times move by about a third between runs. "Best" is the best of 5 calls
after the first. "First" is the first call for that lump, in a process that has already run `quick()`. Neither
counts the STL write.

**Watertight on every lump.** 106 lumps on 21 parts (the 3 housings, and the 21 tilted cases with the pulls in
`cases.json`, 4 of which have no lumps). Every lump's STL, written and read back: every edge is in exactly two
triangles, run in opposite directions, with no pinched vertex and no zero-area triangle. Enclosed volume equals the
cells' volume (cells plus any added) to 0.1 %. manifold3d accepts every mesh as a manifold. 106 of 106, in two
runs on the final code: this worktree, and the post-merge copy.

**The housings, under 20 ms per lump** (brief's limit):

| part | lumps | triangles | one pair per cell face would be | slowest lump, best | slowest lump, first |
|---|---|---|---|---|---|
| `housing` | 11 | 812 | 29,208 | 2.11 ms | 2.70 ms |
| `housing-big` | 11 | 784 | 13,428 | 1.80 ms | 2.20 ms |
| `housing-drafted` | 17 | 1,156 | 29,796 | 3.03 ms | 3.03 ms |

For `housing`, all 11 surfaces together took 16.7 to 19.4 ms (6 runs). `write_meshes`, which also writes the 11
files, took 28 to 42 ms in those runs, and once 287 ms in another run (file writing; the surfaces stay at about
2 ms each). quick-engine's own `write_meshes` took 61 to 77 ms for the same files.

**The tilted parts** (18 with lumps, 67 lumps): 30 to 11,136 triangles per part. The slowest lump took
19.18 ms best and 23.86 ms first (perfume-cap's lump 1: 64,915 cells, 2,754 triangles). The rest took at most
9.78 ms best and 11.36 ms first. Five named in the brief, for example: `four-hooks` 4 lumps, 48 triangles, 2.73 ms; `angled-bosses`
9 lumps, 11,136 triangles, 5.07 ms; `thread-bore` 4 lumps, 8,256 triangles, 5.25 ms; `window-housing` 5 lumps,
292 triangles, 2.48 ms; `louvre-panel` 10 lumps, 920 triangles, 2.83 ms. Over all 106 lumps: 54,678 triangles
merged against 555,864 for one pair per cell face.

**The check is not empty.** The script's first lines build the naive surface (a pair of triangles per cell face,
no repair) for two cells meeting along an edge and for two meeting at a corner. `check` calls the first not
watertight and finds 1 pinched vertex in the second. quick-engine's current `voxel_surface` fails the watertight
test on exactly the 9 lumps below. 300 random cell sets in the script, and 2,992 more in a separate run (1 to 14
cells a side, 5 to 95 % full), all came out clean.

**Big lumps.** A made-up ring lump at the quick mold's finest grid (307,747 cells in a 234 by 234 by 62 box, as a
real part's lump could be): 77 ms, 13,002 triangles, watertight. That came after two speed-ups in this job
(rectangles and repair work from the lump's own cells; plain `np.unique`, slow in this numpy 2.5.5, avoided):
it took 575 ms before.

## What does not work, or is not exact

- **The repair adds cells, so the drawn lump can be slightly bigger than `mm3`.** 9 of 106 lumps needed it,
  152 cells in all: `housing-drafted` lump 12 (57 cells, 2 added, **3.51 %** over `mm3`), `angled-bosses`
  lumps 1 to 6 (2 to 60 cells added, 0.2 to 1.9 %), `spout` (5, 0.05 %), `spout-turned` (10, 0.13 %).
  `mm3` itself is not changed. quick-engine's 0.5 % volume test runs on `housing` only, where nothing is added.
  If it ever runs on `housing-drafted` it will fail on lump 12. That is the price of a watertight STL:
  where two cells touch only along an edge, no welded surface can keep the exact volume without moving geometry.
  An added cell is a cell the quick mold did not count as caught (part or free steel), one grid cell across:
  0.68 mm on `housing-drafted`.
- The surfaces are voxel staircases on tilted faces, as the cells are. Nothing is smoothed.

## What was not checked

- The window drawing these STLs. That is quick-window's job, and this job had no ports. From reading
  `prometheus/native/src/mesh_prs.cpp`: the window welds corners by exact float32 position (shared corners here are
  bitwise equal), draws an edge with one triangle as a line, and treats the mesh as closed for section caps, so a
  watertight mesh should draw without stray lines. Not seen on screen.
- `python -B prometheus/tests/run.py quick`: not run, since it needs a port and this job had none. The two new
  files are imported by nothing existing in this branch.
- A fresh process: "first" times are in a process that had already run `quick()` (numpy loaded and warm).
- Real customer parts (none on this machine).

## Commands

    python -B prometheus/tests/lumpmesh_check.py                 # this worktree: Sol's quick mold, incoming/ parts
    python -B prometheus/tests/lumpmesh_check.py --only housing  # the housings (and window-housing)
    python -B prometheus/tests/lumpmesh_check.py --stl <folder>  # also keep every lump's STL to look at

The post-merge copy, from this worktree in Git Bash (`<tmp>` an empty folder):

    git archive build/mesh | tar -x -C <tmp>
    git archive build/quick-engine prometheus/engine/quick prometheus/tests/parts/quick | tar -x -C <tmp>
    cd <tmp> && python -B prometheus/tests/lumpmesh_check.py

There the script uses `prometheus.engine.quick.mold`, takes the cells from `mold.CELLS`, and also writes every lump
through `lumpmesh.write_meshes`, checking names, `mesh_kind` and that the files hold the same surface. Exit code 0
means every lump passed and no housing lump took 20 ms or more.

Commits: 1aa5402 (module, check, report), fb5eac3 (rectangles from the lump's cells), 50e971f (hand-made cells in
the check), 4b4b190 (repair from the lump's cells, no plain `np.unique`), cbdd25e (`write_meshes` in the check),
and the commit of this report.
