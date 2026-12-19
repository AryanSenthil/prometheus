# Independent graze check

Checker of job `graze` (branch `build/graze`, builder commits 407fc43 and 1dbe875, against `draft` d843d57). Codex Sol
started this check and stopped when its credits ran out; Claude continued it from Sol's probe file
(`prometheus/tests/check_graze.py`) and finished it on 18 December 2026. Nothing in the engine was changed.

Limits that apply to every number below: one machine, shared with other agents' jobs running at the same time, so
every time is indicative only and time-budget results can change with load. The baseline is `git archive draft`
extracted into a scratch folder, with this branch's `prometheus/tests/graze.py`, `check_graze.py` and
`prometheus/tests/parts/` copied in. "Branch" means the worktree at 1dbe875. All commands run from the worktree with
the project's Python and `-B`; ports 8790 and 8791 only.

## Claims of the builder, rerun

| Claim | Held? | Command | What it gave here |
|---|---|---|---|
| Cause: the cavity's fin dust makes the bite (0.025 mm / 1 mm / 0.025 mm); without it the bite is ~4e-6 mm | Held | `graze.py housing housing-big housing-drafted --diagnose` (Sol's run in this job) | with fins 0.025 / 1.0 / 0.025 mm, overlap 0.1501 / 0.3316 / 0.1635 mm³; bare 3.7e-6 / 6.3e-6 / 3.7e-6 mm, overlap 4.7e-5 / 1.4e-4 / 5.5e-4 mm³. Same as the report's table. |
| Three housings: the cavity is a piece, both halves move, strict passes | Held | `graze.py housing housing-big housing-drafted tilted graze --judge --proposals` | cavity 3,128,743.188 / 9,029,503.222 / 3,239,145.318 mm³, one move each; caught 11 / 11 / 42; strict ok, bite 0.0 mm, fill 0.0668 / 0.172 / 0.0919 mm³ |
| Housing build times 2.3 / 3.9 / 3.9 s | Not confirmed | same | 4.2 / 12.9 / 7.0 s, with four other engine processes running beside it. Load, not necessarily the code. |
| 11 of 11 proposals made, 5 freed whole, each replay passes strict | Held | same | 11/11 made, 5/11 freed whole; freed and left volumes equal the report's table to the third decimal; all 11 replays strict ok |
| Synthetic 0.34 mm graze is a 0.680 mm³ caught lump with its depth in both notes | Held | same (`graze`) | `caught-1 0.68 mm³ "The cavity grazes the part by 0.3400 mm here."`; obstructed variant: cavity unproved, 0 moves, "Move 1 bites caught-1 by 0.2500 mm"; export-refusal variant: cavity unproved, 0 moves, no caught entry |
| The three tilted crashes are fixed and pass strict | Held | same (`tilted`) | window-housing 3 caught, louvre-panel 10, skew-turned 2; all strict ok |
| Staged tilted set 21/21 strict, 22/22 solids with both halves | Held | `python -B incoming/resume-tilted.py` (stage-local, not in git) | `21/21 strict, 22 with both halves, 27.412 s` |
| Strict official 9/9 and Hard F 12/12 (halves) | Held | `run.py full --port 8790` | `9/9 strict pass; caught 15348.6 mm3`; `12/12 strict pass; caught 23227.5 mm3` (both equal to engine.md) |
| Hard G 24/24 halves, 141,406.6 mm³ | Held when run alone; failed once under load | scratch runner calling `checks_engine.run_cases('swarm/hard-parts/hard-g/cases.json', None, False, 'hard-g')` on each tree | First run, parallel with four other jobs: branch **2 of 24 failed** (`perfume-cap`, `perfume-cap-odd`: "0 cavities, exactly one is needed; 0 cores"), baseline 24/24, 141,406.6 mm³, at the same moment. Rerun of the two cases alone: both pass on both trees with identical lumps (2,817.8 + 176.9 and 4,750.7 + 131.4 + 33.1 mm³); engine time branch 5.63 / 4.99 s, baseline 5.37 / 4.89 s. See finding 4. |
| Official guess leaves 204.9 mm³ against 0.0 on both revisions | Held (pre-existing) | `run.py full --port 8790` | `9 cases pass strict but caught 204.9 mm3, engine.md says 0.0 mm3` |
| `engine-ways-deferred` partial on the odd pull is not the fix | Held | `run.py quick --port 8790 --only engine-ways-deferred`, alternating trees, 3 runs each | branch FAIL 3/3, baseline FAIL 3/3, all "box odd pull: ways() status is partial", 25 to 26 s each |

