# Brief: a slider the engineer chooses for a face (id `chosen-slider`)

Read `swarm/CONTRACT.md`, `prometheus/CONTRACT.md`, `prometheus/briefs/engine.md` and `prometheus/reports/engine.md` first. You own `prometheus/engine/` and nothing else. Add a section "Chosen sliders" to `prometheus/reports/engine.md`.

## What the owner asked for

He circled the four outer walls of a box-shaped part and said:

> "In a box like this, sometimes you want to try and avoid draft angles, because draft angles sometimes look weird. So even for the looks of it, what you do is you do molds on all 4 sides and molds on the bottom and 1 center cavity. And sometimes there's also complex other scenarios, but that's what I meant."

Earlier he called it "a 4-pull cavity or a core, along the sliders on the inside".

So: a wall that pulls with the cavity needs draft. He would rather have no draft, so he gives each wall its own slider that pulls straight out from it. Nothing is caught there. Nothing forces the slider. He chooses it.

## The gap

Today a `slider` decision can only free a caught lump (`at` picks the lump). A slider on a face that is not caught cannot be asked for. This is the product's central promise (the person decides, the tool shows what follows), so it has to work.

## What to build

A second form of the slider decision:

```json
{"id": "d7", "kind": "slider", "faces": [12, 15, {"at": [x, y, z]}], "dir": [x, y, z]}
```

- `faces` lists faces of the part: an index into the `faces` list that `read()` returns, or a point on the part (the face nearest that point, within 0.5 mm). Several faces make one slider (a wall and the rounded corners beside it, say).
- The slider is the steel between those faces and the outside of the block along `dir`: everything the faces' outline sweeps through on the way out, holes in a face filled in. It is taken from the cavity and the core only, never from a caught lump or from another side piece.
- It is proved like every other piece, with the judge's own sweep, in leaving order. What cannot leave is taken off the slider and stays where it was, and the decision's line says so. If nothing can leave (the direction runs into the part), the piece is not made and the note says what it runs into.
- The decision's line gains `formed_mm2`: how much of the chosen faces' area the piece actually forms, next to how much was asked for. The piece gains `forms`: the face indices it forms. `as_decision` reproduces it.
- A chosen slider and a slider from a lump must live together: a hole through a chosen wall still holds its own caught lump, and freeing that lump afterwards must still work or say plainly why not. Report what happens; do not hide it.
- So the app can turn a click into a face and list faces for the agent, each entry in `read()`'s `faces` gains: `first` and `count` (its run of triangles in `tri`), `normal` (outward, for planes) and `centre` (a point on the face). Solid order and triangles must not change.

Rules as before: nothing unproved is written as a piece; no rule looks at a file, case or part name; do not edit the judge; speed first (one chosen slider should add about a second, and the worker's kept state must still be used); no installs, no git commit.

## The second use case: a core that collapses

While this brief was being written the owner sent a tooling-concept drawing for a round end cap with features on the inside, and said: "Sometimes there are features on the inside, especially with the circular, but it's not possible to get the features inside without having a center pin and sliding it inside."

Open the drawing: `C:\Users\<user>\.claude\projects\C--Users-<user>-Documents-prometheus\<session>\tool-results\image-08142a9485fbf38c5588bd0fb2d6115ef3f478c84c644fd7f630bc520c5467cd.png`. Its six steps: closed; a side core retracts from a window in the wall; cavity halves A and B open sideways; the center pin withdraws along the axis, leaving room; five narrow core segments collapse inward and withdraw; five wide segments collapse inward and withdraw.

What that needs that the engine does not have:

1. **A pin the engineer places**: a round core pin along an axis (a diameter, or "fill this bore"), carved out of the core, that leaves on its own.
2. **An order the engineer sets.** Today the engine fixes the order (sliders, cavity, core, lifters) and proves each lifter with both halves already gone. Here the pin must leave first so the segments have room to step inward, while the steel around them is still in place. The proof has to follow the order asked for, and say which step fails if it cannot work.
3. **Pieces that move in the same step** (halves A and B; a set of five segments).

Do the box case first and finish it properly. Then take this one as far as you honestly can, in that order: the pin, then the order, then shared steps. The lip cup (`swarm/hard-parts/hard-f/parts/`, the cup with a lip inside the rim) is the nearest test part: a center pin along its axis that leaves first, then pieces that step inward into the room it left and withdraw. If you do not get to all of it, design the box case so this fits beside it, and write down exactly what it would take.

Suggested shapes, yours to improve: `{"kind": "pin", "at": [..], "dir": [..], "diameter_mm": 12}` for the pin, and an optional `"step": n` on any decision for the order (pieces with the same number move together; pieces without one keep today's order).

## Checks for the report

- **The owner's case**: `examples/skew-sliders.step`, pull 0 0 1. One slider on each of the four outer walls, each straight out of its wall. Then free the two hole lumps their proved way. Say exactly what comes out: pieces, what each forms, what is caught, seconds per step. The strict judge must pass at every step.
- The same on two other box-like parts from `swarm/hard-parts/hard-f/parts/` and on the lip cup.
- A face at an angle to everything (the 45 degree lid).
- A direction that runs into the part: not made, with a useful note.
- A wall and its two corner faces as one slider.
- Round trip through `as_decision`.
- Everything that passed before still passes: official nine and hard twelve in both modes under `swarm/judge/strict.py`, and the 24 odd pulls.
- What does not work, and what you did not check.
