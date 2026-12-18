# Exact mold cavity grazes

## Plan

Reproduce the staged housing failures with the offline engine harness. Locate the steel and part faces in each collision, then test a correction against the same inputs. Where a localized collision remains, keep the cavity piece with an explicit proof status and report the caught steel and its depth separately. Compare the exact lumps and proposal results with the staged housing reference, then rerun the offline checks and strict judge cases. Investigate the three tilted failures after the housing work.

## Cause and correction

At +Z, the engine found the expected main undercuts before the opening proof. It also assigned some leftover tessellation fins to the cavity. It chose fins using `2 × projected area / projected perimeter`. That mean thickness can be small even when a fin crosses a rib well inside the part. Measuring the same exported cavity twice, with and without the fin assignment, isolated the cause without changing STEP tessellation or proof tolerances.

| Housing | Zero-based STEP faces near the largest overlaps | Original reported bite | Total swept overlap / tiny overlaps (mm³) | Bite without the fin assignment |
| --- | --- | ---: | ---: | ---: |
| Regular | Planes 90 and 111, near X 114.61–114.89, Y 39.96–68.00, Z 0–15 mm | 0.0250 mm | 0.150088 / 0.020546 | 0.00000373 mm |
| Big | Planes 67, 109 and 136, near X 136.54–136.80, Y 28.01–95.99, Z 0–15 mm | 1.0000 mm | 0.331549 / 0.084023 | 0.00000632 mm |
| Drafted | Planes 18 and 20 near X 114.61–114.89, Y 28.00–68.00, Z 0–15 mm | 0.0250 mm | 0.163453 / 0.032134 | 0.00000373 mm |

In this diagnostic, the regular and drafted hits included a sampled reach of 0.27589 mm into flat floor ribs. The engine capped the yes-or-no reach test at 0.025 mm. The big housing had a sampled reach of 0.26111 mm at the largest individual hits, but its combined collision volume from components under 0.001 mm³ exceeded the judge's 0.05 mm³ allowance. That branch returned the 1 mm sentinel before testing reach. Neither displayed value was a measured depth. The fin assignment added about 0.046, 0.116 and 0.070 mm³ to the exported regular, big and drafted cavities, respectively. Those thin pieces swept through more volume than they occupied at rest.

The correction reserves up to a quarter of the strict judge's fill allowance for sub-threshold dust that the mold can leave out, shared across construction and successive cuts. Larger dust volumes still use the existing candidate selection and opening proof. For a localized residual collision, the engine traces the sweep intersection back to the original steel, then accepts the opening only if a fresh export and proof clear it with that steel held in place. The piece and caught steel carry the graze note. The remaining half displays as unproved and carries no move if it is still blocked. If the split cannot be exported, the unsplit half likewise displays as unproved and gives the export reason. The recovery is limited to a source cut of at most 1% of the half's volume.

Reproduce the fin-on and fin-off collision measurements with `python -B prometheus/tests/graze.py housing housing-big housing-drafted --diagnose`. The diagnostic extracts the bare cavity from the same part shadows, then uses the exported meshes and the same obstacle-filtered judge prisms for both versions. Face IDs use the original STEP reader order and were matched to the overlap by nearest surface distance.

## Measurements

One `engine.build` per part at +Z with a 120 s budget and ways off in each timed series. Each series started in a fresh interpreter and used the same sequence. The baseline archive ran with an empty STEP cache and the corrected run used a populated disk cache. Build times exclude STEP reads. The worker can stay warm across parts. These runs were sequential with no other job commands running here.

| Housing | Triangles | Before (s) | Before cavity caught (mm³) | After (s) | After cavity piece (mm³) | After cavities and cores | Exact caught count |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Regular | 18,924 | 8.108 | 3,128,743.25 | 2.262 | 3,128,743.19 | Both clear | 11 |
| Big | 34,980 | 23.539 | 9,029,503.39 | 3.864 | 9,029,503.22 | Both clear | 11 |
| Drafted | 45,020 | 17.677 | 3,239,145.41 | 3.945 | 3,239,145.32 | Both clear | 42 |

The drafted housing already had 42 ordinary caught lumps in the baseline, plus the rejected cavity. Its 31 smallest catches total 50.170 mm³ in both runs. Sweeping the largest two of those extra catches by themselves along +Z and −Z against the exported part confirmed that each is held in both directions in the mesh. The 22.077 mm³ catch bit by 0.623 and 0.458 mm, and the 14.767 mm³ catch by 0.500 and 0.457 mm. Both rest on downward-facing planes near the housing floor, including STEP face 422. The regular housing is the fixture with the staged 11-entry reference. The drafted housing still has 42 catches after the fix.

## Regular housing proposals

The staged legend supplied the feature descriptions, rough volumes, directions and kinds. It supplied no coordinates or lifter steps, so the harness used an interior point of each corresponding exact lump and let the engine find the lifter steps. The matching among similar snap ledges is inferred. Each decision ran independently on the same warm +Z geometry with a 120 s budget and ways off. The baseline made 0 of 11 and cited the stationary cavity in all 11 refusals. Corrected replays made 11 of 11 pieces and completely freed 5 lumps. In the other 6 cases the engine found a clear run for a share of the target and identified the part as the obstacle for the remainder. The strict judge passed all 11 corrected replays independently.

The baseline replay used a local archive of `d843d57`, with this job's `prometheus/tests/graze.py` and its `parts` fixtures copied in. The command in that tree was `python -B prometheus/tests/graze.py housing housing-big housing-drafted --proposals`.

