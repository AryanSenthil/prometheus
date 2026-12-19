# Job `mesh`: a watertight surface for each draft lump from its voxel cells

Started by Codex Sol (plan only; its run stopped when its credits ran out), continued by a Claude agent on
18 December 2026 from about 18:35. Branch `build/mesh`.

## Plan

1. `prometheus/engine/quick/lumpmesh.py`:
   - `surface(cells, pitch, frame, origin, center=0) -> (n, 3, 3)`: the cells' outer surface in part
     coordinates. Cells are the quick mold's integer grid indices; a cell's centre is
     `(index * pitch + origin) @ frame.T + center`, exactly `Grid.points` plus the part centre.
   - Steps: (1) a repair that fills the few empty cells where two lump cells touch only along an edge or at a
     corner (those make an edge with four triangles, or a pinched vertex); (2) every exposed cell face, merged
     into rectangles (runs along one axis, then equal runs stacked); (3) each rectangle edge split at every
     surface vertex lying on it, so no T-junctions; (4) two triangles per plain rectangle, a fan from its centre
     when an edge was split.
   - `write_stl(path, triangles)`, `read_stl(path)`, `check(triangles)` (watertight, oriented, volume).
   - `lump_surfaces(result, grid=None, center=None)`: the triangles per lump in `result['lumps']` order, from the
     cells the quick mold kept (`mold.CELLS[result['cells_key']]`, quick-engine's store) or rebuilt from the grid
     with `_components` (Sol's `quickmold.py`).
   - `write_meshes(result, folder, prefix='draft')`: the contract's function, a drop-in for quick-engine's.
2. `prometheus/tests/lumpmesh_check.py`: the three housings and the tilted parts; per lump: cells, cells added,
   triangles merged against unmerged, milliseconds, watertight, oriented, volume against `mm3`, and
   manifold3d's own acceptance of the mesh.

## Status

In progress.
