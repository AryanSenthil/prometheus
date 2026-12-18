# Check of the self-check suite (job `selfcheck`)

Baseline: `python -B prometheus/tests/run.py quick --port 8775` on the real files: 19/20 passed in 91 s; the one failure is
`doors-refusal-has-do` (8 of 11 refusals have no `do`), as the builder said. So the suite exits 1 even unbroken; below, a
mutant counts as caught when a check other than `doors-refusal-has-do` failed.

Method: for each mutation a fresh copy of prometheus/, swarm/ and examples/ in `prometheus/scratch/mutants/<n>/`, one edit in
the copy, the copy's own suite run in quick mode on port 8775. Real files untouched. Outputs in `scratch/mutants/<n>.out.txt`.
Timings noisy (other builders running).

| # | Mutation (copy only) | Caught? | By |
|---|---|---|---|
| 1 | refused decision stays on the list (removed `s.log.pop()` in decide) | yes | `app-refusals` (list changed after a refused slider) |
| 2 | Origin check removed | yes | `safety` (foreign Origin: 200, expected 403) |
| 3 | text/plain bodies accepted | yes | `safety` (text/plain: 200, expected 415) |
| 4 | names not passed to the engine (`name` dropped in engine_decisions) | yes | `app-names-after-undo` (after undoing the second: slider-1, 2, 3) |
| 5 | caught-lump name book not written to session.json | yes | `app-restart-replay` (ring lump names renumbered after restart) |
| 6 | element id `view` removed from index.html | yes | `window-ids` |
| 7 | `ways=False` drops one lump (engine build) | yes | `engine-ways-deferred` (different lumps) and also `app-restart-replay` |
| 8 | set_step always answers "The cavity now opens at step N" (sentence only) | NO | nothing; all checks but the known one passed |
| 8b | set_step also forces the verdict `made = True` | yes | `app-refusals` (cavity step 1 before walls at 2 was accepted) |

## The one miss
Mutation 8 as worded (only the answer's sentence says "made") is not caught. `app-refusals` judges a refused step by
`recorded is False or 'error' in answer` and by the list staying the same; it never reads the sentence. The engine check
`engine-cavity-step` judges the engine, not the app's words. If the owner or an agent reads the sentence aloud, a wrong
"made" sentence over a correct list would pass. When the verdict itself is forced (8b), the suite does catch it.

## Other notes
- Mutation 7 shows the restart check also depends on lumps from `ways=False`, a good second net.
- Not tried: browser behaviour, JS beyond bracket balance (mutation 6 only tests a missing id, not broken script logic).
- Port 8775 left free; processes started by the suite were stopped by it.