| Draft | Feature | Draft mm³ | Exact lump | Exact mm³ | Frees mm³ | Stays caught mm³ |
| --- | --- | ---: | --- | ---: | ---: | ---: |
| 01 | −X window | 1,006 | caught-1 | 960.000 | 960.000 | 0 |
| 02 | +Y hole joined to snap ledge | 429 | caught-2 | 479.880 | 442.644 | 37.236 |
| 03 | +Y hole joined to snap ledge | 417 | caught-3 | 455.949 | 431.272 | 24.678 |
| 04 | −Y snap ledge | 365 | caught-4 | 423.425 | 177.191 | 246.234 |
| 05 | −Y snap ledge | 353 | caught-6 | 423.425 | 392.237 | 31.188 |
| 06 | +Y snap ledge | 347 | caught-5 | 423.425 | 177.191 | 246.234 |
| 07 | +Y snap ledge, lifter | 345 | caught-9 | 399.494 | 399.494 | 0 |
| 08 | −Y snap ledge | 342 | caught-7 | 399.494 | 371.272 | 28.222 |
| 09 | −Y snap ledge, lifter | 340 | caught-8 | 399.494 | 399.494 | 0 |
| 10 | +X USB-like slot | 157 | caught-10 | 166.000 | 166.000 | 0 |
| 11 | +Y hole | 55 | caught-11 | 56.455 | 56.455 | 0 |

## Tilted parts

The three crashes originated in the caught-steel list. Rebuilding each internal half and testing each catch's STL export in isolation found four phantom shells of 4–6 triangles, with signed volumes between about −4 × 10⁻²⁶ and 2 × 10⁻²⁶ mm³. The shell volume sum about the mold's center overestimated their volume enough to pass the first thickness filter. At float32 precision, they collapsed or failed to close. The lump filter now confirms positive volume and thickness after constructing each candidate. In one corrected offline pass, all 22 staged solids returned both halves across 21 cases. A separate strict run with the three failing fixtures passed 3/3. `window-housing`, `louvre-panel` and `skew-turned` returned 3, 10 and 2 caught lumps, respectively, in 0.309, 0.113 and 0.350 s of engine time. Reproduce with `python -B prometheus/tests/graze.py tilted --judge`.

## Verification

`python -B prometheus/tests/graze.py housing housing-big housing-drafted --judge --proposals` builds and judges the three housings, then checks each decision independently. The strict judge passed all three base exports with both halves. `python -B prometheus/tests/graze.py graze` verifies a synthetic cavity under a flat overhang. The repair isolates 0.680 mm³ of caught steel and reports “The cavity grazes the part by 0.3400 mm here.” The strict judge passes the rest of the opening with that steel held. This test starts with a synthetic mesh, so the judge skips STEP comparison for it.

One process per case and per mode, ways and guesses as driven by the normal CLI and the strict judge. Use `python -B prometheus/tests/run.py full --port 8790 --only engine-official-halves,engine-official-guess,engine-hard-halves,engine-hard-guess,engine-wall-sliders,engine-cavity-step,engine-names,engine-ways-deferred`. For Hard G, call `checks_engine.run_cases('swarm/hard-parts/hard-g/cases.json', None, guess, 'hard-g')` with both values of `guess` and `prometheus/tests` on the Python import path.

| Strict cases | Baseline passes | Corrected passes | Baseline caught (mm³) | Corrected caught (mm³) |
| --- | ---: | ---: | ---: | ---: |
| Official halves | 9/9 | 9/9 | 15,348.6 | 15,348.6 |
| Official guess | 9/9 | 9/9 | 0.0 | 0.0 |
| Hard F halves | 12/12 | 12/12 | 23,227.5 | 23,227.5 |
| Hard F guess | 12/12 | 12/12 | 1,000.0 | 1,000.0 |
| Hard G halves | 24/24 | 24/24 | 141,406.6 | 141,406.6 |
| Hard G guess | 24/24 | 24/24 | 16,131.6 | 16,024.5 |

Guess uses a fixed time budget. The Hard G guess totals are one pass on each revision. The three full decision checks for wall sliders, cavity order and names passed on both revisions. The full offline engine suite under load passed 7/8 on both revisions, with `engine-ways-deferred` returning partial on the odd pull. Run alone with `full --port 8790 --only engine-ways-deferred`, it passed on both revisions in 43.8 s and 41.9 s. Each isolated run proved five replays.

The corrected quick offline selection passed 12/12 in 60.6 s. The same selection in full mode passed 11/12 in 106.6 s, with deferred ways returning partial again on the odd pull. It includes the eight `engine-*` checks, `window-ids`, `window-files`, `window-scripts` and `safety-request-paths`. The other 20 checks in quick and full require the app. They were left for the coordinator per the no-server instruction. The native window, the tester's customer insert and recovery on other real grazes were outside this verification.

The app-backed checks still pending are `app-flow`, `app-refusals`, `app-names-after-undo`, `app-restart-replay`, `app-angled-pull`, `doors-agree`, `doors-every-tool`, `doors-refusal-has-do`, `safety`, `safety-network-paths`, `safety-big-part`, `safety-hostile-sessions`, `safety-bridge`, `safety-small-doors`, `session-beside`, `say-first-sentence`, `refusal-names`, `order-in-answers`, `direction-words` and `comment-saved`.

The two engine edits are in `geometry.py` and the proof and caught-output portions of `worker.py`. In `initial`, the checkpoint follows the geometric recovery so a failed provisional half does not publish before the split is checked. The worker's request loop and deadline settings were left to the deadline job.

Git refused to stage the first report with `index.lock: Permission denied` because the linked worktree's Git metadata is outside the writable root. The worktree files contain the changes.