## The 20 app-backed checks (the builder could not run them)

`python -B prometheus/tests/run.py quick --port 8790`: **31/32 in 210.6 s**. All 20 app-backed checks passed
(app-flow, app-refusals, app-names-after-undo, app-restart-replay, app-angled-pull at a median 1.89 s against a 2.0 s
bound, doors-agree, doors-every-tool, doors-refusal-has-do, the seven safety checks, session-beside,
say-first-sentence, refusal-names, order-in-answers, direction-words, comment-saved). The one failure was
`engine-ways-deferred`, which fails the same way on the baseline (above). Sol's earlier partial quick run in this job
had failed app-restart-replay, app-angled-pull ("the app did not listen within 40 s") and doors-agree ("not worked
out within the time budget") while other runs loaded the machine; none of the three reproduced here.

`python -B prometheus/tests/run.py full --port 8790` (run while the probes, two Hard G runs and the app session below
loaded the machine): **29/32 in 448.6 s**. Failed: `app-angled-pull` ("caught after the pull [0.3, 0.2, -0.93]
returned lumps with no ways"), `doors-agree` ("slider on face 0 refused: This steel was not worked out within the
time budget") and `engine-official-guess` (204.9 mm³ against 0.0, the same on the baseline). Everything else passed,
including the other 18 app-backed checks, Hard F guess 12/12 (1,000.0 mm³ = engine.md) and `engine-ways-deferred`
(complete, five replays proved).

The two time-budget failures, rerun with only that pair, `run.py full --port 8791 --only app-angled-pull,doors-agree`:
alternating trees, two runs each.

| Run | app-angled-pull | doors-agree |
|---|---|---|
| branch 1 | PASS, median 1.43 s, slowest 10.97 s | FAIL, "slider on face 0 refused: … time budget", 33.6 s |
| baseline 1 | FAIL, lumps with no ways after [-0.6, 0.3, 0.74] | PASS, 8.8 s |
| branch 2 | FAIL, lumps with no ways after [-0.6, 0.3, 0.74] | PASS, 5.2 s |
| baseline 2 | PASS, median 1.35 s | PASS, 5.8 s |

`app-angled-pull` in full mode is flaky on both trees (branch 1 of 3, baseline 1 of 2), so it is not the fix.
`doors-agree` in full mode passed 1 of 3 on the branch (the full run, pair 1, pair 2) and 2 of 2 on the baseline. In
quick it passed on the branch. That leans against the branch but is too few runs to call: the coordinator should
run `run.py full --port <yours> --only app-angled-pull,doors-agree` five times per tree on a quiet machine.

The fix itself, through the app (branch app on 8791, fresh `--home`, `tool.py open_file`, `set_pull direction=+Z`,
`caught`; machine loaded by the runs above):

| Part | App answer | Pieces | Caught |
|---|---|---|---|
| housing.step | "Built in 4.75 s. 11 lumps caught, 4587.0 mm³." `caught`: "11 of 11 have a proved way out." | cavity +Z, core −Z | 11 lumps, the same volumes as the engine run |
| housing-big.step | "Built in 8.03 s. 2 lumps caught, 14869698.8 mm³." | **none** | 2 lumps of 7,391,247 and 7,478,452 mm³: both halves caught, the whole block red |
| housing-drafted.step | "Built in 16.37 s. 42 lumps caught, 4637.2 mm³." | cavity +Z, core −Z | 42 lumps |

## What the builder did not try

1. **A graze past the 1% recovery limit** (`check_graze.py limit`, a tab moved from the core into the cavity under a
   flat overhang). 0.34 mm tab, 0.0008% of the cavity: 0.680 mm³ lump, "grazes the part by 0.3400 mm", strict ok.
   2 mm tab, 0.0047%: 4.0 mm³ lump, "grazes the part by at least 1 mm" (the reach is capped at 1 mm), strict ok.
   20 mm tab, 4.4%: the old behaviour, the whole cavity (90,000 mm³) as one caught lump "Move 1 bites part by
   3.3333 mm", and strict fails "0 cavities, exactly one is needed". The report states the 1% limit; it holds as
   written.
2. **Fin dust on the core side** (`check_graze.py core`: the housing at −Z with the 0.0668 mm³ of fins put on the core
   instead of the cavity). The fin-free retry in `initial` only looks at the cavity, so it did not run (accepted
   omission 0.000 mm³); the graze isolation caught it instead: `caught-12 0.0128 mm³ "The core grazes the part by
   0.2759 mm here."`, core one move with the same note, strict ok. The unmodified engine at −Z gives both halves
   moving and 11 caught, strict ok.
3. **A real undercut thinner than the dust allowance** (`check_graze.py thin`: a 20 mm block with a blind slot from
   one side, 5 x w x 2 mm). w = 0.012 mm (above the 0.005 mm dust thickness): reported on both trees as `caught-1
   0.096 mm³`, strict ok. w = 0.003 mm (below it): the branch leaves the 0.024 mm³ of slot steel out of every body
   (recorded omission 0.024002 mm³, budget 0.0675 mm³), says nothing about it, and strict passes with fill
   0.024 mm³. The baseline on the same part returns the whole cavity caught (14,500.024 mm³, "Move 1 bites part by
   0.0250 mm") and strict fails. That steel is held (swept along ±Z it overlaps the part by 0.12 / 0.096 mm³), but a
   3 µm slot is below what the engine and the judge count as a lump, so this is not a hidden undercut; it is a silent
   omission (finding 2).
4. **A tilted housing** (`check_graze.py tilted`: housing.step turned 37° about (1, 2, 0.5), pulled along the turned
   Z). 18,924 triangles, build 5.8 s, both halves one move, 11 caught, strict ok (fill 0.0782 mm³, bite 0.0 mm).
5. **The hard parts** under `swarm/hard-parts/`: Hard F 12/12 in full (above). Hard G 24/24 alone, 22/24 once under
   load (above). Hard G guess was not run.

## Findings: what should change (nothing was changed here)

1. **The app hides a half's graze and its unproved state.** `App.summary` in `prometheus/app.py` passes each piece's
   name, role, `goes`, `by`, step and forms, but not `note` or `proof`. A cavity that "grazes the part by 0.34 mm"
   or is `proof='unproved'` with no moves reaches the agent only as an empty `goes`; the caught lump's own note does
   reach it through `caught`. The app should pass `note` and `proof` through, and `say` should name an unproved half.
   (App change; the builder was told not to touch `app.py`.)
2. **Omitted dust should be said.** When the fin-free cavity is accepted (`initial`) or `keep_dust` drops a remainder,
   the omitted volume (`Mold.omitted_dust`) goes nowhere. One sentence on the cavity, for example "0.067 mm³ of steel
   thinner than 0.005 mm is left out", keeps the truth visible at no cost.
3. **Past the 1% limit a graze still makes the whole half one caught lump**, the shape that looked like a crash to
   the tester. Returning the half as `unproved` with no moves and the biting steel as its own lump, as the obstructed
   case already does, would keep the mold readable. The wording "grazes ... by at least 1 mm" for a 2 mm bite might
   say "bites" above some depth.
4. **Time budget.** The fix adds a full proof pass (the fin-free retry) inside the build budget. On the isolated
   perfume-cap rerun the branch was 0.1 to 0.26 s slower than the baseline. Under load the budget ran out on the
   branch and both halves became caught steel (Hard G 2/24 and housing-big in the app: no pieces, 14.9 million mm³
   caught). The full-mode `doors-agree` slider refusal (branch 1 of 3 passes, baseline 2 of 2) may be the same cost.
   When the budget runs out, the halves should be returned unproved rather than caught; that belongs to the deadline
   job working on `worker.py` in parallel. The fin-free retry could also be skipped when its cost would not fit.
5. The fin-free retry covers the cavity only. The core case was caught by the graze isolation as a 0.0128 mm³ lump
   (finding 2 above): correct, but a tessellation fin now shows as a real caught lump; a matching core retry would
   remove it.

## Not checked

- The native window: how it draws a half with a graze note, an unproved half or a graze lump (no window was run).
- The tester's real insert (not on this machine), and any natural, non-synthetic graze through the app: the synthetic
  grazes are made by patching `Mold.halves` in-process, which cannot reach the app's separate engine process.
- Build times on a quiet machine; Hard G guess; housing-big through the app on a quiet machine.

## Probe file

`prometheus/tests/check_graze.py` holds the four probes (`limit`, `core`, `thin`, `tilted`); run
`python -B prometheus/tests/check_graze.py <probe>`. Sol's version passed results without `seconds` to the judge
and crashed in `engine.save`; this version supplies it.
