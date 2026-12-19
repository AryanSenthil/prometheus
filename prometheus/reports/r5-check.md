# Job `check` (build round 5): show what is proved while a part checks, and after a ceiling stop

Branch `build/r5-check`, cut from `build/r4` at 723ae0e (beta v1.3). Ports 8893 to 8896. Status: **done**, with the
limits below. Time: about 100 minutes.

The two round 3 follow-ups named in `prometheus/reports/background.md`, "What does not work":

1. While a part is checking, the window showed the part alone with the checking line, even when a checkpoint with
   proved halves existed. Now the proved pieces of the last checkpoint are drawn in their usual colours, and nothing
   of that build as caught; the quick draft's striped lumps stay as they were, under the checking line.
2. A build stopped at the ceiling showed nothing ("No proved build: ..."). Now it shows its last proved pieces,
   nothing as caught, and the line says it stopped and what stage it reached.

Every number below is from a run made in this job on 18 December 2026, on the shared build computer (128 logical
processors, 20 to 35 Python processes of other jobs; CPU 4% to 21% when sampled), housing-big at pull +Z, the app's
answer time `--budget 2`, warm faces cache, window 1024x640.

## What changed

- `prometheus/app.py`: `Session.checking_field` (the part's `checking` block in mold.json's `file_parts`) now carries
  `proved: {pieces: [...]}`, the pieces of the running build's last proved checkpoint, saved by the new
  `Session.proved_pieces` once per checkpoint into a folder of its own (`builds/<key>/proved-<random>/`, so a mesh
  address is never reused: the window never fetches an address twice). The checkpoint's caught steel is never saved
  nor published. A checking part still has **no built entry** in mold.json, so `caught`, `decisions`, `free_lump`,
  `wait_build`, `current_part` of the checks and every other reader answer as before. When a build is stopped at the
  ceiling, `land` keeps the last checkpoint's pieces in the part's `unfinished` record the same way (a build that
  failed, or had no checkpoint, keeps none). `view` after such a stop adds the stop words (`stopped_note`), since
  the window's own words then speak of the opening ("Mold closed.") rather than "No proved build: ...".
- `prometheus/native/src/result.cpp`: a part with no built entry whose `checking` block has `proved.pieces` gets those
  pieces, read exactly as a built entry's pieces; no caught steel is read from it. `p.built` stays false.
- `prometheus/native/src/modules/panels.cpp` (`checkingLine`): a stopped build with proved pieces drawn shows the app's
  words alone, capitalised: "The exact build stopped at the 12 s ceiling before it finished: the halves are proved;
  the guess has found and proved 5 pieces so far". Without proved pieces the line is "No proved build: ..." as before.
  This is the only visible wording change; no new colour, switch or word of the window's own.
- `prometheus/tests/long_build_window.py`: new `--then guess` (below).

## Read

| file | lines | what it does here |
|---|---|---|
| `prometheus/app.py` | 3081 (before) | `checking_status`, `Session.build/checking_field/write`, `Tools.checking_answer/watch/land/wait_build/view` |
| `prometheus/engine/__init__.py` | ~520 | `Running`: `partial()` is the last proved checkpoint; `stopped`; `result` = last checkpoint at a stop |
| `prometheus/engine/worker.py` | ~1570 | `initial` (the halves, proved, then a checkpoint), `run` (a checkpoint per decision), `guessed` (a checkpoint per proved state) |
| `prometheus/native/src/result.cpp` | 354 | reads mold.json into parts, pieces, caught lumps, the draft |
| `prometheus/native/src/modules/panels.cpp` | 1823 | the checking line (`drawStatus`, `checkingLine`) |
| `prometheus/native/src/timeline.cpp` | 116 | `describeOpening`: the words `view` returns |
| `prometheus/tests/long_build_window.py`, `checks_background.py` | 321, 117 | the long-build proof and self-check |

## Why the test needs `--then guess` (and why the brief's plain `--ceiling 12` run no longer covers it)

Measured with the engine directly (`engine.build(..., budget=2, ways=False, ceiling=120)` in a scratch script): since
graze's fix, housing-big's halves are proved in about 7.5 s, and for `set_pull` alone the first proved checkpoint
and the final result arrive together (both at 7.5 s; through the app, 7.7 s and 7.9 s). So there is no stretch in
which the window could show proved halves while a lone `set_pull` checks, and with `--ceiling 12` a lone `set_pull`
lands (7.9 to 8.1 s) and is never stopped. A second decision gives the stretch: `guess` called right after `set_pull`
says checking ends the pull's build and starts one that proves the halves (8.5 to 10.8 s from the guess, in 6 runs)
and then guesses pieces until 15.8 to 58 s, with a proved checkpoint every second or two. With `--ceiling 12` that
build stops after its halves are proved.

