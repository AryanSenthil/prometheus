# Brief: the engine (id `engine`)

Read `swarm/CONTRACT.md`, then `prometheus/CONTRACT.md`. You own `prometheus/engine/` and nothing else. Your report goes to `prometheus/reports/engine.md`.

## What you start from

- `swarm/engines/free-f1/` is the best engine from round 1 (report: `swarm/reports/free-f1.md`). Copy what you need from it into `prometheus/engine/` and make that folder stand alone as a package. `swarm/engines/solids-a1/` solved the same cases a different way in half the code; borrow from it freely.
- `prometheus/engine/__init__.py` is a stand-in that wraps free-f1. Replace it. Keep the three functions `read`, `build`, `save` exactly as the contract gives them: another builder is writing the app against them right now.
- The judge is `swarm/judge/judge.py` (`check <result-folder>`, `run <engine-folder> [case ...]`) and its helpers in `swarm/judge/solids.py`. A stricter one is in `swarm/hard-parts/hard-f/strict.py`; another builder is moving it into `swarm/judge/` this round. You may not edit either.
- Test parts: the nine official cases (`swarm/parts/cases.json`), twelve harder ones with known answers (`swarm/hard-parts/hard-f/`, run with `run_engine.py`), and 24 pulls nobody designed for (`swarm/hard-parts/offpull.py`).

## What to build, most important first

1. **The person decides.** With no decisions and `guess` off, a build gives the cavity, the core and the caught lumps, nothing else. Each caught lump carries `at`, a `note`, and up to three proved `ways` out. Decisions (`slider`, `lifter`, `ejector`) are carried out exactly as given, in the direction given, and each gets a line in `decisions` saying whether it was made, how much it freed, how much it left, and what stopped it. Read the contract for the exact fields.
2. **Nothing unproved is written as a piece.** Before saving, sweep every piece along its whole path with the judge's own `sweep` and `bite` at the judge's limits, in leaving order, against the part and everything not yet gone. A piece that bites is not a piece: its steel goes back to caught with a note. Round 1 failed 3 of 24 odd pulls by a hair (a piece grazing its neighbour by 0.02 to 0.10 mm) because the engine trusted its own faster sweep. After this change a result should never fail the judge's opening check. If you can find the cause of the graze, fix it too.
3. **A guess on request.** `guess=True` frees everything it can the way free-f1 did, after applying the decisions it was given. Guessed pieces have `"by": "guess"`. Every side piece has `as_decision`; feeding those back with `guess` off must rebuild the same pieces.
4. **Speed.** Three seconds for an ordinary part with the package already imported. `budget` is a hard ceiling that covers every stage, including the final proof. Round 1 had builds of 10 to 53 seconds on odd pulls; that must not happen. What the budget cuts off is listed as caught, with a note that says it was not worked out.
5. **Lifters the way toolmakers build them.** After the short step, try leaving with the core (against the pull) before leaving with the cavity. Say which in the piece (`"leaves_with": "core"` or `"cavity"`).
6. **Faces for pointing.** `read()` returns for each solid the list of STEP faces with kind, area, and for cylinders and cones a point on the axis, the axis direction and the radius (Open CASCADE's `BRepAdaptor_Surface` gives these). The app uses it for "along this hole".

So the judge can score guess mode, `build.cmd` turns `guess` on for every part when the environment variable `PROMETHEUS_GUESS` is `1`.

## Checks to run and put in your report, as tables with real numbers

- **Halves only** (`judge.py run prometheus/engine`): 9 of 9 pass, and on the hard twelve the caught volume matches `two_halves_mm3`.
- **Guess** (`PROMETHEUS_GUESS=1`): official nine and hard twelve through the judge, with caught volume and seconds. Round 1 reached 9/9 with nothing caught and 12/12 with 14 of 14 answers right. If the proof step sends something back to caught, say which and why.
- **Round trip**: for every case, guess, collect `as_decision`, rebuild with those decisions and `guess` off. Same caught volume within 1 percent, and the judge passes.
- **Odd pulls**: all 24 in `swarm/hard-parts/offpull.py`, guess on. Pass count, caught volume, slowest build.
- **Decisions by hand**, at least: a way taken from `ways` (made); a direction that runs into the part (not made, with a useful note); a direction that frees only a share; a lifter with `step_mm` given; an ejector that is fine; an ejector that would cross the part (not made).
- **Stricter judge**: run `swarm/hard-parts/hard-f/strict.py` on your results and report what it says. Do not tune to it; report it.
- **Time**: seconds per case with the package imported, first read of a new file against a repeat, and the slowest build you saw.

Say plainly what does not work and what you did not check.
