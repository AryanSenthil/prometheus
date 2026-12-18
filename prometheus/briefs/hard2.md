# Brief: twelve new test parts from the owner's world, and what the engine does with them (id `hard2`)

Read `swarm/CONTRACT.md`, `prometheus/CONTRACT.md`, `prometheus/reports/engine.md`, then `swarm/hard-parts/hard-f/make_parts.py` and `swarm/hard-parts/hard-f/cases.json` to see how the last set was made. You write only `swarm/hard-parts/hard-g/` (new) and `prometheus/reports/hard2.md` (new). You change no code and fix nothing. Write the report early and keep it true.

## Why

The engine passes every part it has been shown: nine official cases and twelve hard ones. All of them were made before the owner described his real work. He designs housings and caps for luxury products, and gave two cases: a box whose walls must have no draft (a slider on every wall), and a round end cap whose inner features need a centre pin and a core that collapses in two sets. The engine has since gained sliders chosen for a face, a placed pin, an order set by the engineer, and fast halves. None of that has met a part it was not built on. Find where it breaks.

## What to make

Twelve parts, each a STEP file made by a script (`make_parts.py`, with the CAD library already installed; no downloads), each with one line saying what a product engineer would be trying to do with it and the pull he would pick. Keep them plausible as real molded parts, 20 to 120 mm. Cover at least:

1. A box with ribs inside and no draft on the outer walls.
2. A round cap with a ring groove inside the bore.
3. A housing with a window in one wall and bosses on another.
4. Snap hooks facing four different ways.
5. Bosses at an angle to everything.
6. An undercut closed in behind a wall, with no way out at all.
7. A thin lip all round an opening.
8. A grid of louvres.
9. A bayonet slot in a round wall.
10. Two undercuts whose side pieces would cross, so the order matters.
11. Ring grooves along a bore, like a coarse thread.
12. One of your own that you expect to be hardest.

## What to run

For each part, with the engine in `prometheus/engine/` and the strict judge (`swarm/judge/strict.py`), on the pull you named and on one awkward pull:

- halves only, then halves with ways, then guess mode: the judge's verdict, seconds, what is caught, the ways offered;
- the decisions the engineer would make for that part (a chosen slider on a face, a pin, an order, freeing a lump its proved way), each judged;
- `ways=False` against the default: same lumps or not.

`cases.json` in the same form as hard-f's, so the set can be run again with `python swarm/judge/strict.py run prometheus/engine` style commands (say exactly how).

## What to hand over

`prometheus/reports/hard2.md`: a table of the twelve (verdicts, seconds, caught), then **the failures and oddities, worst first**: a judge FAIL, a crash, a timeout, a piece that is plainly wrong though the judge passes it, a lump with no way where one plainly exists, a way that should not exist, a refusal with a useless note, a build far slower than its neighbours. For each: the exact command that shows it again, what you expected, and whether you think the fault is the engine's, the part's, or the judge's. Then what passed cleanly, and what you did not check.

## Rules

- Do not edit the engine, the app, the window or the judge. Run them; report what they do.
- No rule or note of yours may steer the engine by a part's name.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No installs, no downloads, no git commit, no git push.
- Never call port 8765 or use the `mcp__prometheus__*` tools. Stop only programs you started.
- Other builders share this machine, so timings are noisy: say so, and time the slow ones twice.
