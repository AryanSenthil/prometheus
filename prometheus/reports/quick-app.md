# Job `quick-app`: the draft on open, `look`, `try`, accepting a draft (round 3, picks 1 and 2, app side)

Builder: Claude (Opus), worktree `.swarm\b3\quick-app`, branch `build/quick-app`, ports 8794 to 8796.
Brief: `.swarm\b3\briefs\quick-app.md`; contract sections 1, 2 and 4.

The quick mold itself is Codex Sol's prototype (`quickmold.py`, `stepmesh.py`), here only as the stand-in the
contract names until job `quick-engine` lands its module; the pictures module is Codex Sol's `pictures.py`, copied
in unchanged.

## Plan

1. Stand-in module `prometheus/engine/quick/` (Sol's two files plus `pictures.py`, a short `__init__.py` with
   `quick`, `from_triangles`, `write_meshes`, `card`).
2. `open_file`: run the quick mold per part in a thread, wait up to about 2 s, write draft meshes and pictures into
   the session folder, answer with the `draft` block per part and the card for the current part.
3. The draft in the session (never in the decision log); the result for the window carries `draft` with
   `status` kept right (`draft`, `checked`, `stale`), beside the `checking` field from job `background`.
4. New tools `look` and `try`; in `TOOLS`, `mcp.py`, `tool.py`, `TOOLS.md`.
5. Accepting: `set_pull` as today; `keep` with a draft lump's `n` or name records its action and builds.
6. `view`, `picture`, `caught` answer sensibly in the draft-only state.
7. Numbers: open_file cold per file on three housings and three small parts; session file before and after
   `keep 3`; look and try timings through both doors; `run.py quick` and `run.py full`.

## Status

Started. Nothing below is claimed yet.
