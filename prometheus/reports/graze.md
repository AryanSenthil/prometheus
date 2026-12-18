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

The correction reserves up to a quarter of the strict judge's fill allowance for sub-threshold dust that the mold can leave out, shared across construction and successive cuts. Larger dust volumes still use the existing candidate selection and opening proof. For a localized residual collision, the engine traces the sweep intersection back to the original steel, then accepts the opening only if a fresh export and proof clear it with that steel held in place. The piece and caught steel carry the graze note. A half that remains blocked is returned with an unproved status and zero moves. If the split cannot be exported, the unsplit half gets the same status and the note gives the export reason. The recovery is limited to a source cut of at most 1% of the half's volume.

Reproduce the fin-on and fin-off collision measurements with `python -B prometheus/tests/graze.py housing housing-big housing-drafted --diagnose`. The diagnostic extracts the bare cavity from the same part shadows, then uses the exported meshes and the same obstacle-filtered judge prisms for both versions. Face IDs use the original STEP reader order and were matched to the overlap by nearest surface distance. The resumed diagnostic used cached STEP meshes and one sweep per cavity form at +Z. It reproduced the proof values and measured bare-cavity overlap volumes of 0.0000474, 0.0001443 and 0.0005499 mm³, respectively.

## Housing measurements

One `engine.build` per part at +Z with a 120 s budget and ways off in each timed series. Each series started in a fresh interpreter and used the same sequence. The baseline archive ran with an empty STEP cache and the corrected run used a populated disk cache. Build times exclude STEP reads. The worker can stay warm across parts. These runs were sequential with no other job commands running here.

| Housing | Triangles | Before (s) | Before cavity caught (mm³) | After (s) | After cavity piece (mm³) | After cavities and cores | Exact caught count |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| Regular | 18,924 | 8.108 | 3,128,743.25 | 2.262 | 3,128,743.19 | Both clear | 11 |
| Big | 34,980 | 23.539 | 9,029,503.39 | 3.864 | 9,029,503.22 | Both clear | 11 |
| Drafted | 45,020 | 17.677 | 3,239,145.41 | 3.945 | 3,239,145.32 | Both clear | 42 |

The drafted housing already had 42 ordinary caught lumps in the baseline, plus the rejected cavity. Its 31 smallest catches total 50.170 mm³ in both runs. Sweeping the largest two of those extra catches by themselves along +Z and −Z against the exported part confirmed that each is held in both directions in the mesh. The 22.077 mm³ catch bit by 0.623 and 0.458 mm, and the 14.767 mm³ catch by 0.500 and 0.457 mm. Both rest on downward-facing planes near the housing floor, including STEP face 422. The regular housing is the fixture with the staged 11-entry reference. The drafted housing still has 42 catches after the fix.

The baseline cavity notes were “Move 1 bites part by 0.0250 mm.” on the regular and drafted housings and “Move 1 bites part by 1.0000 mm.” on the big housing. The corrected exports gave each half one opening move, with no refusal or graze note. The housing and tilted harness now requires both halves to have moves even in judge mode, since the strict judge also accepts a mold that retains caught steel.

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

The feature groups also appear in the other two meshes. These are volumes in mm³ from the same +Z builds, grouped by the exported interior-point locations. The last row covers only the standalone hole.

| Feature group | Regular | Big | Drafted |
| --- | ---: | ---: | ---: |
| −X window | 960.000 | 960.000 | 960.000 |
| Two +Y holes joined to ledges | 455.949–479.880 | 455.951 each | 455.949–479.880 |
| Six standalone ledges | 399.494–423.425 | 399.494–399.496 | 399.494–423.425 |
| +X slot | 166.000 | 160.000 | 166.000 |
| Standalone +Y hole | 56.455 | 56.455 | 56.455 |

## Tilted parts

The three crashes originated in the caught-steel list. Rebuilding each internal half and testing each catch's STL export in isolation found four phantom shells of 4–6 triangles, with signed volumes between about −4 × 10⁻²⁶ and 2 × 10⁻²⁶ mm³. The shell volume sum about the mold's center overestimated their volume enough to pass the first thickness filter. At float32 precision, they collapsed or failed to close. The lump filter now confirms positive volume and thickness after constructing each candidate.

The direct baseline snapshot probe reproduced all three exceptions. Two corrected worker runs with ways off and a 60 s budget passed strict judging on all three fixtures. Reproduce using `python -B prometheus/tests/graze.py tilted --judge`. The later judge pass checked two moves on each fixture.

| Tilted fixture | Baseline exception | Corrected caught lumps | Corrected seconds, first / resumed |
| --- | --- | ---: | ---: |
| Window housing | `ManifoldError: Not manifold` | 3 | 0.309 / 0.419 |
| Louvre panel | `ValueError: Mesh does not close at STL precision.` | 10 | 0.113 / 0.148 |
| Skew turned | `ValueError: Mesh does not close at STL precision.` | 2 | 0.350 / 0.429 |

The first offline pass over the full staged set returned both halves on all 22 solids across 21 cases. After the restart, the stage-local `python -B incoming/resume-tilted.py` ran all 21 cases serially with ways off, a 60 s build budget and no decisions. It finished in 21.816 s, passed 21/21 strict and again gave both halves opening moves on 22/22 solids. The same probe with `--baseline` reproduced the exceptions above using the archived engine and the three failing solids.

## Focused verification

