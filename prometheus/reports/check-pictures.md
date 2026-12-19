# Check of `pictures` (independent checker, Opus), 18 December 2026

Checked Codex Sol's `prometheus/engine/quick/pictures.py` at 3e5b7b3 against the brief (`pictures.md`) and Sol's
report (`prometheus/reports/pictures.md`). I looked at the 12 committed PNGs and at a sample of the stress runs below
with my own eyes, and measured the rest with an instrumented copy of `draw` (a probe that wraps `_balloons` and reads
the returned `hidden` lists; it lives outside the repository). **The machine was heavily loaded the whole time** (94 %
CPU across 128 logical processors, 52 Python processes from the other jobs), so every time below is slower than on an
idle machine and is not comparable one-for-one with Sol's.

## The pictures as an engineer sees them

What is right:

- The part reads. Grey shading, black creases and silhouettes, white ground; the housing's ribs, bosses, slots, side
  window and USB slot are all legible in the two isometrics. The opposite isometric really is from below (the slotted
  floor), with the pull still pointing up the page, which is correct because the camera keeps the pull as "up".
- Directions are right. I worked the camera through by hand for the housing (pull +Z, pull-side camera from
  -X -Y +Z): +X goes right-and-up the page, +Y left-and-up, +Z up. Balloon 1 (side window, slider -X) points
  down-left, out of the -X wall; balloon 4 (snap ledge, slider 0, +0.89, +0.45) points up-left. The parting view is
  a true top view (+X right, +Y up): the -X window's arrow points left, the +X slot's right, the +Y wall's ledges
  down (inward), the -Y wall's up (inward), the +Y side hole (11) up (outward). The view-direction convention is right
  too: the pull in the parting view is a dot in a circle (toward the viewer); in the across view, 11 (+Y, away from
  a camera on -Y) is a cross.
- Balloon numbers match the legend in every view; numbers are in the order of the `lumps` list.

What is wrong or weak (3e5b7b3, before my fix):

1. **Hidden steel was drawn as if it were in sight.** Every anchor got the same filled red dot on whatever surface
   lay in front of it. In the pull-side isometric of the housing, balloons 4, 5, 8 and 9 (snap ledges on the *inside*
   of the -Y wall, anchors at y = 3 mm) sat on the *outside* face of the front wall, and balloon 3 sat on a boss. An
   engineer reading "balloon 3" would look at the boss. Measured from the depth buffer: the part lay more than 1 % of
   its size in front of the anchor for 5 of 11 balloons in the pull-side isometric, 9 of 11 in the opposite
   isometric, 11 of 11 in the parting view and 11 of 11 in the across view. (In the parting view that is expected:
   caught steel is under an overhang along the pull, by definition.) **Fixed**, see below.
2. **The across-pull view says little on this housing.** It shows the blank outside of the -Y wall; the ledges on
   ±Y fall on the same pixels in pairs (2 with 4, 3 with 5, 6 with 8, 7 with 9), so two leaders end at one point and
   the arrows overprint. Lifter 7 (-Y, toward the viewer, a dot) is drawn under lifter 9 (+Y, a cross), so the picture
   shows 7 moving the wrong way. 2 and 4 move in opposite Y directions but both show the same up arrow, because the
   arrow is normalised to full length from its small in-plane part. Not fixed: picking a better "across" direction
   (or foreshortening the arrows and adding the dot/cross when the out-of-plane part is large) is a design choice
   for the owner and Sol.
3. **Leaders run through other lumps' dots.** The rule "no leader crossing a balloon" holds, but nothing keeps a
   leader off another lump's red dot: in the pull-side isometric, leader 7 passes through dot 11 on its way to dot 7;
   in the across view 9 leader segments pass through another lump's dot. In the parting view leader 11 runs ~350 px
   along the box's top outline and is hard to tell from the part's edge. Not fixed.
4. **Clusters.** On the drafted housing (17 lumps) balloons 12 to 17 sit around the centre bosses; in the parting
   view 13 and 14 and 12, 15 and 16 are a few pixels apart and their arrows cross, so you cannot tell which arrow is
   whose without the legend. Not fixed.
