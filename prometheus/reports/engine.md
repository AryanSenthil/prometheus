# Round 2 engine

The pull produces the cavity, core and caught steel. Sliders, lifters and ejectors follow the supplied decisions. Guessed side pieces record the decision that reproduces them. The engine sweeps binary STL geometry against each obstacle in leaving order and keeps the last proved result when time expires.

| Unchanged judge | Cases passed | Caught mm3 | Build s, total | CLI s, total |
|---|---:|---:|---:|---:|
| Official halves | 9/9 | 15,348.6 | 12.67 | 17.55 |
| Official guess | 9/9 | 0.0 | 14.93 | 19.85 |
| Hard halves | 12/12 | 23,227.5 | 11.32 | 17.58 |
| Hard guess | 12/12 | 1,000.0 | 11.92 | 19.48 |
| Odd pulls, guess | 24/24 | 28,764 | 120.85 | ~133.4 |

All 14 hard halves-only volumes match the published tolerances. All 14 hard guess answers match, including the 1,000 mm3 sealed pocket. No official or hard guess piece went back to caught on final proof. Replaying the guessed decisions passed all 45 cases with the same caught volumes. The largest measured volume difference between corresponding pieces was below 0.000001 mm3.

| Hand decision | Made | Freed / left mm3 |
|---|---|---:|
| Offered lifter / explicit 3.5 mm lifter | Both | 320 / 0 each |
| Slider aimed into tray wall | No | 0 / 320 |
| Radial slider in groove | Yes | 657.1 / 303.3 |
| Outward 4 mm ejector / pin crossing part | Yes / no | 0 / 0 each |

All six hand outputs passed. Reversing the tray pull also produced a proved lifter leaving with the core. STEP face checks covered planes, cylinders and a cone.

With the original STEP jobs, the stricter judge passed all 66 outputs, covering both modes on the official and hard sets and guess mode on the odd pulls.

With the package imported, 20/21 ordinary guess cases took under 3 s. Skew-turned took 3.81 s. A cold STEP read took 1.144 s and identical content at a different path took 0.026 s. The slowest odd guess was ring-3 at 7.949 s, with 8.6 s maximum CLI time. The slowest build observed across development runs was 7.98 s. The budget stopped work on 12/24 odd pulls. Recutting the initial halves as triangular prisms cleared cavity bites of 0.097 and 0.100 mm on two pulls.

The budget tests used meshes from read(). For caller-supplied triangles, preparing stationary stock can exceed an extremely short budget. Large production assemblies and machine travel limits remain untested. [Per-case volumes, times, replay and strict findings](../engine/scratch/measurements.md).

## Second pass

**Where the time went before** (profiled on skew-sliders, pull 0 0 1, one slider added: 2.78 s). 0.5 s starting a new Python process and importing. 0.35 s rebuilding the halves and proving them again, plus 0.4 s redoing every earlier decision, on every build. 1.4 s on ways: every way tried proved the whole mold again with the judge's sweep. One judge sweep of the cut cavity took 0.5 s, and judge sweeps plus bites made up 1.55 s of the 2.1 s worker time. Guesses on odd pulls lost most of their time to `Manifold.decompose()` (11 of 17.6 s on six-hook-ring at pull 0.2 -0.5 0.84) and to proving the whole mold again after every guessed piece (23 of 29 s on skew-sliders at the same pull).

**What changed.** `read`, `build`, `save` and the budget are unchanged for the caller.
- A worker process stays alive between builds (`__init__.py`). It is started in the background at `read()` and given back after each build. At the deadline it is stopped, the last proved result it sent is used, and a replacement starts in the background. Each thread gets its own worker.
- The worker keeps the proved state after the halves and after each run of decisions (`Memo` in worker.py), up to 48 states per part and four parts. A build whose decisions extend an earlier build only does the new decision. Nothing is kept from a build that ran out of time.
- The proof leaves out any obstacle whose box the move cannot reach (the judge would measure 0 there). Pieces and caught steel are tidied before saving (coplanar triangles merged, within 1e-6 mm).
- Ways are proved quickly: only the new piece is swept, with the engine's own exact sheet sweep, and it may bite at most 0.01 mm. Every piece in the result still gets the judge's own sweep and bite. Taking a way as a decision proves the whole mold again in full. The first way for each lump is found within the budget; extra ways (a lifter beside a slider) only within 1.6 s of the build's start.
- Guessing searches with the quick proof. It proves the whole mold with the judge's sweep after the first piece, then at least every 1.5 s, before the budget runs out, and at the end. Only fully proved states are sent. If a full proof finds a bite, the search goes back to the last proved state and proves each piece in full as it goes.
- The engine's own search uses a numpy shell split instead of `decompose()`. It gives the same shells, checked on 69 meshes; only dust under 1e-9 mm3 is measured differently.
- Share notes now say how much leaves and what holds the rest, for example: "Only a share can leave this way: 657 of 960 mm3. The other 303 mm3 stays caught, because moving along (1.00, 0.00, 0.00) it would run into the part."

**Seconds per step**, read/build/save called in one long-running process as the app does. Decisions are taken from a guess's `as_decision`, added one at a time. Caught volumes are identical before and after.

