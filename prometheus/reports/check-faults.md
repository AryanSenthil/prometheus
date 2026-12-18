# check-faults: independent check of the engine's fixes for the second hard set

Run from the worktree `.swarm/b2/engine`, with the project Python. Nothing taken from the builder's report without a re-run. Timings are noisy: other builders share the machine, and `run.py` runs four builds at once.

## Verdict: holds, with the stated slowdown and one rule-of-proof change to note

- **Second hard set: 160/160 pass the strict judge** (`run.py`, 2 m 37 s, `summary.json` re-read: 160 rows, all `ok`, no problems). All 64 free-lump builds (the offered way taken as a decision) were made and pass: 64/64.
- Official nine and hard twelve, both modes (`regress.py official hard`): 9/9 and 12/12 pass in every mode. Caught totals: official halves **15348.6**, official guess 0.0, hard halves **23227.5**, hard guess **1000.0** mm3. These equal the targets.
- `tests/run.py quick` (port 8774): **19/20**. The only failure is `doors-refusal-has-do` (8 of 11 refusals have no "do"), the app's known fault, not the engine's.
- `swarm/judge/` is unchanged: `git status` shows nothing under it. `git diff HEAD --stat` touches only `prometheus/engine/{__init__,geometry,worker}.py` and `prometheus/reports/engine.md`.

## The eight faults, command by command

1. Bayonet steel missing: **gone.** `run.py --one bayonet-ring dec-0`: pass, fill 0.0002 mm3, bite 0.0026 mm (was 2.38 / 3.27 missing). `extra.py bayonet-one-radial` PASS. `run.py --one bayonet-ring guess`: pass, fill 0.0003, 0 caught.
2. Offered way refused when taken: **gone.** `run.py --one angled-bosses-odd free-caught-1`: made (slider-1 frees 378.3 mm3, 67.1 left) and passes. It now offers a different, smaller freeing figure than the 183.7 the old report quoted, and the offer and decision agree. All 64 offered ways were made when taken.
3. Lifter step: **gone.** `run.py --one lip-box dec-1`: lifter steps 1.57 mm (was 33.0) for the same 1527.6 mm3, and the note states the step. `extra.py lip-short-step` pass. `lip-box` guess now leaves 0 caught (was 1769) and passes. `lip-strip-auto` passes and makes four lifters.
4. Missed bayonet way: **gone.** `run.py --one bayonet-ring halves` passes with ways; `dec-0` frees 109.34 mm3 per slot with "The whole lump leaves this way".
5. Refusal notes: **fixed.** `run.py --one four-hooks dec-1` is still refused (numbered lifter at step 1 with the cavity in place), but the note now says it would run into the cavity by 2.12 mm, that "the order is what blocks it", and gives `{"kind":"order","piece":"cavity","step":0}`. The rows carry ids (d1... d4). `extra.py hooks-cavity-first` makes all four lifters. The note does not name an unmade piece. The groove-cap `cap-lifter-stepmm` lifter is still refused, but the note now says what it hits (cavity 1.18 mm, part 0.84 mm); I did not judge whether that wording is good enough.
6. Lump `at` points: **gone.** `atpoint.py` on `prometheus/demo/usecases/endcap/endcap.step` pull +Z: all 10 points inside their own steel (a 1 um cube around each is fully inside), outside: 0.
7. Slider forms: wording **fixed.** Window-housing's wall slider now reads "forms 1986 of the 1986 mm2" (grep over all result notes: no figure above the asked area). I did not re-check that faces 7, 8, 38, 39 are true contact.
8. Guess results change between runs: **not made the same, as the builder said.** My full run's guess total was 15070.42 mm3 caught, equal to the builder's 15,070 (not 18,633). Perfume-cap guess 275.0, thread-bore 482.3 mm3. This was one run only, so I did not see the run-to-run spread; the budget-bound cases (perfume 7.93 s, thread-bore 7.86 s) still run to the 8 s limit.

## Timings (in-process, cold first build, three repeats each, new engine vs HEAD engine, sequential)

| Part | ways=False HEAD / new | with ways HEAD / new |
|---|---|---|
| bayonet-ring | 0.52-0.58 / 0.73-0.78 | 2.44-2.54 / 2.47-2.52 |
| thread-bore | 0.12-0.13 / 0.13-0.14 | 3.75-3.85 / 4.64-4.71 |
| perfume-cap | 0.25-0.28 / 0.26-0.27 | 3.20-3.31 / 3.51-3.55 |
| angled-bosses | 0.17 / 0.17-0.18 | 3.70-3.77 / 4.64-4.72 |
| groove-cap | 0.07 / 0.07 | 0.88-0.91 / 1.08-1.10 |

