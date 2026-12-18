# Job `background`: red means caught, never unfinished (build round 3, pick 3)

Brief: `.swarm\b3\briefs\background.md` (not in the repository). Branch `build/background`, cut from `draft` (d843d57).
Status: **in progress**. Every number below comes from a run made in this job, on this computer, with the limit beside it.

## The plan

1. **Engine** (`prometheus/engine/__init__.py`): `build(..., ceiling=)` gives the worker the long ceiling as its
   deadline, waits only the answer time for its last frame, and when that is not enough returns a `Running` handle:
   a thread keeps collecting the worker's proved checkpoints until it ends (or the ceiling stops it), and the handle
   can be waited on or cancelled (the worker is stopped by its process). Without `ceiling` nothing changes (the
   engine's own command line and the strict judge use that path).
2. **App** (`prometheus/app.py`): `BUDGET` stays the answer time; `CEILING = 120.0` is the long one. A build tool
   answers within the budget; when the exact build is not done it says "checking" with what is proved so far, the
   decision stays recorded, and the result is swapped in when it lands (cached, lumps named, ways searched, window
   told). One background build per part; a new decision on the part stops the running one. Tools during the wait
   (`caught`, `view`, `picture`, `decisions`, `switch_part`, `free_lump`, `keep`) say the status, never stale or stock
   data. New tool `wait_build` waits up to N seconds for the exact result.
3. **Window** (`prometheus/native/src/`): mold.json carries `checking` for a part whose exact build is running; the
   window shows the part (and proved pieces, never caught steel) with a visible checking line, and redraws when the
   result lands. The headless report gains the checking words, so a run with `--shot --report` shows it.
4. **Never the stock block**: the stock fallback is never published as a result; a build stopped at the ceiling
   shows what was proved, says it stopped, and draws nothing red that was not worked out.
5. **Tests**: a new check (long build on the big housing): the tool answers inside the budget with a status, nothing
   caught before, the result lands later, `wait_build` returns it.

## What works

(filled in as each piece is proved)

## What does not work, or was not checked

(filled in)

## Numbers

(filled in)
