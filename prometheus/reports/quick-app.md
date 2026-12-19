# Job `quick-app`: the draft on open, `look`, `try`, accepting a draft (round 3, picks 1 and 2, app side)

Builder: Claude (Opus), worktree `.swarm\b3\quick-app`, branch `build/quick-app`, ports 8794 to 8796.
Brief: `.swarm\b3\briefs\quick-app.md`; contract sections 1, 2 and 4.

The quick mold is Codex Sol's voxel-column prototype (`quickmold.py`, `stepmesh.py`), here only as the stand-in the
contract names until job `quick-engine` lands its module; the pictures module is Codex Sol's `pictures.py`, copied
in byte for byte. Credit for the algorithm and the pictures is Sol's.

## What was done, in short

- `build/background` (commits 18a8b9d, 224eb3f, b6ce288) is merged into this branch (64f375b), so the draft is
  written beside its `checking` field and both are tested together; the merge was clean.
- `prometheus/engine/quick/`: the stand-in, as CONTRACT.md section 1 allows: Sol's two files (one import made
  package-relative), `pictures.py` unchanged, and an `__init__.py` with `quick`, `from_triangles`, `write_meshes`
  (a cube of the lump's volume at its anchor), `card` (a plain listing). `from_triangles` is real, not a re-read: it
  turns the engine's face list (kind, axis, point, radius, first/count) into Sol's face rows, so feature names work
  from the triangles the app already has. The coordinator replaces this folder at the merge.
- `prometheus/app.py`: every part gets a `Draft` in the session (never in the decision list) worked out on the
  session's own two threads when the file opens; `open_file` waits up to 2 s (`DRAFT_WAIT`); `mold.json` carries
  `draft` in each `file_parts` entry beside `checking`, status `draft` / `checked` / `stale`; new tools `look` and
  `try`; `keep` takes draft lump numbers; `caught`, `view`, `picture`, `switch_part` say what the draft shows.
- `prometheus/trial.py`: `try` with one slider or lifter for one draft lump. The contract's module has no function
  for that, so this is self-contained (numpy, scipy.ndimage) and survives the folder swap. Same method as Sol's.
- `prometheus/mcp.py`: `look`'s PNGs also go out as MCP image blocks. `tool.py` needed nothing: it is generic.
- `prometheus/TOOLS.md`: rows for `look` and `try`, `open_file`, `caught`, `keep` extended, a paragraph "The draft".
- `prometheus/tests/checks_draft.py` (`app-draft`, in quick) and `prometheus/tests/draft_times.py` (the timings).

## Decisions made here, for the owner to overrule

- **`keep 3` with no pull set is refused**: "Draft lump 3 is a slider for the draft's pull, +Z, and housing has no
  pull yet", do: "If the engineer agrees with that pull, call set_pull with [0, 0, 1] first, then keep the lump."
  Recording the pull as part of `keep` would make a pull decision the engineer did not give. So after `keep 3` the
  session holds two decisions (the pull and the kept slider), not one; the brief's "after keep 3 it has one" is
  read as "one entry for the lump".
- A kept draft lump is one `keep` entry, `from: "draft"`, one item `{kind, dir, at, piece: "draft lump 3 (side
  hole)"}`, named like any piece (slider-1). The engine gets it like a kept guess (id `d2-1`). A pull that differs
  from the draft's by more than 1 degree is refused too ("its lumps do not apply").
- The draft is not saved in `session.json` (it is worked out again on every open, also of a saved session), so a
  session file replays exactly as before.
- `caught` before any pull now answers instead of refusing: "Nothing is proved yet on housing: it has no pull, so
  nothing is built. The draft lists 11 lumps at pull +Z, not proved; look gives the card and pictures." with
  `lumps: []`, `proved: false`, `draft_lumps`, and a `do`.
- `try` takes `pull`, or `lump` + `piece` + `direction` (the words `free_lump` uses, and easy from `./run`), or the
  contract's `action` `{kind, lump, dir}`.

## Status

Being measured; sections below are filled from runs as they finish.
