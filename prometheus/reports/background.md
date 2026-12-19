# Job `background`: red means caught, never unfinished (build round 3, pick 3)

Brief: `.swarm\b3\briefs\background.md` (not in the repository). Branch `build/background`, cut from `draft` (d843d57).
Built by two builders: the first made 18a8b9d, 224eb3f and b6ce288 and was stopped before it proved anything; the
second (job `background-finish`) checked that work, fixed what the runs showed, and proved it: b76b634, b29e558 and
the commit that carries this report. Status: **done, with the limits under "What does not work" below**. Time: about two hours.

Every number here comes from a run made by the second builder on 18 December 2026, on the one computer this swarm
uses (Windows 11, shared with seven other builders: CPU at about 60% from other jobs during the runs, so every time
is a loaded time). The synthetic housings are `incoming/parts/*.step` (git-excluded; `examples/housing-big.step`
is the same file as `incoming/parts/housing-big.step`, committed by the first builder for the new check). Pull +Z
on all of them. Faces were cached after the first open (warm reads).

## What it does now

`BUDGET = 8.0` in `prometheus/app.py` is still the time a build tool waits for the exact build (the answer time).
`CEILING = 120.0`, beside it, is how long the exact build may go on in the background. When a build tool
(`set_pull`, `set_step`, `free_lump`, `add_slider`, `add_pin`, `add_core_pin`, `guess`, `keep`, `undo`) does not
have the exact result within the budget, it answers with `build_status: "checking"` and where the build stands
("the halves are not proved yet", "the halves are built; their proof is not finished yet", "the halves are proved
and 2 of 5 pieces so far"); the decision stays recorded; the worker goes on (its deadline is the ceiling) and the
result is swapped in when it lands: saved, lumps named, the decision given its outcome, the window told, the ways out
searched. Meanwhile mold.json has no built entry for that part, only `checking` words in its `file_parts` row, so
the window shows the part alone with a "Checking: ..." line, and nothing of that build can be drawn red. A new
decision on the part stops the running build's worker process. A build that ends without a proved result (the
ceiling, or a failure) says so (`build_status: "ended"`), and the window says "No proved build: ..." and shows nothing
as caught. The stock fallback (`worker.fallback`) is never used on this path. New tool `wait_build` waits up to N
seconds (default and most 120) for the exact result. Without `ceiling` the engine is as before (its own command
line, the judge and the engine checks use that path).

## What works, how it was checked, and the number

**1. A big part answers within the budget, says checking, and nothing is red until the exact result lands.**
Command (one per part; it starts its own app and the built window on the port, and writes shots, the window's own
reports and every answer into the folder):
`python -B prometheus\tests\long_build_window.py --port 8786 --part incoming\parts\housing-big.step --out prometheus\reports\background\housing-big`
Folders: `prometheus/reports/background/<part>/` (`during.png`, `during.json` = the window's shot and report while
checking; `picture-during.jpg`, `picture-after.jpg` = the same live window through the `picture` tool before and
after the result landed; `after.png`, `after.json` = a second window after; `summary.json` = every call and fact).
"Red pixels" = pixels with red 60 or more above green and blue, the axis marker's corner left out (its red X alone
is 497 such pixels).

| part (+Z) | `set_pull` answered | said | window while checking: lumps drawn, red pixels | landed (from the call) | `wait_build` after | window after: lumps drawn, red pixels |
|---|---|---|---|---|---|---|
| housing-big | 8.02 s (8.04, 8.04 in two other runs) | checking | 0, 0 (the same in both other runs) | 20.8 s (21.9 s, 25.0 s in the other runs) | done: 1 piece (core), 12 lumps, 9,033,988.7 mm³ | 12, 17,879 |
| housing-drafted | 8.04 s | checking | 0, 0 | 20.1 s | done: 1 piece, 43 lumps, 3,243,782.6 mm³ | 43, 16,207 |
| housing | 8.03 s | checking | no shot: it landed 0.8 s after the answer, before a window could start | 8.8 s | done: 1 piece, 12 lumps, 3,133,330.3 mm³ | 12, 17,447 |
| housing, answer time 4 s (`--budget 4`) | 4.04 s | checking | 0, 0 | 8.8 s | done, the same | 12, 17,447 |

