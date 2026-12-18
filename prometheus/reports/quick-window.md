# Job `quick-window`: the window shows the quick draft (pick 1, window side)

Build round 3, 18 December 2026. Brief: `.swarm\b3\briefs\quick-window.md`; contract sections 2 and 3
(`.swarm\b3\briefs\CONTRACT.md`). Branch `build/quick`. Ports 8781 to 8783. Only `prometheus/native/` changes.

Status: **in progress**. Nothing below is claimed until it has a number and the command that shows it.

## Plan

1. Read what the stopped builder left uncommitted in `prometheus/native/src/*` and `NEXT.md`; keep what fits the
   contract, change the rest. It read a top-level `drafts` array with `number`; the contract puts a `draft` block
   on each part's entry with `status` (`draft`, `checked`, `stale`) and `n`. Its edits also turned CRLF files into
   LF; the repository keeps line endings as they are (`* -text`), so they go back to CRLF.
2. Take the window side of job `background`'s checking line (commit 224eb3f, native files only) so a part whose
   exact build is still running says "Checking: ..." and the draft stays drawn under it.
3. Draw a `status: "draft"` block: lump meshes in the caught red with the caught view's stripes, the balloon number
   `n`, one arrow per `action` along `dir`, the panel listing the lumps by name with "draft, not proved" once.
   `checked` and `stale`: nothing of the draft.
4. Test headless (`--port 8783 --shot ... --report ... --quit`) against a hand-made `mold.json` with an 11-lump
   draft (lumps from `incoming/sol/housing.json`, box STLs), served by a small stand-in server on port 8783.
5. `NEXT.md`: the draft look in the colour rules section. `run.py quick --port 8782`.

## What works

(nothing claimed yet)

## What does not

## Not checked
