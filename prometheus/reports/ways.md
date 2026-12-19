# Job `ways`: why `engine-ways-deferred` fails under load, and an honest check

Started by Codex Sol, whose run stopped after about fifteen minutes (credits); taken over and finished by Claude.
Sol's diagnosis and first change to the check are kept; every number below is from a run made in this job by the
taker-over unless it says otherwise.

## The cause, in one paragraph

The check built the box at the odd pull with `ways=False` and then called `engine.ways(fast)` with the engine's
default budget, 8 s: the same budget the app gives one interactive build. `engine.ways` hands what is left of that
budget to the worker; `worker.deferred` sets its deadline from it; `find_ways` stops looking for ways when the
deadline is near, and `scored` stops measuring the demolding scores 0.5 s before it (`SCORE_MARGIN`). Either way the
worker itself answers `partial`; if it overruns, `engine._receive` stops it at the deadline and returns its last
checkpoint, which is also `partial`. So the check was not giving up on a search that went on running: the search
stops at the check's own 8 s budget, by design, and says so. Nothing else makes it partial: on the same builds, the
same call with 120 s said `complete` every time (below). On the odd pull the part that misses the deadline is mostly
the demolding scores: all 13 ways were found inside 7.4 s in each of my three 8-s runs, and 5 to 7 of the 7 scores
were left null.

How that was measured (`prometheus/tests/ways_timing.py`, no load added by me, the machine at 57 % from other
agents, 128 logical CPUs; each run repeats the check's builds, then `ways()`):

| pull | `ways()` budget | runs | status | `ways()` time | ways found | null scores | worker after |
|---|---|---|---|---|---|---|---|
| box odd pull | 8 s | 3 | partial 3/3 | 7.40 to 7.43 s | 13, 13, 13 | 6, 5, 7 of 7 | alive (it said partial itself) |
| box odd pull | 120 s | 3 | complete 3/3 | 8.41, 9.50, 10.82 s | 13, 13, 13 | 0 | alive |
| box +Z | 8 s and 120 s | 3 each | complete 6/6 | 2.26 to 2.99 s | 2 | 0 | alive |

So "passes on a quiet machine" means the odd pull's search and scores fit in about 7.4 s; with the machine as busy
as it was today they took 8.4 to 10.8 s. Sol's own diagnostic (not repeated here; six busy loops) saw the other exit:
13 offers proved, scoring entered at 7.229 s, the worker stopped by the caller and its last `partial` checkpoint
used. Same cause.

## The engine gives up early when the machine is slow (a proposal; not made, the deadline job owns it)

- In the app, `search_ways` calls `eng.ways(retained, budget=BUDGET)` with `BUDGET = 8.0`, and `finish_ways`
  records `partial` as the final status, with no retry. So on a slow or busy machine the odd-pull box keeps null
  scores (and could keep fewer ways), and the engineer is told `partial`. Not run through the app in this job; read
  from `prometheus/app.py` (`search_ways`, `finish_ways`, `wait_ways`).
- The default build (`ways=True`) at the odd pull also took 5.58 to 7.37 s of its own 8 s budget in the same three
  runs: the next thing to be cut under load.
- Proposed change: the deferred search already runs in the background (`self.searches`), and the tool waits only
  `BUDGET` for it (`wait_ways` answers `pending`). Give that background search its own, longer ceiling (a constant
  beside `BUDGET`, say 60 s) in `eng.ways(retained, budget=...)`; keep `wait_ways` at `BUDGET` so a tool answer
  still comes in 8 s with `pending`; keep the hard ceiling (the worker is still stopped at the new ceiling) and the
  stale guards in `finish_ways`. When `ways()` does come back partial with every lump's ways found but scores
  missing, say that ("ways complete, scores not measured in time") rather than a bare `partial`.

## The change to the check (`prometheus/tests/checks_engine.py`, `ways_deferred`)

- Both builds and `ways()` get `DEFERRED_WAYS_SECONDS = 120` instead of the 8 s interactive budget.
- Still asserted, unchanged: the same lumps (name, mm3, position) from `ways=False` as from the default build; no
  ways on the `ways=False` build; `ways()` status `complete`; every way the default build offers is in `ways()`;
  in quick mode the first +Z lump's ways replayed as decisions, each made, freeing what it says, strict pass; in full
  mode every +Z way and the first way of three odd-pull lumps.
- Added: neither build may carry the time-budget note (so a build cut by the clock cannot quietly shrink what is
  compared); the line names how many default offers were compared and each pull's `ways()` time, and says
  "over the 8 s interactive budget" when it was (the 8 is read from `engine.ways`'s default, so it follows the
  engine).
- What it no longer claims: that the deferred search finishes inside 8 s. It never proved that honestly (it
  depended on the machine). That property belongs to the deadline job.
- What stays machine-dependent: the default build's second ways are bounded by `WAYS_BOX` (1.6 s from its start)
  whatever the budget, so a slow machine gives fewer default offers to compare; the line prints the count (7 offers
  for 7 lumps on the odd pull in every run below). The first way of every lump is bounded only by the 120 s
  ceiling. On a machine about twelve times slower than today the check fails, with the time in the message.

## Runs of the check

RUNS_GO_HERE

## Not checked

- Full mode (`run.py full`) was not run; its odd-pull replays go through `Box.judge`, which builds with the 8 s
  default budget and could be cut under load. Not changed, not run under load.
- A truly quiet machine: other agents ran throughout (the machine load is in each line of the log).
- Load spread over the whole machine: my load was 16 busy loops pinned to 8 CPUs, with the check pinned to the same
  8 (its engine worker inherited the mask: affinity 255 read on the worker process while it ran).
- The proposed engine change: not made, not tried.
- Sol's "stopped at the deadline" exit was not reproduced by me; my three 8-s runs all took the other exit.

## Commands

    python -B prometheus\tests\run.py quick --port 8803 --only engine-ways-deferred
    python -B prometheus\tests\ways_timing.py 3 8,120 both
    python -B prometheus\tests\ways_timing.py 3 8,120 odd --load 16 --mask FF
