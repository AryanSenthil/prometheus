# Brief: the order belongs to the engineer, halves included (id `order`)

Read `swarm/CONTRACT.md`, `prometheus/CONTRACT.md`, `prometheus/briefs/engine.md`, `prometheus/briefs/chosen-slider.md` and `prometheus/reports/engine.md` first. You own `prometheus/engine/` and nothing else. Add a section "Order, names, fast halves" to `prometheus/reports/engine.md`.

Three parts, in this order. Finish a part, run its checks, write its lines in the report, then start the next. The last refill of your credits lasted one 25-minute run, so a part left half done must break nothing: the regression checks at the end of this brief must pass after every part.

## Part 1: a step for the cavity and the core

The owner's drawing for a round end cap opens in this order: side core out; halves A and B open; the center pin withdraws; five narrow segments collapse and withdraw; five wide segments collapse and withdraw. He sets that order. The tool proves it or says which step fails.

Today any slider, lifter or pin can carry `"step": n`, but the two halves cannot. The order is fixed as: unnumbered sliders and pins, numbered pieces, cavity and core, unnumbered lifters. So he cannot say "the cavity opens first, then the pin", or "the core stays until the segments are out".

Build a decision that gives a half its step:

```json
{"id": "d9", "kind": "order", "piece": "cavity", "step": 2}
```

- `piece` is `"cavity"` or `"core"`. A half with a step joins the numbered pieces at that step. Both halves may share a step with each other or with other pieces (they move together). The last order decision for a half wins.
- The full order becomes: unnumbered sliders and pins; steps in number order, halves included; halves without a step; unnumbered lifters.
- The proof follows the order asked for, with the judge's own sweep: a half that leaves early is swept against everything still in place, and every later piece is proved with that half gone.
- If the order cannot work, the decision's line says `made: false` and its note names the piece that is in the way and the step where it fails, in plain words. The mold that is written keeps the last order that was proved. Nothing unproved is written.
- A lifter rides on a half (`leaves_with`). Say in the report what happens when its half is asked to leave before it, and make the note for that case useful.
- The half carries `step` in the result, and `as_decision` on it gives the order decision back.
- An order decision should cost about what one added slider costs now (a second or less on the usual pulls), using the worker's kept state.

Checks for Part 1:

- The lip cup with its collapsing core (the sequence in `prometheus/engine/scratch/cs_cup4.py`): cavity at step 1 before the pin; then cavity after the last segment set; then core at the same step as the pin. For each, what was proved, seconds, and the strict judge's verdict.
- `examples/skew-sliders.step`, pull 0 0 1, four wall sliders, then cavity at step 1 with the sliders numbered 2: proved or refused, with the note.
- An order that cannot work, with the note it gives.
- Round trip through `as_decision`.

## Part 2: a name the engineer's side can fix

The app shows pieces by name. After an undo, `slider-4` can become `slider-3`, and the agent then points at the wrong piece. The app will keep names steady, and needs the engine to accept them.

- A decision may carry `"name"`. The piece is written under exactly that name when it fits its kind (`slider-N`, `lifter-N` or `pin-N`, N a whole number from 1) and no other piece holds it. Otherwise the decision's line says `made: false` with a note.
- Pieces without a name are numbered as today, skipping any number a named piece holds.
- Run the strict judge on a result whose numbers have a gap (`slider-1`, `slider-3`). If it refuses the gap, report that and stop this part there. Do not edit the judge.

## Part 3: halves at any pull, fast

Speed is the owner's first wish, and he sets pulls at any angle. On the usual pulls halves take about a second. On odd pulls a halves-only build takes 3 to 8 s (median about 4 s on the set of 24), because the first proved way out is looked for on every caught lump before anything is returned.

- `build(..., ways=False)` returns the halves and the caught lumps with no ways, and nothing else changes. The default stays as it is, so the app works untouched.
- A way to get the ways afterwards from the kept state, for one lump or for all, inside its own time budget. Suggested: `ways(built, lump=None, budget=...)`. The shape is yours; describe it exactly in the report so it can go into the contract.
- Aim: `ways=False` on the 24 odd pulls with a median under 1.5 s and none over 3 s. Report the real numbers, before and after, and where the time goes if you miss.

## Rules, as before

- Write only inside `prometheus/engine/` and your report. Scratch files go in `prometheus/engine/scratch/`.
- No rule may look at a file name, case name or part name.
- Do not edit the judge. Run it and report what it says.
- Do not edit `prometheus/CONTRACT.md`. Put the exact contract lines you propose in the report.
- No installs, no downloads, no git commit, no git push.
- Port 8765 is the owner's running app. Never call it or start anything on it.
- Nothing unproved is written as a piece. Say what does not work and what you did not check.

## Regression checks, after every part

- Official nine and hard twelve under `swarm/judge/strict.py`, halves mode and guess mode (`PROMETHEUS_GUESS=1`).
- The 24 odd pulls.
- The box case and the collapsing core from `prometheus/briefs/chosen-slider.md` still give what `prometheus/reports/engine.md` says they gave.
