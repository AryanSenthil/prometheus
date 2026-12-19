# Job `quick-engine`: the quick mold as an engine module

Status: started 18 December 2026. This report is kept current while the job runs; anything not listed under
"works" has not been shown to work.

The algorithm is Codex Sol's quick-mold prototype (`quickmold.py`, `stepmesh.py`, the winner of the head-to-head
judged on 18 December). This job moves it into `prometheus/engine/quick/` without changing what the judge measures,
and adds what the app needs beside it.

## Plan

1. `prometheus/engine/quick/`: `mold.py` (Sol's `quickmold.py`, cleaned), `stepmesh.py` (Sol's), `pictures.py`
   (copied unchanged from `build/pictures`), `meshes.py` (`write_meshes`), `card.py` (`card`), and `__init__.py`
   exporting `quick`, `from_triangles`, `write_meshes`, `card`, `pictures` (CONTRACT.md section 1).
2. `from_triangles(tri, pull, budget, faces)`: build the part from triangles the app already read, with faces from
   `engine.read` when given; measure its cost against `quick` on the path; say what the names fall back to.
3. `write_meshes`: merged voxel boxes per lump (one closed STL per lump), with a bounding box fallback.
4. `card`: one screen of plain words for an engineer who has not seen the part.
5. Test parts under `prometheus/tests/parts/quick/`; `prometheus/tests/checks_quick.py` wired into `run.py`;
   the pictures check from its new home.
6. The judge against the module, numbers beside Sol's.

## What works

Nothing yet.

## What does not

Not known yet.

## Not checked

Everything, so far.
