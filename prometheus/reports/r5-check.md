# Job `check` (build round 5): show what is proved while a part checks, and after a ceiling stop

Branch `build/r5-check`, cut from `build/r4` at 723ae0e (beta v1.3). Ports 8893 to 8896. Status: **in progress**.

The two round 3 follow-ups named in `prometheus/reports/background.md`, "What does not work":

1. While a part is checking, the window shows the part alone with the checking line, even when a checkpoint with
   proved halves exists. Wanted: the proved pieces drawn in their usual colours, never any caught steel of the
   unfinished build; the quick draft's striped lumps stay as they are under the checking line.
2. A build stopped at the ceiling shows nothing ("No proved build: ..."). Wanted: its last proved pieces, with the
   line saying it stopped and what stage it reached; nothing drawn as caught.

## Plan

- App (`prometheus/app.py`): keep mold.json's rule that a checking part has no built entry (so `caught`, `view`,
  `current_part` and every other reader stay as they are), and put the proved part of the last checkpoint into the
  part's `checking` block in `file_parts`: `proved.pieces`, saved once per checkpoint, with the caught steel left
  out (never saved, never published). The same block is kept for a build stopped at the ceiling.
- Window (`prometheus/native/src/result.cpp`): read `checking.proved.pieces` like a built entry's pieces; read no
  caught steel from it. Fix the line for a stopped build so it does not say "No proved build" while proved pieces
  are drawn.
- Tests: `prometheus/tests/long_build_window.py` gains the facts (pieces drawn during the wait and at the ceiling,
  exact caught lumps 0, red only the draft's); run on the unchanged code (must fail) and after (must pass).

## Read

(filled in as the job goes)

## Failure modes listed

(filled in as the job goes)

## Tests written

(filled in as the job goes)

## Defects found

(filled in as the job goes)

## Measured

(filled in as the job goes)

## For the owner

(filled in as the job goes)

## Could not be tested

(filled in as the job goes)

## Final runs

(filled in as the job goes)
