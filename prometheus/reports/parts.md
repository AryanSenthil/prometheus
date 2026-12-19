# Job `parts`: five more synthetic part families, at the tester's scale

Started by Codex Sol (plan only; its run stopped when its credits ran out), continued by a Claude agent.

## Plan

- One OCP generator per family under `prometheus/tests/parts/make/`, sharing a small helper module
  (`shapes.py`, self-contained: boxes, cylinders, cones, lofts, fillets, booleans, STEP write and read-back check).
- The STEP files and a `cases.json` go in `prometheus/tests/parts/families/`. Each case carries the engineer's
  expected pull, every undercut built in (where, which way it escapes, the expected tooling), and the triangle count
  read back with the app's own reader (`prometheus.engine.read`, 0.02 mm, 0.2 rad).
- Families: (1) clamshell front shell with a lens window, snap hooks and screw bosses, about 40,000 triangles;
  (2) connector insert with about 50 pin seats with retention ledges, about 75,000 triangles; (3) threaded round cap
  with a living-hinge lid; (4) gear-pump housing with a bore across the pull and side ports; (5) thin-wall tray with
  1 degree draft, ribs and a drafted rim.
- `measure.py` runs Codex Sol's quick mold (staged at `incoming/sol/quickmold.py`, path passed in, not copied: the
  `quick` job owns its port) on each part, cold, and records its pull and lump count beside the engineer's.
- One exact build per part at the engineer's pull, 120 s budget, in the background, one part at a time; the time is
  recorded with that limit (the machine is loaded by other jobs).

## Results

Measurements are pending.
