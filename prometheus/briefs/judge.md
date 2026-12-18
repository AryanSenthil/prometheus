# Brief: the judge (id `judge`)

Read `swarm/CONTRACT.md`, then `prometheus/CONTRACT.md`. You own `swarm/judge/` and nothing else. Your report goes to `prometheus/reports/judge.md`.

The judge is what makes every number in this project mean something. In round 1 an agent attacked it: 17 of 38 tampered results got through. The same agent wrote a stricter judge, `swarm/hard-parts/hard-f/strict.py`, which stops 37. Read `swarm/reports/hard-f.md` in full; it lists every hole and what was fixed.

## What to do

1. **Make the stricter judge the judge of record.** Put it in `swarm/judge/strict.py` with the same two commands as `judge.py` (`check <result-folder>`, `run <engine-folder> [case ...]`). It must stand alone inside `swarm/judge/`: today it needs `make_parts.py` from the hard-parts folder to re-mesh the part from the STEP file.
2. **Close the hole it leaves open**: roles are not checked. For `prometheus-mold-3` results: exactly one `cavity` and one `core`, each with one move, along the pull and against it; a `slider` has one move; a `lifter` has two, the second along the pull axis either way; an `ejector` has one. A round 1 result (`prometheus-mold-2`, where a steep slider was called `pin`) must still be judged, with `pin` read as `slider`. The new fields in the contract (`by`, `as_decision`, `ways`, `decisions`, `at`, `leaves_with`) must not make it fail.
3. **Do not change what `judge.py` and `solids.py` do.** Engines import `solids.py`. Add; do not alter.
4. **Settle the film question.** The free-f1 engine's report (`swarm/reports/free-f1.md`) says strict check F fails four turned parts on overlaps of 0.000 to 0.010 mm3, which it believes are films a millionth of a millimetre thick between two flush bodies. Reproduce it, measure how deep the overlap really goes, and decide. Loosen a check only when a measurement shows the thing it flags is not real, write the measurement down, and afterwards run every saved cheat again to show none got through because of it.

## Checks to run and put in your report, as tables

- All 38 saved cheats (`swarm/hard-parts/hard-f/cheats/`, `cheats.py`): how many the new judge stops. The target is all of them except the 0.005 mm overlap that the rules allow.
- Honest results: the reference engine on the nine official cases and the twelve hard ones, and both finalist engines (`swarm/engines/free-f1`, `swarm/engines/solids-a1`) on the same. For every honest result that fails, say whether the fault is real (with the measurement) or the judge's.
- Seconds per case. It should stay near three.
- Bad input (unclosed mesh, NaN, missing file, empty parts list) gives a failing verdict with a reason, never a crash.

Say plainly what you did not check.