`python -B prometheus/tests/graze.py housing housing-big housing-drafted tilted graze --judge --proposals` passed after the restart. The run used a populated STEP cache and the same serial process and build options as above. Regular, big and drafted took 2.839, 7.724 and 4.746 s in the engine, with the same cavity and caught volumes as before the restart. The judge checked two moves on each, reported overlap and bite both as 0.0000 mm to four decimal places, and measured fill differences of 0.0668, 0.1720 and 0.0919 mm³, respectively. The 11 regular housing proposals again passed independently, taking 0.088–0.612 s each on the warm geometry.

`python -B prometheus/tests/graze.py graze` verifies a synthetic cavity under a flat overhang. The repair isolates 0.680 mm³ of caught steel and reports “The cavity grazes the part by 0.3400 mm here.” The strict judge passes both half moves with that steel held. The test uses a synthetic mesh, so the judge skips STEP comparison. Two additional variants check that the cavity carries an unproved status and has zero moves when an obstacle remains or the cut cannot be exported as closed steel. In the obstructed variant two catches remain, including the 0.680 mm³ graze. The export refusal variant returns zero caught entries.

## Offline suites

The CLI starts a fresh process per case and mode. The standard runner builds and judges up to three cases concurrently. These are the first complete baseline and corrected strict runs. For Hard G, call `checks_engine.run_cases('swarm/hard-parts/hard-g/cases.json', None, guess, 'hard-g')` with both values of `guess` and `prometheus/tests` on the Python import path.

```powershell
$offline = 'window-ids,window-files,window-scripts,safety-request-paths,engine-official-halves,engine-official-guess,engine-hard-halves,engine-hard-guess,engine-wall-sliders,engine-cavity-step,engine-names,engine-ways-deferred'
python -B prometheus/tests/run.py quick --port 8790 --only $offline
python -B prometheus/tests/run.py full --port 8790 --only $offline
```

| Strict cases | Baseline passes | Corrected passes | Baseline caught (mm³) | Corrected caught (mm³) |
| --- | ---: | ---: | ---: | ---: |
| Official halves | 9/9 | 9/9 | 15,348.6 | 15,348.6 |
| Official guess | 9/9 | 9/9 | 0.0 | 0.0 |
| Hard F halves | 12/12 | 12/12 | 23,227.5 | 23,227.5 |
| Hard F guess | 12/12 | 12/12 | 1,000.0 | 1,000.0 |
| Hard G halves | 24/24 | 24/24 | 141,406.6 | 141,406.6 |
| Hard G guess | 24/24 | 24/24 | 16,131.6 | 16,024.5 |

Guess uses a fixed time budget. On the resumed Hard G run, the judge again passed 24/24 in each mode. Halves took 34.427 s across all cases and returned the same 141,406.6 mm³ of caught steel. Corrected guess took 50.450 s and left 16,605.4 mm³ caught. The archived baseline, rerun against the same Hard G inputs, took 56.916 s and passed 24/24 with 16,131.6 mm³ caught. The corrected totals of 16,024.5 and 16,605.4 mm³ straddle that baseline. These runs establish strict geometry passes and leave the effect on guessed caught volume inconclusive.

The three full decision checks for wall sliders, cavity order and names passed on both revisions. The first engine-only full run under load passed 7/8 on both revisions, with `engine-ways-deferred` returning partial on the odd pull. The baseline passed all 8/8 in a separate 132.6 s run. Earlier isolated runs of `full --port 8790 --only engine-ways-deferred` passed in 43.8 s on the baseline and 41.9 s on the corrected branch, each proving five replays.

The corrected quick offline selection passed 12/12 in 60.6 s before the restart and 12/12 in 58.4 s after it. The first full offline selection passed 11/12 in 106.6 s, with deferred ways partial on the odd pull. The resumed full selection passed 10/12 in 104.0 s. Deferred ways returned partial again, and the official guess case set left 204.9 mm³ caught against the 0.0 mm³ check target. All nine official guess exports still passed the strict geometry judge in that run.

Isolated full checks after the restart reproduced the official guess result on both revisions. The baseline took 30.6 s and the corrected branch took 30.2 s. Both had 9/9 strict passes and 204.9 mm³ caught. Both isolated deferred ways checks returned partial on the odd pull, in 27.7 s on the baseline and 28.3 s on the corrected branch. The full check targets and budgets were kept as written.

The final full offline run passed 11/12 in 124.9 s. Deferred ways passed in 41.4 s and proved all five replays. Official guess was the only failure, with 9/9 strict passes and the same 204.9 mm³ of caught steel.

The other 20 checks in quick and full require the app. They were left for the coordinator per the no-server instruction. The native window, the tester's customer insert and recovery on other real grazes were outside this verification.

The app-backed checks still pending are `app-flow`, `app-refusals`, `app-names-after-undo`, `app-restart-replay`, `app-angled-pull`, `doors-agree`, `doors-every-tool`, `doors-refusal-has-do`, `safety`, `safety-network-paths`, `safety-big-part`, `safety-hostile-sessions`, `safety-bridge`, `safety-small-doors`, `session-beside`, `say-first-sentence`, `refusal-names`, `order-in-answers`, `direction-words` and `comment-saved`.

The branch changes `prometheus/engine/geometry.py`, the opening proof and caught output in `prometheus/engine/worker.py`, and the harness and fixtures in `prometheus/tests/graze.py` and `prometheus/tests/parts/`. In `initial`, the checkpoint follows the geometric recovery so a failed provisional half does not publish before the split is checked. The resumed work updates this report and the harness assertions.

The coordinator committed the first run as `407fc43`. Git refused to stage the resumed report and harness with `index.lock: Permission denied` because the linked worktree's Git metadata is outside the writable root. Both files are in the worktree for the coordinator.