One run per row unless said; the "during" shot was taken 1.5 to 3 s after the answer. The window's report while
checking says, for example, `"checking": {"housing-big": {"stage": "halves", "words": "the halves are built; their
proof is not finished yet", "lumps_drawn": 0}}`. In every landed result no lump carries the engine's
"not worked out within the time budget" note (the stock block's note).

**2. The tools during the wait answer with the status, at once.** Same runs (`summary.json`, `during`): `caught`
0.00 to 0.03 s, "housing-big is still being checked: ... Nothing is shown as caught until the exact build is done",
no lumps; `decisions` adds the same words; `view` "Housing-big, pull +Z. Its mold is not shown until the exact build
is done." plus the status; `picture` takes the picture and adds the status; `free_lump` is refused with "Call
wait_build to wait for the exact result (up to 120 s), then ask again."; `wait_build` with `seconds: 1` waits 1.01
to 1.03 s and answers `checking`.

**3. The ceiling stops the build and says so; nothing is shown.** `long_build_window.py ... --ceiling 12 --out
prometheus\reports\background\housing-big-ceiling-12s` (the app started with `--ceiling 12`, shorter than the 20 s
the halves need): `set_pull` 8.03 s checking; stopped 12.2 s after the call; `wait_build` answers
`build_status: "ended"`, "The exact build of housing-big has no proved result: the exact build stopped at the 12 s
ceiling before it finished: the halves are built; their proof is not finished yet. Nothing is shown as caught.";
the window says "No proved build: ..." (see `after.png`) with 0 lumps drawn and 0 red pixels, before and after.
9 of 9 facts hold.

**4. A new decision stops the running build's worker.** A script in the second builder's scratch folder (not
committed): app on 8784, `housing-big`, `set_pull` +Z (8.04 s, checking), the app's process tree read: the worker
running the build had used 67.5 s of CPU; `undo` answered in 0.01 s; 1.5 s later that worker process was gone and a
new idle one was waiting. The self-check `app-long-build` does the same through the tools (undo during the wait,
bring the pull back, the build starts again and lands).

**5. Small parts: the same answers and the same times as `draft`.** `python -B prometheus\tests\same_answers.py
--a <draft export> --a-port 8784 --b . --b-port 8785 --rounds 2`, where the draft export is
`git archive draft prometheus examples swarm | tar -x -C <folder>`. Four examples (skew-sliders, six-hook-ring,
angled-spout, lid-45-degrees), ten calls each (open_file, set_pull, caught, guess, keep, undo, undo, decisions,
free_lump by way 1, undo): **40 of 40 answers identical in both rounds** (times, folders and `call_s` taken out;
no answer on this branch carries a `build_status`, so nothing went to checking). All 40 calls: round 1 (new
builds) draft 26.9 s, this branch 25.4 s; round 2 (builds reused) 9.0 s and 8.9 s. Largest single gap: a guess,
4.37 s on draft and 3.72 s here. Both apps ran side by side under the same load.

**6. The self-check.** `python -B prometheus\tests\run.py quick --port 8785`: 32 of 33 passed in 225.9 s, the new
`app-long-build` included ("set_pull said checking within the budget; nothing drawn while checking (27 looks at
mold.json); landed 22.0 s after the pull was brought back, 12 lumps, 1 pieces", 31.3 s). `run.py full --port 8785`:
31 of 33 in 315.2 s; **the strict judge passes every case** (official 9/9 halves and 9/9 guess, hard 12/12 halves and
12/12 guess, the four wall sliders, the cavity step) and `app-long-build` passes again (landed 25.0 s). Two
engine-only checks fail, see "What does not work": `engine-ways-deferred` (in quick and full) and
`engine-official-guess` (full only, the caught total). Neither goes through anything this job changed.

**7. Window fixes the runs showed.** The first window shot (before the fix, same command) had the "Checking: ..." line
squeezed between the parts list and the navigation buttons, cut to "Checking: the ..." and half under the buttons
at 1024 px wide; it now has its own line centred just above the navigation (`panels.cpp`, `drawStatus`). `view`
said "It did not build." for a part still checking; it now says "Its mold is not shown until the exact build is
done." (`timeline.cpp`, `describeOpening`), or "No proved build: ..." after the ceiling. Both seen in the shots
above (window rebuilt with `prometheus\native\build.bat`).

## What does not work, or is not done

- **The proved halves are not drawn during the wait.** The brief asks for "the part and whatever is proved"; the
  window shows the part alone with the checking line, even when a checkpoint with built halves exists (the words
  then say "the halves are built"). The first builder chose to publish nothing of an unfinished build, which is the
  simplest way to never draw unfinished steel red. Drawing the checkpoint's pieces without its caught steel is the
  next step; `result.cpp` already skips caught lumps of a checking part.
- **A build stopped at the ceiling shows nothing**, not its last proved checkpoint (the plan said "shows what was
  proved"). It says it stopped, and what stage it had reached.
- **The exact result on all three housings has the cavity refused** (housing-big: `caught-12`, 9,029,503 mm³,
  "Move 1 bites part by 1.0000 mm"), so the landed result shows a big red cavity lump. That is the exact engine's
  proved verdict, the graze of pick 4 (job `graze`), not the stock block; this job only makes sure it appears after
  it is proved, with the engine's own note.
- **A guess that used to stop at 8 s now goes on** (the worker's guess "uses the whole budget", now the ceiling) and
  lands later with the rest of the guess; on the examples every guess finished within the budget, so nothing
  changed there (point 5). Not run on a part where a guess runs past 8 s.
- **A piece the landed build refused stays in the list** with `made: 0` (the 8-second path takes a refused piece
  off). Documented in `TOOLS.md`; not run.
- **`housing.step` lands 0.8 s after the 8 s answer**, too soon for a window to start, so its during-the-wait shot
  was taken with a 4 s answer time.
- **Two engine-only checks fail in this worktree, and not because of this branch.** `engine-ways-deferred` ("box odd
  pull: ways() status is partial") and, in full, `engine-official-guess` ("9 cases pass strict but caught 204.9 mm3,
  engine.md says 0.0 mm3"). Both run the engine without `ceiling` (the cases through the engine's own command line),
  which this branch does not change. Runs, all on port 8785 or 8784, `run.py full --only
  engine-official-guess,engine-ways-deferred`: this worktree, warm faces cache: both fail, 3 of 3 runs (55 to 67 s for the pair);
  this worktree with its faces cache moved aside (cold): both pass (78.7 s); the same worktree with `draft`'s
  `prometheus/engine/__init__.py` put back for one run: both fail the same way (204.9 mm³; partial), so the engine
  change is not the cause; the `draft` export: official-guess passes 2 of 2, ways-deferred fails 2 of 3 (the first
  run in quick at about 60% CPU, 23.2 s, the same fact). The failing runs of ways-deferred are the fast ones (23 to 31 s; passing runs
  42 to 45 s), which points to a timing race in the engine's guess and `ways()` on a loaded machine; the cause was not
  found. The 9 cache files a cold run made again were byte-identical to the old ones.
- The browser window (`prometheus/window/app.js`) was not changed: it still calls a checking part "did not build"
  (it draws nothing for it, as mold.json has no build).

## What was not checked

- A slider, lifter or pin added to a big part while it is checking (the "2 of 5 pieces so far" words): only
  set_pull, undo and bringing a pull back were run on a long build.
- Two parts of one file checking at once; memory with several workers.
- Closing the app or opening the session again while a build is checking (`app-restart-replay` passes on small
  parts only).
- `wait_build` with a long wait through `tool.py` and `mcp.py` (both doors list it, `doors-agree`; the doors'
  timeout is 330 s, above the 120 s ceiling).
- Any other computer, an unloaded machine, or the tester's real parts (they are not on this computer).
- Together with job `quick`'s draft (not on this branch).

## Numbers

| what | number | run |
|---|---|---|
| `set_pull` answer, housing-big, budget 8 s | 8.02 to 8.04 s, 6 runs (3 window runs, 2 at the 12 s ceiling, 1 cancel run) | warm faces, loaded machine |
| exact halves land, housing-big / drafted / housing | 20.8 to 25.0 s (3 runs) / 20.1 s / 8.8 s | from the `set_pull` call |
| caught lumps drawn and red pixels while checking | 0 and 0 in all 7 window runs with a shot during the wait (housing-big 3, its 12 s ceiling 2, drafted 1, housing at 4 s 1) | 1024x640 |
| small parts, answers the same as draft | 40/40, 2 rounds | 4 examples |
| small parts, all calls draft / here | 26.9 / 25.4 s (new builds), 9.0 / 8.9 s (reused) | side by side |
| `quick` | 32/33 in 225.9 s; a later run on a starved machine (48 Python processes from other jobs; `window-ids`, a file check, 1.8 s instead of 0.0) 30/33 in 370.2 s: `app-flow` ("the app did not listen within 40 s"), `app-restart-replay` (the replayed box was still checking after the 8 s answer time, so mold.json had no build for it yet: the new behaviour, on a machine too slow for the check's assumption) and `engine-ways-deferred`; those two app checks rerun alone at once: 2/2 (8.5 s, 29.7 s) | port 8785 |
| `full` | 31/33 in 315.2 s; strict judge 9/9, 9/9, 12/12, 12/12; the 2 failures are engine-only, not this branch | port 8785 |
