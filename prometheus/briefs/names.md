# Brief: part names from the STEP file, and a demo assembly (id `names`)

Read `swarm/CONTRACT.md` and `prometheus/CONTRACT.md` first. You own `prometheus/engine/cad.py`, the `read` function in `prometheus/engine/__init__.py`, and a new folder `prometheus/demo/`. Nothing else. Your report goes to `prometheus/reports/names.md`.

The owner's real files come out of Fusion with many named components ("M4Holder:1", "Gasket:1", "TopCap:1"). The window is getting a components bar that lists them. Two things are missing.

1. **Names.** `engine.read(step_path)` returns one entry per solid with `tri` and `faces`. Add `"name"`: the name the STEP file gives that solid or the product it belongs to, or `None` when it has none. Open CASCADE can read names through `STEPCAFControl_Reader` and the XCAF document, or from the transferred entities; choose what works with the installed `OCP`. The order of solids and their triangles must not change at all: the judge and every saved session depend on solid numbers. The read is remembered in `prometheus/engine/cache/`; bump the cache key so old entries without names are not served.
2. **A demo assembly**, because the owner asked to "pretend as though there are multiple CAD models". Write `prometheus/demo/make_assembly.py`, which builds `prometheus/demo/assembly.step`: eight to ten solids in one file, each with a sensible component name in Fusion's style, laid out so they do not touch (a tidy arrangement, as parts on a table). Use the four parts in `examples/` and parts from `swarm/hard-parts/hard-f/parts/`, moved into place. Also write `prometheus/demo/assembly.json`: for each part its name, solid number and a pull direction that suits it (the pulls for the source parts are in `swarm/parts/cases.json` and `swarm/hard-parts/hard-f/cases.json`; turn a pull with its part if you turn the part).

Rules: Python is `C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe` (numpy, scipy, manifold3d 4.0, OCP). No installs, no downloads, no git commit. No rule may look at a file, case or part name to decide geometry. Do not touch the worker, the geometry code, the app or the judge.

Checks for the report:

- `read` on every file in `examples/`, `swarm/parts/` and `swarm/hard-parts/hard-f/parts/` gives the same number of solids and identical triangles as before your change (compare arrays), with `name` present.
- `python -B swarm/judge/strict.py run prometheus/engine` still passes 9 of 9.
- `read` on `prometheus/demo/assembly.step` returns your names in order, and each part builds with its pull from `assembly.json` through `engine.build` and passes `strict.py check`.
- The time `read` takes on a new file and on a repeat, before and after.
- What does not work and what you did not check.