5. **Many lumps crashed `draw`.** At the default 900 px, 45 or more lumps raised `ValueError: Image is too small
   for this many balloons. Increase size.` (44 was the most that fit); 60 lumps gave no pictures at all, and so
   did `size=180` (the documented minimum) with the housing's 11 lumps. For an agent that has no other eyes, an
   exception is blindness. **Fixed**, see below.

## Fixes made (on `build/pictures`)

- **Rings for hidden steel.** `_part_image` now also returns its depth buffer; a new `_hidden` reads the depth at
  each anchor's pixel and calls the anchor hidden when the part lies in front of it by more than 1 % of the part's
  largest extent (1.6 mm on the 160 mm housing; scale-free, about two of the quick mold's voxels, whose pitch is the part span / 235 above 90 mm). Hidden anchors are
  drawn as an open red ring, in sight ones as the filled dot as before (same red, no new colour); the header says
  "RINGS ARE HIDDEN" when a view has any (and only if it fits). `draw` returns a third key, `hidden`, the ringed
  balloon numbers per view, so the agent that cannot see the PNG knows too. Housing result:
  pull-side 3, 4, 5, 8, 9; opposite 1 to 9; parting all 11; across all 11. I looked at the pull-side and across
  views after the change: the rings are clearly different from the dots and the caption sits under "DRAFT CAUGHT
  STEEL". I tried half the lump's own size as the threshold first and rejected it: it called the four -Y ledges
  "in sight" in the across view (3.0 mm of wall in front, threshold 3.6 mm).
- **Grow instead of raise.** When the two gutters cannot hold every balloon at the requested `size`, `draw` now
  grows the image in 10 % steps until they can, rather than raising. The docstring says so.
- `checks_quick_pictures.py` now asserts the `hidden` lists (one per view, numbers from the legend) and prints them.
- The 12 committed PNGs under `prometheus/reports/pictures/` were regenerated with Sol's own check script, so they
  show the rings.

## Sol's claims, held or not

| Claim (Sol's report) | Held? | What I measured |
| --- | --- | --- |
| Housing, 11 balloons a view, closest centres 39 px, 0 leaders through balloons, 0 crossings | **Held** | Sol's check, five fresh processes: 11 balloons, 39 px, 0, 0 in all four views every time. My own probe also counted 0 crossings and 0 leaders through balloons. |
| Housing draw 0.796 s median, 0.804 s worst (five fresh processes) | **Not reproduced; load-bound** | Sol's check, five fresh processes at 94 % machine load: 1.126, 1.145, 1.300, 1.313, 1.395 s (median 1.30, worst 1.40). Warm, in one process, 8 draws: 1.03 s CPU best, 1.16 s median. All under the 3 s ceiling; "about 1 s" on an idle machine is plausible, but I could not show it here. |
| Big housing 1.166 / 1.256 s; drafted 1.142 / 1.447 s | Not reproduced; load-bound | One run each after the fix, same load: big 1.54 s, drafted 1.74 s (34,980 and 45,020 triangles). Geometry claims for both held (11 and 17 balloons, 39 px, 0, 0). |
| All 21 tilted STEP files pass; 204 balloons; ≥ 29 px; no overlaps or crossings; slowest 0.677 s | **Held, wider** | There are 22 tilted solids (`pair.step` has two; Sol ran solid 0 only). I ran all 22 with each case's own pull from `cases.json`: 88 views, 268 balloons, all in frame, closest 29 px, 0 crossings, 0 leaders through balloons, slowest 0.887 s, median 0.652 s (under load). |
| Module import 0.029 to 0.053 s | Held only as Sol measured it | Sol timed it after the check had already imported the standard library. A fresh `from prometheus.engine.quick import pictures` took 0.10 to 0.14 s in five runs and 0.23, 0.55 and 2.1 s in three runs during load spikes. The time goes to `prometheus/engine/__init__.py` (hashlib alone 0.13 s), not to `pictures.py`; inside the app that package is already loaded. |
| No stdout | **Held** | 48 runs, 0 bytes printed. |
| Legend matches lumps | **Held** | Every one of the 48 runs: `n` 1..n, names in order; the check script also compares `mm3` and `feature`. |
| "I visually inspected the standard housing's four views…" | Cannot confirm | The brief says Sol cannot view images. The hidden-dot problem (balloon 3 on a boss, 4/5/8/9 on the outside of a wall) is the kind of thing a look would have caught. |
| Delivery: "the real branch tip remains at d843d57"; the work is in a bundle | **Stale** | The coordinator committed the work as 3e5b7b3 on `build/pictures`. |

## Stress runs (after the fix; before the fix in brackets where it differed)

Probe: an instrumented `draw` that records each view's balloon layout and reads `hidden`. Counts per view: balloons
in frame, closest centres, proper leader crossings, leaders within a balloon's radius, anchors closer than a dot's
diameter to another anchor (coincident), and leader segments passing through another lump's dot.

| Input | Result |
| --- | --- |
| Housing, 0 lumps | 4 views, no red, no caption, empty legend, 1.5 s. |
| Housing, 12 / 20 / 29 / 30 / 44 random lumps | All fine. From 29 lumps the labels drop to the small font (radius 10 px, 25 px apart). |
| Housing, 45 / 60 / 100 random lumps | **[ValueError, no pictures]** → now 990 × 713, 1197 × 862 and 2560 × 1843 px; 2.6 s for 60, 8.1 s for 100. I looked at the 60-lump pull-side view: no overlaps, but 30 balloons a side is a web of leaders. It can be read with the legend, slowly. |
| Housing at `size=180` (the documented minimum), 11 lumps | **[ValueError]** → now 261 × 188 px. |
| Housing plus a lump at each far bounding-box corner | Both in frame, arrows inside the image. |
| Housing plus an anchor 200 mm outside the part | The part shrinks to make room; no error. |
| Housing scaled to 2 mm and to 600 mm | Same layout and the same hidden lists as the 160 mm housing (5 / 9 / 11 / 11), so the layout does not depend on scale. |
| Housing with pulls tilted, +X and -Z; unknown action kinds (`pin`, none, no `dir`) | All draw; unknown kinds get no arrow and "none" in the legend. |
| 22 tilted solids (`incoming/tilted/`, cases' pulls) | See the claims table. 235 of 268 anchors are behind part of the part in their view; 11 coincident pairs; 41 leader segments pass through another lump's dot. |
| App's small parts: demo `skew-sliders`, `endcap`, `assembly` solids 0 to 2; `swarm/parts` `lid-turned`, `ring-turned` | 7 solids, 28 views, 84 balloons, all in frame, closest 29 px, 0 crossings, slowest 0.82 s. |

The fix itself costs nothing measurable: alternating Sol's original and the fixed module in one process, 8 draws
each, the best CPU times were 1.031 s and 1.000 s and the medians 1.156 s for both.

Pictures I looked at: the 12 committed PNGs before the fix; after it, the housing's pull-side and across views, the
60-lump pull-side view, four-hooks pull-side (hooks on the near walls ringed on the outside, far ones filled under the
hooks, all four arrows inward: right) and thread-bore parting (four thread lumps stacked on one ring, four leaders to
one point: expected looking along the axis, but that view tells the engineer nothing about them).

## Pictures I would send back

- `housing/across-pull.png`: a blank wall, four coincident pairs, lifter 7 shown moving the wrong way under 9.
  Suggested: choose the across direction that separates the most anchors (or draw two across views), and draw an
  arrow at its projected length with the dot or cross added when most of the move is toward or away from the viewer.
- `housing-drafted/parting.png`: balloons 12 to 17 bunched at the centre bosses; arrows crossing. Suggested: when
  anchors are closer than a dot's diameter, fan the leader ends a few pixels apart, or say "12, 15" on one balloon.
- Any view where a leader passes through another lump's dot (housing pull-side: 7 through 11). Suggested: include
  the dots in `_uncross_leaders`' test, or route the leader's elbow so the last segment clears other dots.

## Not checked

- Speed on an idle machine: every time here was taken at 94 to 99 % CPU load from the other jobs.
- `run.py quick` / `full`: not run (this job has no ports, and nothing in those checks calls the renderer).
- No caller in the app or tools uses `draw` yet; how the agent receives the PNGs and `hidden` lists was not tested.
- The quick mold's own lump positions and action kinds were taken as given; I judged only whether the pictures show
  them faithfully.
- Lumps closer together than a dot (coincident anchors) are counted, not fixed.

## How to reproduce

```powershell
python -B -m prometheus.tests.checks_quick_pictures            # housing, now also prints `hidden`
python -B -m prometheus.tests.checks_quick_pictures --step incoming/parts/housing-drafted.step --out <folder>
```