| Part | Step | Before s | After s | Caught mm3 |
|---|---|---:|---:|---:|
| skew-sliders | halves | 1.93 | 1.01 | 492.6 |
| skew-sliders | +1 slider | 2.78 | 0.75 | 204.9 |
| skew-sliders | +2 sliders | 2.51 | 1.22 | 0 |
| skew-sliders | guess | 2.61 | 1.72 | 0 |
| six-hook-ring | halves | 0.93 | 0.47 | 3780 |
| six-hook-ring | +1 … +6 lifters | 0.90 … 0.73 | 0.20 … 0.02 | 3150 … 0 |
| six-hook-ring | guess | 0.96 | 0.20 | 0 |
| lip-cup (hard) | halves | 1.22 | 0.62 | 16582.2 |
| lip-cup | +1, +2, +3, +4 | 1.06, 1.28, 1.06, 0.90 | 0.51, 0.61, 0.13, 0.04 | 11102.8 … 0 |
| lip-cup | guess | 2.10 | 1.36 | 0 |

**Checks** (judge unchanged; command-line runs start a fresh process each time, so they gain less than the app does).

| Check | Result |
|---|---|
| Official nine, halves | 9/9, 15,348.6 mm3 caught, 14.0 s total (was 17.55) |
| Official nine, guess | 9/9, 0 caught, 16.8 s (was 19.85) |
| Hard twelve, halves | 12/12, every part right or matching `two_halves_mm3`, 13.4 s (was 17.58) |
| Hard twelve, guess | 12/12, 14/14 answers right, 1,000 mm3 (the sealed pocket), 14.3 s (was 19.48) |
| Round trip (guess, then replay `as_decision` with guess off), 24 parts | 24/24 same caught volume, all made, judge passes both |
| Every offered way taken as a decision (official + hard, halves) | 48/48 made, freed what the way said, judge passes |
| Odd pulls, guess | 24/24 pass; 7 of 24 stopped by the 8 s budget (was 12); 18,289 mm3 caught (was 28,764); median 3.9 s, slowest 8.5 s |
| Stricter judge (hard guess, odd guess) | 12/12 and 24/24 |
| Hand decisions (offered, blocked, stepped lifter, ejector, crossing ejector, share) | all as expected, judge passes |
| Budget 0.2 / 0.5 / 1 / 2 / 3 s on a slow odd pull | returned within budget every time; next build fine |
| Three builds from three threads at once | same answers as one at a time |