So halves with ways=False are about equal, except bayonet-ring +40 % (about +0.2 s). Halves with ways are 1 to 25 % slower (thread-bore +22 %, angled-bosses +25 %, perfume-cap +9 %, bayonet-ring flat). That is in line with the builder's 18-19 % overall figures, so "no slower" is not met and the builder said so. Across the whole run, from `run.py`: fast 5.2 s, halves 38.3 s, guess 90.9 s summed over 24 cases, but four ran at once, so compare only to the HEAD figures above, not to the builder's totals.

## The diff (`git diff HEAD -- prometheus/engine`)

**Rules keyed on a file, case or part name: none found.** The only names in conditions are the piece names `'cavity'` and `'core'` and the kinds slider, lifter, pin, ejector (worker.py `settle`, `named`, `snapshot`). No part, case or file strings.

**Changes that make a proof weaker or skip work (named, for the owner to judge):**
- worker.py, `snapshot`, new `local` branch (about lines 326 to 384): when a new piece is made in quick mode, the cavity and core are re-proved only with the judge's prisms inside the box that changed (`P[need & inside]`, margin 0.05 mm), not the full half sweep; the rest of the half is assumed proved from before. The limit is `.02` there against `.01` for the other quick proofs (`amount > (.02 if local else limit)`). The full proof still runs at the end, and the 160/160 and 64/64 results are with it, so no failing build got through in these runs; but the quick check for a piece is looser than before and the proof for the rest of the half is skipped in quick mode.
- worker.py, `reach` and `judged`: a re-implementation of the judge's reach measure with the cap lowered from 1 mm to `1.25 * OPENING_LIMIT` (0.025 mm) and with the body's triangles clipped per 64 points. The comment says the pass/fail decision at 0.02 is the same. It is an approximation of the judge, not the judge. It is also applied to the pair proofs (`pair_proofs`, formerly `solids.bite`), so this is a replacement of the engine's own bite measure by a different one for ordering proofs. It makes proofs stricter in the sense of adding a reach test, not looser.
- geometry.py, `slight` (about lines 50 to 67): puts micrometre slivers whose shadow thickness is below `TOL` into the cavity, kept on the argument that it bites no deeper than its shadow ("on the round walls measured"). It is an assumed bound, not a proved one, and it applies only before the final proof.
- geometry.py, `touching` and `fins` (`FIN = 0.01`): triangles with steel thinner than 0.01 mm behind them no longer count as contact with the part. This lessens what blocks a lump; it is a threshold chosen by the builder, and it is skipped for `mask=True`.
- worker.py, `point_in`: looks only at the biggest 200 faces and accepts a chord under 0.05 mm only as a last choice. Affects the marked point only, not a proof.
- worker.py, `proposal`/offers: the share-cutting lifter search is skipped once a whole way is offered, and the lifter-whole offer is skipped for `finned` lumps. This is less search, not a weaker proof.
- geometry.py, `stepped_share`: `halvings=6` for a decision and 3 for offers; the step ladder is now cap/4, cap/2, cap with `cap` the lump depth plus 1 mm. The two end checks `depth(...) > TOL` are unchanged.

No tolerance constant (`TOL`, `.02`, strict limits) was raised globally; the `.02` in the `local` branch is the judge's limit and is the one looser number in a quick proof.

## Not checked

- Whether faces 7, 8, 38, 39 of window-housing really are steel contact (fault 7's geometry claim).
- Run-to-run spread of guess (one run); the builder's two identical runs were not repeated.
- The quality of the refusal wording beyond four-hooks and groove-cap, and whether any note names an unmade piece in every case.
- The 0.10 mm3 of chunky dust left on angled-bosses-odd (the builder says nothing owns it); not examined.
- Strict judge was not audited; the app window and ports 8765 were not used.
- The diff was read once; I did not re-prove the claim that slivers added to the cavity can never bite the part beyond what the final proof shows.

Housekeeping: after the runs I restored `swarm/hard-parts/hard-g/summary.json` (`git checkout`), removed `hard-g/out/` and the `log-*.txt` files my run created. `swarm/hard-parts/hard-f/out/` was untracked before I began and is not mine. A baseline copy of HEAD's engine for the timings is in my scratchpad, outside the repo.
