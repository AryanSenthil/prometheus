# Brief: a demolding score for caught steel (id `score`)

Read `prometheus/CONTRACT.md`, `prometheus/TOOLS.md` and the last sections of `prometheus/reports/engine.md`, `app.md` and `look.md` first. Two builders work from this brief at the same time, in different folders, against the field contract below. Keep to the contract exactly so the two halves meet.

## What the owner said

Looking at the issue list ("6 caught, each has a way out", one green chip per issue such as "lifter +Y 30°, then +Z"):

> "Do you like the idea of having a suggestion on 'has a way out'? I would rather prefer something metric, like a confidence score on the way out, or some form of a score, a demolding score. So on a high end, there is a way, we just have to be clever about it. On a low end, we just have to really think about breaking something. I think using that would be a good vector to measure."

And about the name tags on pieces: "It gives me the information in one click, and I can look at the others as well. That was a great friction-proof method."

So: the first thing he wants to read on an issue is how hard it is, as a number. The proved ways out are still needed (the agent acts on them), but they are detail, one click down. Nothing the app shows may read as the app choosing for him.

## The rule for the number

A score is only honest if every part of it is measured. No part of it may be a guess, a feeling or a learned weight. It is not a probability, so it is never called confidence: it is the **demolding score**, 0 to 100, with the facts it was made from beside it.

## Field contract

Each caught lump in the result gains `score`, next to `ways`:

```json
"score": {
  "value": 86,
  "band": "plain",
  "because": [
    {"fact": "frees", "value": 1.0, "text": "A lifter frees all of it."},
    {"fact": "kind", "value": "lifter", "text": "It takes two moves."},
    {"fact": "room_deg", "value": 20, "text": "The direction can swing 20° and still work."},
    {"fact": "stroke_mm", "value": 14.2, "text": "It needs 14 mm of travel."},
    {"fact": "thin_mm", "value": 3.1, "text": "The steel is 3.1 mm at its thinnest."}
  ]
}
```

- `value`: a whole number 0 to 100, or `null` while the ways are still being searched (the score arrives with the ways, see "fast halves").
- `band`, from the owner's two ends: `plain` 80 to 100 (a plain slider or lifter does it); `clever` 50 to 79 (there is a way, it needs care: an angle, an order or a cut); `hard` 20 to 49 (only partly, or only just); `break` 0 to 19 (think about breaking something: split the part or change the feature).
- `because`: the measured facts, most important first, one short plain sentence each. A fact that was not measured is left out, never filled in.
- Each part entry gains `score: {"value": lowest value among its caught lumps, "band": ..., "of": number of lumps}`; no caught steel, no `score`.

## Part E: the engine and the app (builder 1; owns `prometheus/engine/`, `prometheus/app.py`, `mcp.py`, `tool.py`, `TOOLS.md`)

Measure, for each caught lump, with the same proof the ways use (the judge's own sweep) unless you say plainly in `text` and in the report that a cheaper check was used:

1. `frees`: the share of the lump the best proved way frees (already known).
2. `kind`: the simplest proved way: one move (slider) or two (lifter).
3. `room_deg`: how far the best direction can swing and still free the whole lump. A wide cone forgives; one exact direction is fragile.
4. `stroke_mm`: the travel needed before the piece is clear of the part, and whether that travel fits (inside the block, clear of pieces already decided).
5. `thin_mm`: the thinnest section of the steel piece, if you can measure it soundly and cheaply; else leave it out.
6. When nothing frees it: what stands in the way in every direction tried. The part itself all round (a closed pocket) is the bottom of the scale. Only other tooling in the way is a different fact, and the text says so.

The formula lives in one small pure function in its own file, `prometheus/engine/score.py`, with its weights named at the top, so the owner can change it in a minute. First version, his to tune:

- no proved way: 0 when the part closes it in all round; up to 15 when some share comes free;
- else 100 × `frees` × (1.0 for one move, 0.85 for two) × (0.6 + 0.4 × min(`room_deg`, 30) / 30) × (1.0 down to 0.8 as the stroke grows from half the block to all of it) × (0.85 if the steel is under 1 mm at its thinnest);
- round to a whole number; the band follows from the number.

Rules: the score costs nothing on the fast path. It is worked out in the background search with the ways, inside a time budget, and a newer build drops an older search. `build(..., ways=True)` carries it directly. Report the added seconds per part. No rule looks at a file, case or part name. Do not edit the judge; run the strict judge on a result that carries `score` and report whether it accepts the extra field. If it does not, keep `score` out of the judged files and carry it through the app only, and say so.

In the app: the result the window reads carries `score` per lump and per part; `caught` leads with it, lowest first ("Issue 2 scores 34, hard: a slider frees only a third of it."); `free_lump` is unchanged. The first sentence stays one plain sentence to read aloud.

Checks: the nine parts of `prometheus/demo/assembly.step` with the pulls in `prometheus/demo/assembly.json`, and the parts in `swarm/hard-parts/hard-f/parts/` (the sealed pocket must come out at the bottom). For every lump: value, band, each fact. Say where the number looks wrong to you and why. Strict judge: official nine and hard twelve in both modes still pass. Timings before and after. Safety checks of the app again. Your test app runs on port 8772 with its own `--home`.

## Part W: the window (builder 2; owns `prometheus/window/` main files only)

- **The issue row leads with the score**: pin number, size, then the number and its band word. The green way-out chip leaves the row.
- **One click down**: clicking a row (or its pin on the model, or its timeline marker) opens it in place: the facts from `because`, then the proved ways as chips, with the resting preview they have today. Several rows can be open at once, and opening one closes nothing: this is the pattern he praised in the tags.
- The header line says the lowest score in place of "each has a way out", for example "6 caught · 3,780 mm³ · lowest 86".
- The parts bar keeps its count. Show the part's lowest score there only if it stays quiet; otherwise leave it to the header. Your call; say what you chose.
- While `value` is `null`: a quiet "scoring" mark in place of the number, replaced when the next result version arrives.
- A result with no `score` (older files) shows the ways as it does today.
- The number's colour: never the red of caught steel, never the green of the way-out lines, never a piece colour. Ink and a small four-step meter is enough.
- Keep everything else as it is: pins, stripes, lines, tags, hover cards, timeline, colours.

The engine side is being built at the same time, so make your own test data: copy a result folder and add `score` fields by hand exactly as the contract gives them, including one `null`, one `break` with no ways and one part with no `score`. Your test app runs on port 8771 with its own `--home`.

## Rules for both

- Stay in your own files. Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Stop only programs you started.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- Draw everything yourself. Copy nothing from reference pictures or any CAD program.
- Write your report section early ("Demolding score" in `prometheus/reports/engine.md` and `app.md` for builder 1, in `prometheus/reports/look.md` for builder 2) and keep it true. Say what does not work and what you did not check.