**What does not work, or was not checked.**
- A build with several new decisions at once proves the halves again after each one. This happens on the first build after a restart, after the worker was stopped at the deadline, or on `keep` after a guess. Skew-turned with two new sliders took 4.3 s. Only builds that add to the last one are fast.
- Halves-only builds on odd pulls can take 3 to 8 s, because the first way for every lump is still looked for within the whole budget. Ring at 0.2 -0.5 0.84 took 3.6 s, down from 17.6 s. Owner's call: putting the first ways inside the time box too would cap this at about 2 s, but some lumps would then have no ways listed.
- On odd pulls the judge's own sweep of a slider whose walls run along its move can take 4 to 6 s. Every wall triangle a hair off parallel gets its own sliver prism. Three pulls (spout-3, skew-3, skew-5) now keep fewer guessed pieces than with a full proof per piece (1,837 / 1,050 / 856 mm3 caught against 193 / 359 / 653), because a batch proof did not finish inside the budget. The total is still lower than the first pass.
- Meshes: tidying removes triangles from the halves (skew core 1,070 to 270, ring core needle slivers 12 to 0). Cavities and sliders cut by a slider keep most of their slivers (skew slider-2 still has 1,052 of 2,288). Expect the streaks to remain there.
- A way is proved with a quick proof, not the judge's full proof. All 48 ways tried were made when taken, but a way could in principle be refused as a decision by a graze on a half.
- Not run through the app itself (the owner's copy on 8765 was left alone). Memory use of a long session was not measured; the worker's caches are capped by count, not size.

## Chosen sliders

**What was built** (new `prometheus/engine/chosen.py`, `attempt_chosen`, `pin_column`, `later`, `together` in worker.py).

- A slider on faces the engineer chooses: `{"kind": "slider", "faces": [12, {"at": [x, y, z]}], "dir": [..]}`. Faces are indices into `read()`'s faces or a point (nearest face within 0.5 mm). The slider is the cavity and core steel inside the outline of the faces seen along `dir` (holes in the outline filled), from the faces out to the block. Steel in that outline with the part, caught steel or a later piece in front of it along `dir` stays with the halves, and so does steel that does not rest on a chosen face. Never taken from caught steel or another side piece. Then the whole mold is proved with the judge's sweep, as for every decision.
- A pin: `{"kind": "pin", "faces": [bore], "dir": [..]}` fills a bore exactly (the outline of the bore's own triangles), or `{"kind": "pin", "at": [point on axis], "dir": [..], "diameter_mm": 12}`. Same carving rule as a chosen slider; it forms whatever part faces it rests on. Its role is `slider` (the strict judge allows no `pin` role in prometheus-mold-3) and its name `pin-N`.
- An order: optional `"step": n` on any decision. Unnumbered sliders, pins and ejectors leave first (today's order), then numbered pieces by step, then cavity and core, then unnumbered lifters. A numbered lifter is worked out with the halves still in place. Pieces with the same step move together: on top of the proof in leaving order, every pair in a step is swept along its relative motion, phase by phase, with the judge's sweep and bite; a pair that collides is refused with a note naming the pair, the step and the move.
- A cut: optional `"cut": [{"at": [..], "normal": [..]}, ...]` on any slider, lifter or pin. Only steel on the side each normal points to is used; the rest stays where it was (caught, or with the halves). This is how the narrow segments of a collapsing core get parallel sides, and how one round face is split between four sliders.
- The proof now reuses a judge sweep made from a superset of the judge's prisms (exact for the bite, as all prisms are the judge's own).

**New fields the app needs.** `read()` faces gain `first`, `count` (their run of triangles), `centre` (a point on the face), and `normal` for planes; solid order and triangles are unchanged (face cache is now `faces-v3-*`, so each file is read once more with Open CASCADE). Pieces may carry `forms` (face indices formed, chosen sliders and pins) and `step`. A chosen slider's decision row gains `formed_mm2`, `asked_mm2`, `held_mm3` (steel on the faces that cannot leave and stays with the halves) and `mm3`; a pin's row has `formed_mm2`, `held_mm3`, `mm3`. `freed_mm3` and `left_mm3` are 0 for both (they free no caught steel). `as_decision` reproduces all of it, including `faces`, `step` and `cut`.

**The owner's box** (`examples/skew-sliders.step`, pull 0 0 1; read/build/save in one long-running process as the app does; strict judge on every step):

| Step | s | What comes out | Caught mm3 | Strict |
|---|---:|---|---:|---|
| halves | 1.15-1.34 | cavity, core | 492.6 (the two skew hole lumps) | pass |
| + face 0 along -X | 0.43-0.49 | slider-1 forms face 0, 1960 of 1960 mm2 | 492.6 | pass |
| + face 2 along +Y | 0.44-0.47 | slider-2 forms face 2, 3080 of 3080 | 492.6 | pass |
| + face 4 along +X | 0.43-0.50 | slider-3 forms face 4, 1960 of 1960 | 492.6 | pass |
| + face 6 along -Y (front wall with two skew bosses) | 0.80-0.95 | slider-4 forms faces 6, 7, 8, 38, 39 (the wall and the outsides and ends of both bosses); 2785 of 2810 mm2 of face 6: the bosses and their hole lumps stand in front of the rest, 67 mm3 there stays with the halves, and the note says so | 492.6 | pass |
| + hole lump 1, its proved way (0.94, -0.34, 0) | 0.65-0.75 | slider-5 | 204.9 | pass |
| + hole lump 2, its proved way (0.34, -0.94, 0) | 0.32-0.40 | slider-6 | 0 | pass |

The hole lumps keep their ways after the wall sliders, and freeing them afterwards works: each leaves after the wall slider in front of it. The other order (holes first, then walls) also works, 0 caught, strict pass, but took 5.5 s as one build of six new decisions (each wall re-bites the hole sliders' long skew paths against the changed halves; 3.6 s of judge bites). All six at once from `as_decision` (round trip): 1.36 s, same pieces, same `forms`. Four walls then `guess`: 1.07 s, the guess frees both holes, 0 caught.

**Other checks** (strict pass on every result unless said):

| Case | Result |
|---|---|
| t-slot, groove-post, thin-rib, snap-hook: a slider on each of the four outer walls, then the lumps' first ways | each wall formed in full, 0.02-0.12 s a step; lumps freed afterwards as before (groove-post's way is a share, 657 of 960 mm3, as before) |
| 45 degree lid (official pull 0 .71 .71): the four drafted outer walls, each along its own normal, e.g. (0, 0.688, -0.725) | 4 sliders, each wall formed in full, 0.04-0.05 s a step |
| lip cup: its one outer cylinder face, +X then -X (the drawing's halves A and B) | each forms half the cylinder, 3141 of 6282 mm2, and the note says the rest faces away; a third along +Y is refused: "No steel of the cavity or the core rests on these faces: side pieces already made take it." |
| wall + its two corner fillets (face 2 and two corner faces given as points) | one slider forms faces 1, 2, 3, 3520 of 3520 mm2; `as_decision` gives `faces: [2, 1, 3]` and rebuilds the same |
| wall along +Y tilted 30 degrees up, (0, 0.87, 0.5) | made, forms all 3080 mm2 |
| +Y wall moved -Y (into the part) | refused: "...a slider would push into these faces: they face away from that direction... Try the direction the faces look towards." |
| +Y wall moved +X (along it) | refused: the faces run parallel to the move, so there is no steel in front of them |
| bad input (face 999, a point 100 mm away, no faces, zero direction) | each refused with its own note; the build goes on |
| lip cup's round outer face as four sliders (+X, +Y, -X, -Y, each with a `cut` of two diagonal planes) | each forms 1571 of 6282 mm2, 0.5-1.0 s a step; the note gives both reasons (faces away, and the cut); round trip same |
| pins on the lip cup: 30 and 40 mm at the axis, 30 mm downwards, 10 mm off axis and tilted 11 degrees, a bore pin asked to leave sideways | made, made (also forms the rim top), made (from the core, forms the bottom face), made; refused: "Face 3 does not run along (1.00, 0.00, 0.00); a pin that fills it must leave along its axis." |
| an ejector with `step: 1` | made, leaves first |

**The collapsing core on the lip cup** (pull 0 0 1; the cup opens upwards, so its inside leaves with the cavity and the pin leaves upwards). Decisions: halves A and B (chosen sliders on the outer cylinder, unnumbered), the pin filling the lip's bore (face 3, step 1), five narrow segments with parallel 8 mm sides (lifters with a `cut`, 5 mm step inward, step 2), then the five wide segments left between them (lifters, 6 mm step inward, step 3). Every step strict pass:

| Step | s | Caught mm3 |
|---|---:|---:|
| halves + A (first build in a new process) | 1.04 | 16,582 (the ring under the lip) |
| + B | 0.54 | 16,582 |
| + pin (36 mm, fills the bore, forms faces 3 and 6) | 0.69 | 16,582 |
| + narrow segments 1 ... 5 (1063 mm3 each, step 2) | 0.72, 0.82, 0.89, 1.14, 0.96 | 15,519 ... 11,266 |
| + wide segments 1 ... 5 (2253 mm3 each, step 3) | 0.53, 0.45, 0.36, 0.30, 0.25 | 9,013 ... 0 |
| all 13 at once from `as_decision` | 1.73 | 0, same pieces and steps |

The order is proved as asked: pin first, then the narrow five, each stepping into the room the pin left while the cavity and core are still in place, then the wide five. Without the `cut`, segments are the biggest share that can step (the engine's own choice), and same-step pairs then collide; that is refused with e.g. "Moving together with lifter-1 in step 2, the two run into each other by 0.993 mm during move 1."

**Everything that passed before** (strict judge, `strict.run`, one build at a time; see scratch/regress-2.log):

| Set | Result |
|---|---|
| Official nine, halves | 9/9, 15,348.6 mm3 caught, 12.8 s |
| Official nine, guess | 9/9, 0 caught, 15.8 s |
| Hard twelve, halves | 12/12, 23,227.5 mm3 (unchanged) |
| Hard twelve, guess | 12/12, 1,000 mm3 (the sealed pocket) |
| Odd pulls, guess | 24/24, 18,256 mm3 caught (18,289 before), median 3.8 s, slowest 8.6 s |
| Official and hard again after the last changes (cut on chosen sliders, note wording) | 9/9 and 9/9, 12/12 and 12/12, same caught volumes (scratch/regress-3.log) |

**What does not work, or was not checked.**
- The outline is taken along the move, so without a `cut` two opposite sliders on one round face take everything in front of each half and a third finds nothing left. With a `cut` the engineer (or the agent) has to give the planes; the engine does not propose a split.
- Holes in the outline are filled from the lowest point of the chosen faces along the move. For a curved face with a hole that may take steel a little behind the face inside the hole; only checked on flat walls with bosses.
- A face picked by a point snaps to the nearest triangle's face. Triangles not from `read()` have no STEP faces: they are grouped into flat faces, so a curved face becomes many small ones, and faces can only be given by point.
- `leaves_with` on a numbered lifter still names the half whose direction it leaves in ("cavity" on the lip cup), although it leaves before that half.
- Ordering is: unnumbered sliders and pins, numbered pieces, halves, unnumbered lifters. The halves cannot be given a step yet (for a drawing where the cavity opens before the pin), and an unnumbered slider cannot be put after a numbered one.
- Same-step pairs are checked with straight relative motion, all moves of a step starting and ending together; other timings are not modelled.
- Speed: a build that adds a slider before existing long skew sliders re-bites them (5.5 s for the holes-first box). The window/app was not run (the owner's copy was left alone); the app has not been told about `forms`, `step`, `cut` or the `pin` kind.
- Not checked: chosen sliders on odd pulls, under guess with a short budget, or on a part from outside `read()`; ejectors with a step.

## Order, names, fast halves

**1. Half order.** Proposed decision: `{"kind":"order","piece":"cavity","step":2}`. Either half accepts a nonnegative integer step. Unnumbered sliders, pins and ejectors leave first, then numbered pieces by step, unnumbered halves, and unnumbered lifters. Equal steps also get a pairwise relative-motion sweep. The last proved order wins. The half carries `step`, `as_decision` and `by:"pull"`. If its lifters leave later, the note names them. They stand still until their own steps. The model checks clearance, not mechanical support.

| Lip cup, pin at 2 and segment sets at 3 and 4 | Added build time | Result |
|---|---:|---|
| Cavity at 1, before pin | 0.04 s | Strict pass, zero caught |
| Cavity reassigned to 5 | 0.01 s | Strict pass, zero caught |
| Core with pin at 2 | 0.03 s | Strict pass, zero caught |
| Replay ordered pieces through `as_decision` | 0.95 s | Strict pass, identical order and STL hashes |

With all four box walls at 2, cavity at 1 was refused: “Move 1 bites slider-4 by 1.8643 mm.” With a horizontal ejector at 3, moving cavity from 4 to 1 hit ejector-1 by 1.8712 mm. Cavity retained step 4. Both saved molds passed strict, as did both halves sharing step 1.

**2. Names.** Proposed field: a side decision may give `"name":"slider-3"`. Use `slider-N`, `lifter-N` or `pin-N` according to kind, with N a positive decimal integer without leading zeros. Ejectors can take pin names. Invalid or occupied names give `made:false`; unnamed pieces take the lowest free number for their usual prefix. Supplied names persist in `as_decision`. Strict accepted slider-3 and slider-1, followed by automatic slider-2 and slider-4. Replay preserved all four. Invalid and duplicate names were refused. Named bore pin, lifter and ejector also passed.

**3. Fast halves.** Proposed signature: `build(tri, pull, decisions=[], guess=False, budget=8.0, ways=True)`. With `ways=False`, caught lists contain no ways. Decisions, guesses and opening proofs still run. Job-file parts also accept `"ways":false`.

`ways(built, lump=None, budget=8.0)` searches a retained fast build for one caught name or all. It returns `{"status":"complete","ways":{"caught-2":[...]}}` using the contract’s way records. Each offer passes the full mold proof. `partial` returns offers proved within budget. `unavailable` means no retained state; each worker keeps its last eight fast builds and a hard stop discards them. An unknown lump raises `ValueError`. The call leaves the original build untouched.

| 24 odd pulls, package imported | Median | Slowest |
|---|---:|---:|
| Default halves | 1.15 s | 3.50 s |
| Halves with ways deferred | 0.25 s | 0.60 s |

All 24 fast builds passed strict with byte-identical meshes to their default builds. On the box, one deferred lump took 0.50 s and both took 0.90 s. Every returned way replayed to its stated volume and passed strict. A 0.18 s search returned partial in 0.07 s. Eviction, concurrent lookups, the sealed pocket, and a CLI fast build were checked. App integration and long-session memory use were not measured.

**Regressions.** Parts 1 and 2 each passed 9/9 official and 12/12 hard in both modes. Caught totals for halves/guess were 15,348.6/0 mm³ official and 23,227.5/1,000 mm³ hard. Both odd-guess runs passed 24/24, with 18,273 mm³ caught, median 3.8 s and maximum 8.5 s including startup. The six-slider box and ten-segment collapsing core passed at every step, ending with zero caught. Logs for each checkpoint are in `prometheus/engine/scratch/order-p1-*.log`, `order-p2-*.log` and `order-p3-*.log`.

Part 3 also passed 9/9 official and 12/12 hard in each mode with the same caught totals. Odd guesses passed 24/24, with 18,447 mm³ caught, median 4.2 s and maximum 8.6 s. The original box and cup again passed at each step with zero caught at the end. Final runs also reproduced the half-order, rollback and name-gap results.

## Demolding score

**What was built.** Every caught lump carries `score: {value, band, because}` beside `ways`, and every part entry with caught steel carries `score: {value, band, of}` (its lowest lump). The formula is one pure file, `engine/score.py`, weights named at the top, exactly the brief's first version. The measuring is `engine/facts.py`; `worker.find_ways` scores each lump after its ways are found (`scored()`), so the score arrives with the ways: in the background search for the app (`ways()` now also returns `scores`), and directly with `build(..., ways=True)` and the command line. A fast build (`ways=False`) writes `value: null`. Guess mode scores whatever is still caught as "no proved way" (no extra sweeps). Scoring stops 0.5 s before the deadline (`SCORE_MARGIN`); a lump not reached keeps `null`.

**How each fact is measured** (pull frame, the engine's exact sheet sweep, bite limit `TOL` 0.008 mm: the check the ways are found with, not the judge's prisms; said in the facts' file).
- `frees`: the best proved way's `frees_mm3` over the lump's volume. Best = frees the most; a slider before a lifter on a tie. `kind` is that way's kind.
- `room_deg`: the moving steel (lump ∩ piece, dust dropped as the way drops it) is tilted off the way's direction in 8 directions round it, at 2, 5, 10, 15, 20, 30°, each tilt swept to the far side (slider) or stepped and pulled (lifter) against the part and the steel still in place; a tilt stops at its first bite. First the part faces the steel rests on rule out every tilt that would push into them (exact, no sweeps). `room_deg` is the widest swing over the 8; the text says whether it holds every way or one way only. If the way's own direction fails this check (it passes the ways' 0.01 mm proof but not 0.008 mm), room is 0 and the text says it grazes.
- `stroke_mm`: the least travel along the first move after which the steel could leave along the pull, up or down, without running into the part. Tried at 16 even travels up to the far side of the part (a lifter: up to its proved step), then halved to 0.05 mm. Its share of the block along that way goes into the formula; the text says when the travel runs past the block face.
- `thin_mm`: the thinnest wall of the moving steel between part faces that face each other (within 25°): a ray from every triangle lying on the part, straight in, counted only if it leaves through another triangle on the part facing back at it. So a bore gives its diameter, a slot its width. Faces the engine cut against the halves and sharp corners are not counted: with them every slider read 0.0 to 0.07 mm (knife edges where the engine's cut meets a slanted part face), which says nothing about the part. Left out when the steel has no two part faces facing each other.
- No proved way: `closed` (the share of its skin lying on the part, from the same contact test the directions use) and `blocked_by` (`tooling` when in some tried direction only caught steel or a later piece bites, not the part). Score 0 when closed all round, 15 when only tooling is in the way, else 15 × the open share.
- `because` lists the facts costliest first (lowest factor), one sentence each.

**Scores** (one long-running process, the background search as the app runs it; same numbers from `build(..., ways=True)` and through the app on port 8772; `scratch/score_bench.py`, `scratch/score-bench-final1.json`):

| Part (demo assembly, its pull) | Score | Deciding fact |
|---|---|---|
| Lid:1 | none | nothing caught |
| Spout:1 | 60 clever | slider frees all, 1 move, 32.7 mm stroke, 8 mm bore; room 0° (the bore allows only its axis) |
| SkewBody:1, both holes | 60, 60 clever | same: room 0° in a 5 mm bore |
| HookRing:1, six hooks | 57 each, clever | lifter (0.85), step can swing 5° one way |
| LipCup:1 | 17 break | the best lifter frees only 33% |
| GroovePost:1 | 41 hard | slider frees 68%, room 0° |
| MountBlock:1 | 60 clever | room 0° in an 8 mm bore |
| SnapHook:1 | 57 clever | lifter, 5° one way |
| RibPlate:1 (a 0.038 mm3 lump) | 51 clever | room 0°, and the steel is 0.4 mm between part faces (×0.85) |
| closed-pocket (hard, sealed) | **0 break** | the part closes it in on every side |

Other hard parts: hole-15 60, hole-45-turned 60, groove-post 41, snap-hook 57, tilt-hole-square two 6.4 mm3 wedges 100 plain (swing 30° one way, no wall between part faces), t-slot 62 and 62 (40 mm stroke, 67% of the block, runs 30 mm past the block face), blind-compound-turned 60, thin-rib 51, three-parts 57 / 41.

**Where the number looks wrong to me.**
- The room factor decides almost everything. Steel that fills a bore or slides along a face cannot tilt at all without biting, so every bore slider and every hook lifter gets room 0-5° and lands at 51-62 "clever". A plain side-hole slider is the most ordinary piece there is and should read "plain". Only the two tiny wedges reach 80+. If the owner agrees, `ROOM_FLOOR` 0.6 → about 0.9 moves bores to ~90 and leaves the swing as a tie-breaker.
- The score rates only the engine's single best way. The lip cup reads 17 "break", yet the collapsing core decided in "Chosen sliders" frees all of it. "Break" overstates it there.
- There is no size term: the 0.038 mm3 sliver on the rib plate scores like a real undercut.
- `room_deg` is the widest swing found. "Any way" against "one way only" is in the text, not the number.

**Speed** (seconds, per part, the best of two runs each, the unchanged engine and this one in turns under the same load; `scratch/score-bench-base-f*.json`, `final*.json`):
- Fast halves (`ways=False`): 1.85 s total before, 1.92 after, every part within 0.02 s. No change in that path except an empty score per lump.
- Background search (the app): +0.0 to +0.52 s a part, 8.54 → 11.63 s over 23 parts. Largest: tilt-hole-square +0.52, skew +0.45, spout +0.43, ring (6 lumps) +0.43.
- `build(..., ways=True)` (the command line): +0.0 to +0.53 s, 4.90 → 7.91 s. Official nine through the judge, CLI: 16.1-16.5 s → 20.1-20.6 s (spout-turned 2.8 → 3.5 s, now over the 3 s mark).
- A budget too short for the score leaves `value: null` and the build is not remembered as finished, so the next build scores it. Checked at 0.5 to 8 s on spout and ring: always back within budget.

**Strict judge.** Unchanged judge, results carrying `score` per lump and per part: official nine and hard twelve, both modes, all pass with the same caught volumes (15,348.6 / 0 / 23,227.5 / 1,000 mm3), twice: `scratch/score-regress.log` and, after the last change, `score-regress-2.log`. It accepts the extra field, so `score` stays in the judged files.

**Not checked.** Odd pulls; parts with chosen sliders or an order (only the skew box after one way); the window side (builder 2); whether the 25° facing rule misses a thin wall between slanted faces; a lump whose search ends partial keeps `null` (the app does not search it again).

**Proposed contract lines.** `ways(built, lump=None, budget)` also returns `scores: {caught name: score}`. A score not yet known is `{"value": null, "band": null, "because": []}`, and the part's is `{"value": null, "band": null, "of": n}` until every lump has one.

## Faults from the second hard set

Measurements and scripts in `prometheus/engine/scratch/faults/` (`summary-before.json` is the unchanged engine, `summary-final.json` this one; `cmp.py` compares them). Other builders shared the machine the whole time, so every second below is noisy; in-process figures (`bench.py`, one engine tree at a time, the unchanged one copied from `HEAD`) are steadier than `run.py`'s, whose first build in each of its four processes also pays a worker start.

**Second hard set: 158 of 160 before, 160 of 160 (twice: `summary-f8.json` and `summary-final.json`) now.** Every first way offered on the halves, taken alone: 63 of 64 before, 64 of 64 offered ways now free what they promised when taken (`offers.py`); 63 of 64 before now.

**1. Steel goes missing on the bayonet: the engine lost it (fixed).** Measured in the engine's own solids before export (`trace_fill.py`, `fill.py`):
- Halves alone: `both - part` (steel with part above and below) is 329.945 mm3; the three lumps kept are 328.013 mm3. The 1.932 mm3 between is 132 slivers 0.0007 to 0.0035 mm thick (2v/a), z 2 to 25, along the bore (r 19.5) and the outer wall (r 22): the faceted round walls lean a hair over themselves. `lumps_of` dropped them as dust and nothing owned them. The judge's limit is 1e-5 of the block, 2.047 mm3, so the halves passed at 1.93 by luck.
- Each radial slider: these slivers are joined to the slot's lump (fins), its path drags them through the wall, so it took the lump less a 0.447 mm3 skin, and that skin was dropped as dust too: 1.93 + 0.447 = 2.38 (one slider), 1.93 + 3 x 0.447 = 3.27 (three), the judge's figures exactly. The exported meshes differ from the engine's solids by 0.008 mm3, so it is not the export and not the judge.
- Fix: dust that `lumps_of` drops goes with the cavity (the core if there is no moving cavity): in the halves, after a slider, lifter or pin that leaves a remainder, and after a `cut` (`settle`, `slight`). Only bits whose shadow along the pull is at most 0.008 mm thick are given (on the round walls each bit's bite was no thicker than its shadow): the first try gave the cavity all dust and broke angled-bosses-odd (a 0.10 mm3 chunky bit bit the part by 0.16 mm), so 0.10 mm3 stays unowned there. Now 0.0000 mm3 missing in the engine's solids at every step of the bayonet; judge fill 0.0001 (halves), 0.0002 (three sliders), 0.0003 (guess); bite 0.0026 mm (limit 0.02).

**2. A way offered and then refused (fixed).** Two gaps, both measured on angled-bosses-odd caught-1 (`cavbite.py`): (a) the quick proof that offers sweeps only the new piece, assuming the halves only lose steel; but the cut leaves 0.00014 mm3 of new cavity steel (export rounding at the tunnel wall) whose sweep bites the part 0.0115 mm thick; (b) the strict judge also fails a bite whose overlap *reaches* more than 0.02 mm inside a body (`strict.measure`), which the engine never measured: this one reaches 0.035 mm. Fix: the quick proof now also proves the cavity and core where the new piece changed them (the judge's own prisms of their triangles in the box around the piece and its lump), and every full proof and every local half proof measure the bite as the judge does, thickness and reach (`judged`, `reach`: the judge's own points and distances, with a 0.025 mm cap so only nearby triangles are measured; the pass/fail line is the same). That share is no longer offered; a 378 mm3 share along (-0.85, 0.08, 0.51) is, and taking it passes the judge. 64 of 64 offered ways now free what they promised when taken (`offers.py`); 63 of 64 before.

**3. The lifter's step (fixed).** `stepped_share` tried steps of 1/2, 1/4, 1/8 of the lump's depth and kept the first (longest) on a tie; it never tried a step longer than half the depth, which a lip strip needs. Now it tries 1/4, 1/2 and 1 of (depth along the step + 1 mm), keeps a longer step only if it frees more, then halves the step for as long as it frees as much (6 halvings for a decision, 3 for an offer). The note now says the step: "The lifter steps 1.57 mm along (1.00, 0.00, 0.00) (the shortest step found that frees this much)". lip-box one lifter: 33.0 mm before, 1.57 mm now, same 1,527.6 mm3. After the four side lifters, lifters 3 and 4 now take 2,533 of 2,653 mm3 each (the 1,387 mm3 strips no longer form); 4 corner bits of 60 mm3 are left, each offered a whole lifter (step 2.13 mm). lip-box guess: 1,769 mm3 left before, 0 now. hooks with the cavity first: 2.01 mm steps.

**4. A way that plainly exists, not offered (fixed).** Why it was missed: the bayonet lump carries fins (fault 1) along the bore and the outer wall. The direction search reads which part faces the lump rests on; the fins rest on the round walls, so the lump read as touching 296.6 mm2 and blocked by at least 82 mm2 in every direction, and no radial or tangential direction was tried. Its real contact is 64.3 mm2 (top, bottom, end wall). Fix: a contact face with the lump's own opposite face within 0.01 mm behind it is a fin and is not counted (`fins`), and a straight move whose leftover is only dust is taken as whole and tried first (so no lifter search follows; nor a lifter beside it, which would drag the fins). Each slot is now offered a slider freeing all 109.3 mm3, guess leaves 0 (32.4 before) and the radial sliders pass. Seconds, bayonet halves with ways, in-process: 2.02 and 1.97 s before (unchanged engine), 1.99 and 1.99 s now: no slower. (An earlier version that also searched a lifter beside the whole slider took 3.5 s; that lifter can never work while the fins are dragged along, so it is no longer searched for such lumps.).

**5. Refusals say what blocks (fixed).** A refused lifter names each thing in its way during the step and after it, with depth, and the step it tried; a refused slider names what its path runs into; both use the names the result shows (the part, caught-N, slider-N, the cavity), and when a piece that leaves later blocks, say so and what to change. four-hooks, lifters at step 1: "Stepping 3.00 mm ... it would run into the cavity by 2.12 mm ... The order is what blocks it: this lifter is numbered (step 1), so it leaves while the cavity and the core are still in place. Give them an earlier step, e.g. {"kind": "order", "piece": "cavity", "step": 0}, or leave this lifter unnumbered". crossing-holes B before A: "it would run into slider-1 by 1.67 mm (step 2). The order is what blocks it". A new piece that stops another is never named as if made ("With the slider asked for in place, cavity cannot leave: ..."). Every refused row carries its own id (d1, d2, ... by position, or the decision's own `id`), also when the budget runs out. Inside the guess and the ways search the short form is kept (no extra sweeps).

**6. Where a caught lump is marked (fixed).** The end cap's pocket lumps carry fins up the bore; `point_in` took the chord behind the biggest face, which was a fin, so `at` sat on the fin (caught-2 at 47°, z 9.7) or just outside it (6 of 10 points: a 1 µm cube around them was 30 to 95 % inside). Now chords shorter than 0.05 mm are skipped while a longer one exists and the hits are taken nearest first: all 10 points are inside their lumps, each in its own pocket (33°, 69°, 111°, ...; z 3.3 to 4.7 for pockets at z 2 to 6) (`atpoint.py`).

**7. What a slider forms (fixed).** Faces 7, 8, 38 and 39 on the box's front wall are true steel contact: the bosses stand on face 6, and the slider's steel rests on 141.7 of 244.6 mm2 of face 7 (a boss side), 58.8 of 58.8 (its end), 248.6 of 271.1 (the other boss) and 45.0 of 45.2 mm2 (its end) (`forms.py`). The note now says so: "Its steel also rests on faces 7, 8, 38 and 39 (494 mm2), next to the faces asked for, so it forms them too." The over-count was a reporting fault: a steel triangle whose middle lies on a face counted whole, so steel filling the two screw-hole mouths of window-housing's wall counted 14 mm2 against nothing ("2000 of the 1986"). Each face's formed area is now capped at its own area: "1986 of the 1986". The held steel note now says which half keeps it ("the cavity (47 mm3) and the core (20 mm3)").

**8. Guess results that change between runs (said plainly, not made the same).** A guess stopped by the budget keeps the last fully proved state, and where the clock falls depends on the machine. Every lump still caught in such a result now says so: "The time budget stopped the guess before it found a proved way for this steel (5 pieces guessed and proved by then). A longer budget, or another run, may free more of it." (or the reason a way it tried failed, then the same). A guess that finishes is the same on every run. Two full runs of the set with this engine gave the same guess result on all 24 cases, including the 8 stopped by the budget; on a busier machine they can still differ (the earlier report saw 637 then 472 mm3 on thread-bore). Total left by guess over the 24 cases: 18,633 mm3 before, 15,070 now.

**Regression.** Official nine and hard twelve, strict judge, both modes: all pass, caught 15,348.6 / 0 and 23,227.5 / 1,000 mm3, unchanged (`regress-final.log`; also after faults 1 and 4: `regress-f1.log`, `regress-f4.log`, `regress-f8.log`). Quick self-check (port 8774): 19 of 20, the one failure `doors-refusal-has-do` as before (not mine) (`quick-final2.log`; also after fault 4).

**Seconds** (summed over the 24 new cases; `run.py`, then in-process best of two where given):
- Fast halves (`ways=False`): `run.py` 3.2 s before, 5.3 s now, most of it the first build in each process waiting for a worker; in-process 2.44 and 2.49 s before, 2.92 and 2.96 s now (+0.47 s, +19 %). Not "no slower": the extra is the judge's reach measure in the halves' proof (+0.45 s over 24, about 19 ms a part, profiled) and the dust given to the cavity (+0.09 s). I kept it because without the reach measure the engine passes bites the strict judge fails, which is fault 2.
- Halves with ways: `run.py` 32.2 s before, 38.5 s now; in-process 31.7 and 30.9 s before, 37.3 and 36.9 s now (+18 %): the local half proofs and reach measure behind fault 2, and the longer lifter step search behind fault 3.
- Guess: `run.py` 84.6 s before, 91.6 s now (budget-bound on several parts either way).

**Not fixed, or not checked.**
- Fast halves about 19 % slower and halves with ways about 18 % slower (above).
- Fins are not cut off the lumps: their volume stays in `mm3` (0.4 mm3 on a 109 mm3 slot) and a whole-lump lifter or slider still drags them; they are only ignored when reading contacts and given to the cavity when a way leaves them.
- 0.10 mm3 of chunky dust on angled-bosses-odd is still owned by nothing (under every limit).
- A lifter's offered step is shortened less (3 halvings) than a decision's (6); the share freed at the shortest step can be a little smaller than at a longer one (thread-bore: 80 mm3 offered now, 83 before).
- Guess results stopped by the budget still vary between runs; only the notes say so.
- Not checked: the app and window (the self-check drives them), budgets other than 8 s, parts outside the hard sets and the end cap and box.