`python -B prometheus\tests\long_build_window.py --port 8893 --part examples\housing-big.step --budget 2 --then guess --out <folder>`
(item 1): the first window is started once mold.json's checking stage says the halves are proved; facts: `caught`
then still says checking and nothing caught; the window's report draws at least 2 pieces (the halves) for the part
still checking; exact caught lumps drawn 0; red pixels only the draft's (the window's report lists the draft lumps
as `draft <n>` with `exact_lumps` 0 and the list says "draft, not proved").

Add `--ceiling 12` (item 2): no first window; after the stop, a window draws at least 2 pieces, exact caught lumps
0, red only the draft's, its status line says "stopped at the 12 s ceiling" with the stage and does not start "No
proved build", and `view` says the build stopped and nothing is shown as caught.

## Tests: before and after

Before = `git archive 723ae0e prometheus examples swarm` in a scratch folder with this worktree's window as
pre-built from 723ae0e and the new test copied in. After = this branch, window rebuilt with `native-build.sh`.

Final test version (commit 2b329af), one run each before, two each after:

| run | facts | pieces drawn | exact caught drawn | red pixels (the draft's 11 striped lumps) | status line |
|---|---|---|---|---|---|
| before, item 1 | 11 of 12: **fails** "the during window draws 0 proved pieces (at least 2)" | 0 | 0 | (draft only) | Checking: the halves are proved; the guess has found and proved 1 piece so far |
| before, item 2 | 8 of 11: **fails** "the after window draws 0 proved pieces", "the line says ...: 'No proved build: the exact build stopped at the 12 s ceiling ...'", and view's answer (it lacks "nothing is shown as caught") | 0 | 0 | (draft only) | No proved build: the exact build stopped at the 12 s ceiling before it finished: the halves are proved; the guess has found and proved 0 pieces so far |
| after, item 1, run 1 (`final/during-1`, the version before the `caught` fact) | 11 of 11 | 3 | 0 | 15,916 | Checking: ... proved 1 piece so far |
| after, item 1, run 2 (`final/during-2`) | 12 of 12 | 3 (cavity, core, slider-1) | 0 | 15,916 | Checking: the halves are proved; the guess has found and proved 1 piece so far |
| after, item 2, runs 1 and 2 (`final/ceiling-1`, `-2`) | 11 of 11, 11 of 11 | 7 (halves, slider-1, lifter-1 to 4) and 3 | 0 | 13,749 and 15,916 | The exact build stopped at the 12 s ceiling before it finished: the halves are proved; the guess has found and proved 5 (and 1) pieces so far |

Earlier runs of the job, same facts: before item 1 (first version) 10 of 11, failing on pieces only; before item 2
(first version) 8 of 12, failing on pieces and the line; after item 1 11 of 11 (3 pieces), after item 2 10 of 10 and
11 of 11 (7 pieces).

Seen in the shots (`during.png`, `after.png`): the cavity and core drawn transparent blue and green, the guessed
pieces striped as guessed pieces, the draft's numbered balloons and striped lumps as before, the checking line
centred above the navigation.

Tool answers during the wait, before and after (same run pattern): `caught`, `decisions`, `free_lump` and
`wait_build` give the same words ("housing-big is still being checked: the halves are proved; the guess has found
and proved 5 pieces so far. Nothing is shown as caught until the exact build is done."). `view` changed in its first
sentence only, because that sentence is the window's own and the window now has pieces on its timeline: before
"Housing-big, pull +Z. Its mold is not shown until the exact build is done. housing-big is still being checked: ...",
after "Mold closed. housing-big is still being checked: ...; nothing is shown as caught yet."

`python -B prometheus\tests\run.py quick --port 8894 --only app-long-build,app-draft,merge-piece-note`: 3 of 3 in
36.6 s (app-long-build: "nothing drawn while checking (13 looks at mold.json); landed 8.8 s after the pull was
brought back, 11 lumps, 2 pieces").

## Measured

- Disk: one guess build through the app (`set_pull`, `guess`, `wait_build`, scratch script) wrote 5 proved folders,
  35 files, 13.1 MB (2.6 to 2.7 MB each) into a session folder of 19.5 MB. They are not removed afterwards (a window
  may be fetching one when the next arrives). A build of 120 s with a checkpoint every 1.5 s could write up to about
  80 such folders on this part (about 200 MB); not run.
- Times through the app on housing-big (6 runs with the guess): guess answered in 2.03 to 2.28 s; halves proved 8.5
  to 10.8 s after the guess; landed 13.5 to 58 s after the guess. One more run during a load spike: set_pull answered
  in 4.15 s and guess in 18.9 s (both before any checkpoint existed, so not this change), halves proved at 63 s,
  landed at 99.7 s, and that run's first window wrote no report before the build landed (6 of 10 facts).

## Failure modes listed

1. Caught steel of an unfinished build drawn red. Not published (app) and not read (window). Tested: exact caught
   lumps drawn 0 in every after run.
2. The window shows a stale mesh because an address was reused (its mesh cache never fetches an address twice). Each
   checkpoint gets its own random folder name. Not tested apart; 5 distinct folders seen in the disk run.
3. Saving the proved pieces fails (disk full, a path) and breaks every `write` of mold.json. Caught in
   `checking_field` and in `land`: the part is shown alone, as before, and the app prints why. Not tested.
4. Tools answer differently during the wait. Not so: none reads mold.json's checking block; `caught` asserted to say
   checking when the proved stage is first seen (new fact, in the item 1 run); `view` see above.
5. The self-check's rule "a checking part has no built entry" broken. Kept; `app-long-build` passes.
6. A build stopped with no checkpoint (halves not proved within the ceiling) wrongly gets pieces. `job.result` is None
   there, so no `proved`; the line stays "No proved build: ...". Not run in this job (not reachable on housing-big
   with a 12 s ceiling now; the background job ran it before graze).
7. A second decision checking after the pull landed (the draft is then "checked" and not drawn): proved pieces drawn,
   no red expected. Not run with the window in this job.
8. The window never settles for its shot because each checkpoint republishes. Not seen: in 4 of 5 after runs of item
   1 the shot was taken 3 to 4 s after start, during the wait; the fifth was the load-spike run above, cause not
   found (the window's log was not kept).
9. A new decision during the wait: the old build's proved folder stays on disk, unused. Not a defect; disk only.
10. The browser window (`prometheus/window/app.js`) ignores `proved`: it still shows nothing for a checking part.

## Defects found

None besides the two named items. One wording issue noted under "For the owner".

## For the owner

- **The tools after a ceiling stop still say "no proved result / no proved build"** (`wait_build`, `caught`,
  `switch_part`, and now `view`'s added sentence), while the window draws the last proved pieces. That is your open
  question ("the tools after a ceiling"); their words were kept.
- **The stopped line** drops "No proved build:" when proved pieces are drawn, and reads the app's own sentence:
  "The exact build stopped at the 12 s ceiling before it finished: <stage>". At 1024 px wide that long line runs over
  the bottom of the parts panel (`after.png`); the old, longer "No proved build: ..." line did the same.
- **"The halves are built; their proof is not finished yet"** (stage `halves` with a checkpoint, a lone `set_pull`)
  contradicts the engine, whose first checkpoint comes from `initial()` with the halves proved. On housing-big that
  state lasts about 0.2 s and the window may now draw those halves under it. The words were not changed.
- Disk: about 2.6 MB per published checkpoint on housing-big, kept in the session folder.

## Could not be tested

- Another computer, an unloaded machine, a real 3D mouse: not relevant to this change.
- Item 2's margins depend on load: the halves must be proved before the 12 s ceiling (they took 8.5 to 10.8 s), and
  the guess must not finish before it (it took 13.5 s or more). A machine about 1.4 times slower than in these runs
  stops the build before its halves are proved, and the test then fails (0 pieces drawn) rather than passing.

## Final runs

All on this branch at 2b329af (code unchanged since 6a92864), one after another, on 18 to 19 December about midnight;
CPU 21% with 35 Python processes of other jobs when sampled.

| command | result | time |
|---|---|---|
| `long_build_window.py --port 8893 --part examples\housing-big.step --budget 2 --then guess --out ...` | 11 of 11, then 12 of 12 | 136 s (the build landed 60.5 s after set_pull; halves proved at 12.7 s), 30 s (landed 18.6 s) |
| the same with `--ceiling 12` | 11 of 11, 11 of 11 | 28 s, 27 s (stopped 14.1 and 14.2 s after set_pull) |
| `python -B prometheus\tests\run.py quick --port 8894` | **67 of 68** in 590.3 s; `app-flow` failed: "crashed: KeyError: 'caught_mm3' (checks_app.py:77)" after 101.4 s (it is the first app check; its first slider answer had no `caught_mm3`, which is what a checking answer looks like when the box's build runs past 8 s). Rerun alone at once: 2 of 2 pass (10.7 s, 9.8 s). Not proved to be load; this change adds nothing to that path except saving proved pieces when a build is already checking. `app-long-build`, `app-draft`, `merge-piece-note` pass. | 590 s |
| `python -B prometheus\native\tests\draft_window.py --port 8895 --out ...` | exit 0: draft 15/15, checking 17/17, checked 9/9, stale 8/8 | 25 s |
