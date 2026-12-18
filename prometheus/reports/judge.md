# Judge report (round 2)

**Files** (all in `swarm/judge/`): `strict.py` is the judge of record, with `check <result-folder> [job.json]` and `run <engine-folder> [case ...]`. It stands alone: it imports only `solids.py`, and re-meshes the part from the STEP file itself. `judge.py` and `solids.py` are untouched (git shows no change). Added: `cheat_run.py` (runs every saved cheat plus 28 new ones against it), `cheats_extra.py`, and `scratch/` (outputs and the measurement scripts `film.py`, `film2.py`, `honest.py`).

## What it checks
Everything `judge.py` checked, plus: A sane numbers and names, job's parts and pull; B no crash, any failure is a verdict with a reason; C part re-meshed from the STEP; D block is one convex lump; E fill by geometry; F depth of overlaps and bites inside the other body; and **G roles** (new): exactly one cavity, one core, each one move along / against the pull; slider 1 move; lifter 2 moves with the second along the pull axis either way; ejector 1 move. In `prometheus-mold-2`, `pin` is read as `slider`; in `-3` it is refused. The new fields (`by`, `as_decision`, `ways`, `decisions`, `at`, `leaves_with`, `mm3`) are ignored (tested: honest results with all of them pass). `run` keeps the job in memory, so an engine cannot rewrite what it was asked; `check` with no job file says `unverified` and skips C and the job comparison.

## Cheats
| Set | Runs | Stopped | Allowed |
|---|---|---|---|
| 38 saved cheats (`hard-f/cheats.py`) | 38 | 37 | 1 (overlap 0.005 mm, allowed by the 0.01 rule) |
| New: roles (two cavities, no core, core along pull, cavity against pull, extra moves, lifter leaving sideways, unknown role, `pin` in mold-3, unknown format, pull changed), bad input (missing file, garbage mesh, not JSON, no mold.json, empty parts, NaN pull, part not an object, pieces a string, move a number, length as text), needle-farm (1600 needles under the sliver limit) | 26 | 26 | 0 |
| Honest result with every new mold-3 field | 2 | 0 | 2 pass, as they should |

The old judge let through 10 kinds (carve-block, fatten-part, ghost-comb, hide-lumps on the thin rib, huge-block, huge-first-step, lie-about-roles, no-parts, phantom-volume, zero-direction). All are stopped. Bad input always gives `ok: false` with a reason, never a crash.

## The film question: it is real, and it is not an overlap
Reproduced: with no sliver filter, the reach check fails honest results. Measured on 12 honest results (5,383 overlap and bite lumps, every pair at rest and every move):
- 26 lumps are flagged (reach 0.015 to 0.193 mm). The largest has volume 3.3e-4 mm3, and 2 x volume / area of at most 1.4e-5 mm: a sheet 14 millionths of a mm thick over up to 1,970 mm2. A few points on its edge sit up to 0.19 mm from the other body's surface: the film has thin tongues that run into the neighbour (independent sampling of the surface agreed on the worst one: 0.084 vs 0.087 mm), but a tongue like that adds nothing measurable of volume. I did not find a real overlap behind any of them.
- It is not the free-f1 engine's fault: with no filter the **reference** engine fails 4 of its 21 results (skew, skew-turned, blind-compound-turned, hole-45-turned), free-f1 fails 3 and solids-a1 fails 1, all on lumps of 0.001 mm3 or less in total.
- Every lump of 0.001 mm3 or more (276 of them) reaches at most 0.0069 mm and is at most 0.0023 mm thick, under the 0.01 and 0.02 limits.

Decision: lumps under **0.001 mm3** are not measured for reach (the hard-f proposal used 0.005; I tightened it five-fold, which is 3x above the largest film). Closing the hole this opens, the lumps ignored between one pair (or one move and one obstacle) may add up to at most 0.05 mm3 (honest worst: 0.0083), else it fails with a "many tiny slivers" reason; a test cheat (1600 needles of 0.014 mm, 0.15 mm3 in all) is stopped by it. The judge's own depth rule (2 x volume / area, no filter) still applies to every lump. After the change all 38 saved cheats and the 28 new ones were run again (table above): none got through because of it.

## Honest results (final judge, all with job and STEP check)
| Engine | Official 9 | Hard 12 | Still caught | Build seconds per case |
|---|---|---|---|---|
| reference | 9/9 pass | 12/12 pass | 38,576 mm3 over 21 results (frees nothing) | 1.9 to 2.9 |
| free-f1 | 9/9 pass | 12/12 pass | 1,000 mm3 (the sealed pocket only) | 1.7 to 2.9 |
| solids-a1 | 9/9 pass | 12/12 pass | 1,000 mm3 (the sealed pocket only) | 1.4 to 4.7 (ring) |

No honest result fails, so there is no fault to assign to an engine or to the judge. Both finalists' lifters have exactly two moves and passed the roles check. Judging time (not build time): 0.0 to 1 s for most, 2 to 9 s for the turned skew and spout parts, 15 s worst (free-f1 spout-turned, machine busy). That is 5 to 10 times `judge.py` (1.1 s on the same case); most of it is the reach test. Hostile results are cut off: once a part already fails and measuring has taken 20 s it stops, and 240 s is a hard ceiling. The slowest cheats (ghost-comb 100 to 144 s, needle-farm 103 s) are this.

## Not checked
- Roles are checked from the numbers and sweeps, not from the geometry's meaning: a piece called a lifter that is really a slider-shaped lump passes if it moves like a lifter and does not bite.
- `caught[].mm3`, `ways` and `decisions` are not verified against the meshes; they are ignored. `as_decision` is not replayed.
- The 0.001 and 0.05 limits come from 12 honest results of three engines and a handful of parts; a different engine or very curved part might need a re-measure. Reach is sampled (1,500 points plus every corner per lump), so a tiny deep spike between sample points can be missed; the volume and thickness rules still apply.
- No engine written after round 1 was run, nor the new `prometheus.engine`. Not tried: STEP files with several solids per compound beyond `three-parts` and `pair`, huge meshes (judging cost grows with pieces squared), and the case that a part's solid index differs from the engine's.
- Hard-part answers (right / two halves) are still `run_engine.py`'s, not the judge's. The saved hard-part results live in `swarm/hard-parts/hard-f/out/` (made by the brief's run command).
