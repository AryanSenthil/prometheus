# hard-f report: hard test parts, and breaking the judge

Work lives in `swarm/hard-parts/hard-f/`. Finished by a second agent: the first ran out of usage and left no report.

## What exists
- 11 STEP files and 12 cases (`cases.json`), each with an answer: pieces by role, fewest side actions, direction where forced, caught volume, and the caught volume an engine with only a cavity and a core must leave (`two_halves_mm3`).
- `run_engine.py <engine-folder>` runs any engine, judges it with the real judge, and compares with the answers. `out/reference/` holds the reference engine's results.
- `cheats.py` (38 tampering attempts, `cheats/results.json`), `strict.py` (a stricter judge, proposed, the real one is untouched), `check_strict.py`.

## The twelve cases
| Case | A correct engine must produce | Caught |
|---|---|---|
| hole-15 | cavity, core, 1 slider along a hole 15 deg off the wall normal | 0 (reference leaves 156) |
| hole-45-turned | same, hole 45 deg from the pull, part turned in space | 0 (213) |
| lip-cup | cavity, core, at least 4 two-move (inward then up) pieces under the rim lip | 0 (16588) |
| groove-post | cavity, core, 2 sliders square to the post | 0 (961) |
| snap-hook | cavity, core, 1 lifter (sideways at least 2 mm, then up) | 0 (320) |
| closed-pocket | cavity, core only; the sealed 1000 mm3 hollow stays caught | 1000 exactly |
| tilt-hole-square | cavity, core, 1 pin along the hole, 30 deg from the pull | 0 (12.7) |
| tilt-hole-along | same file pulled along the hole: cavity, core, nothing else | 0 |
| t-slot | cavity, core, 1 slider along the slot (two is fine) | 0 (2000) |
| blind-compound-turned | cavity, core, 1 slider out of the blind hole mouth, one way only | 0 (704) |
| thin-rib | cavity, core, 1 tiny pin (0.038 mm3 plug) through a 0.3 mm rib; dropping the plug silently is wrong | 0 |
| three-parts | three parts, own pulls: a lifter, two sliders, nothing | 0 |

The reference engine passes the judge on all twelve and leaves exactly the "two halves" figure, so every part loads and the figures agree with an independent run (e.g. 155.9 vs 156.1, 12.707 vs 12.703, 702.8 vs 703.7).

## Cheats that got through the real judge (17 of 38 runs passed, 10 kinds; 5 more crashed the judge)
Grouped by cause, with the one-line fix (all built into `strict.py`):
1. **Fill compares sums of volumes, with an allowance that grows with the block.** huge-block (a huge block hides the lumps), phantom-volume (a self-folding extra mesh pads the sum), hide-lumps on a tiny lump (thin-rib 0.038 mm3). Fix: fill by geometry, block minus everything must leave nothing thicker than 0.01 mm.
2. **Block and part are never checked against anything.** carve-block (hide the lumps, cut their shape out of the block), fatten-part (weld lumps onto part.stl). Fix: block must equal its convex hull; re-mesh the part from the STEP and compare it with part.stl.
3. **Move numbers are not validated.** zero-direction, huge-first-step (1e300 mm), no-parts (an empty mold.json passes with 0 caught). Fix: reject zero or non-finite directions, absurd lengths, and an empty or incomplete parts list (compare with the job).
4. **Bite depth is 2 x volume / area, so a thin sheet looks shallow.** ghost-comb (lump sliced into 0.015 mm sheets dealt into two pieces that "slide out"). Fix: also measure how deep the overlap reaches inside the obstacle.
5. **Crashes instead of a failing verdict.** unclosed-mesh, same-names, NaN and Infinity lengths take the whole scoreboard down. Fix: wrap in try/except and fail that result; reject NaN/Infinity when reading JSON; require unique names.
6. **Roles are never checked.** lie-about-roles (cavity called a lifter, core a pin) passes, and this is NOT closed by strict.py. Fix still to write: a cavity and a core must each exist once and move along the pull; slider/pin/lifter must match their moves (1 move, 2 moves).
Caught correctly by the real judge: hiding big lumps, relabelling as slider (along or across the pull, or listed first), welding onto the cavity, shrinking, overlap 0.05 mm, cavity sideways, backwards steps. Overlap of 0.005 mm passes by design (the stated 0.01 mm allowance).

## strict.py
Found half done. Running `check_strict.py` first gave 16/21 honest results passing: the new depth check flagged mesh noise (slivers under 0.005 mm3 between two faceted curves, depth up to 0.28 mm) on skew, skew-turned, pair, blind-compound-turned and hole-45-turned. I fixed it: overlap pieces under 0.005 mm3 are ignored in the depth check (`MIN_SLIVER`). After the fix, those five pass (re-run on just them), and strict.py on all 38 saved cheats stops 37 and passes only lie-about-roles and the allowed 0.005 overlap. I did not re-run all 21 honest results after the fix, only the five that failed; the other 16 passed before, and the change can only make the check more lenient. Before the fix the stricter judge was slow (up to 108 s on one case); after it, a case takes under 3 s.
The first agent's `answer-key/` reference in check_strict.py had no folder behind it. I did not finish it (hand-building working movers for even the easy cases needs real geometry work), and removed the reference. The closed-pocket and tilt-hole-along cases already have a trivially correct answer (the reference engine's own output), so those two are proved reachable; the rest are argued, not built. check_strict.py now also takes case names to run just those.
**Safe to adopt: yes, with the roles check added.** It is a drop-in (calls the real judge first) but it has not been tried on a real engine's output beyond the reference.

## Answer spot-check (reasoned, not built)
I re-derived the geometry of all twelve: trapped volumes (e.g. pi*r^2*3/cos(angle), 2*10*16, 2*5*5*40, 30^3 minus 10^3 hollow) and the claim that each plug has steel on both sides. All hold. Doubts:
- **lip-cup "at least 4"**: right for pieces that make one sideways step then one lift. An engine with three-move pieces could use fewer, and `run_engine.py` would then print "WRONG?". Treat that as "look", not "fail".
- **snap-hook**: "walls all round" is loose. The lifter can step into the space the core leaves, but a single straight move still cannot work, so one lifter stands.
- **thin-rib**: demanding a 0.038 mm3 pin is harsh. Listing it as caught is also honest (the verdict then says "two halves").
- tilt-hole-square caught figure comes from a numeric integral (tolerance 3%).

## Not checked
Any engine other than reference (the coordinator is running others). That a hand-built pin for thin-rib or a lifter for lip-cup is accepted by the judge. Speed of strict.py on large engine outputs with many pieces (pairwise overlap tests grow with the square of piece count). One cheat run per kind on the ring and pocket parts only.
