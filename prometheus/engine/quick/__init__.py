"""The quick mold, a draft tooling concept from a STEP part in about a second (CONTRACT.md section 1).

The algorithm is Codex Sol's quick-mold prototype (18 December 2026); `mold.py` says how it works.

    quick(step_path, solid=0, pull=None, budget=2.0) -> dict      read the STEP file itself
    from_triangles(tri, pull=None, budget=2.0, faces=None) -> dict  triangles (and faces) engine.read gave
    write_meshes(result, folder, prefix='draft') -> result          one STL per lump, lump['mesh'] = its name
    card(result, part_name, size_mm=None) -> str                    one screen of plain words
    pictures.draw(triangles, pull, lumps, out_dir, size=900, views=None) -> dict(paths, legend)

Everything here is a draft: approximate, never proved, never a decision.
"""

from . import pictures
from .card import card
from .lumpmesh import write_meshes
from .mold import from_triangles, quick

__all__ = ['quick', 'from_triangles', 'write_meshes', 'card', 'pictures']
