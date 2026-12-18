# Prometheus swarm: the rules everyone shares

Many agents are working on this at once, each in its own copy of the repo. Read this whole page before you do anything. Your own job is in `swarm/briefs/`.

## What Prometheus is

A product engineer hands over one or more molded parts as a STEP file and says which way each one should pull. Prometheus shows, in seconds, what tooling that decision turns into: the pieces of steel around the part, which way each piece moves, and what is caught and cannot come out. The engineer talks to an AI agent, which drives Prometheus through tools. A window shows the result and lets the engineer point at faces.

What it produces is a **tooling concept**, not a mold design. It is "a whiteboard that pushes back": you sketch a decision on it and, because real geometry is underneath, it tells you when the decision does not work.

What the owner cares about, in order:

1. **Speed.** Seconds per build. Earlier versions took minutes or hours and were useless for thinking.
2. **Any angle.** Pulls at 15 or 45 degrees are normal. An earlier version only allowed X, Y and Z and had to be thrown away.
3. **Truth.** Every piece must really come out. Whatever cannot is shown as caught, never hidden.
4. **Not perfection.** Curved faces as small flat triangles are fine. This is for looking and deciding.
5. **The person decides.** The app shows consequences. It does not judge, and it does not redesign the part.

Out of scope: mold bases, plates, pillars, cooling lines, gates, filling, cost, and where parting lines fall.

The older code in `engine/`, `faces/`, `viewer/`, `app.py` and the README is background. It records ideas that were tried and things that went wrong. It is not a specification, and nothing in it has to be kept. Do not copy code, icons or styling from the SolidCraft CAD program.

## Hard rules for every agent

- **Stay in your folder.** Write only inside the folder your brief names. Never edit `swarm/judge/`, `swarm/parts/`, `swarm/CONTRACT.md`, another agent's folder, or anything outside `swarm/`.
- **No downloads.** No `pip install`, no package managers, no fetching code or assets from the internet, unless your brief says otherwise. Python is at `C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe` with `numpy`, `scipy`, `manifold3d` 4.0 and `OCP` (Open CASCADE). Web pages use plain HTML, CSS and JavaScript with no libraries and no build step.
- **No special cases.** Code must never look at a file name, a case name or a part name to decide what to do. If something only works with a rule made for one part, the approach is wrong: say so in your report.
- **Do not run `git commit`, `git push` or any git command that changes history.** Leave your files in place. They are collected afterwards.
- **Do not weaken the judge to pass it.** If you believe the judge is wrong, say exactly why in your report.
- **Be honest in your report.** Say what works, what does not, and what you did not check. A failing number stated plainly is worth more than a passing one you are unsure of.
- **Finish with a report** at `swarm/reports/<your-id>.md`: what you built, the scoreboard or what to look at, what you would do next, and anything you want the owner to decide. Plain language, under one page.

## The job file (what an engine is given)

```json
{
  "step": "C:/full/path/to/file.step",
  "parts": [
    {"solid": 0, "name": "lid", "pull": [0, 0.7071, 0.7071]}
  ]
}
```

`solid` is the index of the solid inside the STEP file, in file order. A file can hold several parts, each with its own pull. The pull is a direction in the STEP file's own coordinates and can point anywhere.

## The result folder (what an engine writes)

`mold.json` plus binary STL meshes. All meshes are closed solids in millimetres, in the STEP file's own coordinates.

```json
{
  "format": "prometheus-mold-2",
  "engine": "your-engine-name",
  "parts": [
    {
      "name": "lid",
      "pull": [0, 0.7071, 0.7071],
      "part": "lid/part.stl",
      "block": "lid/block.stl",
      "pieces": [
        {"name": "slider-1", "role": "slider", "mesh": "lid/slider-1.stl",
         "moves": [{"dir": [1, 0, 0], "mm": 60}]},
        {"name": "cavity", "role": "cavity", "mesh": "lid/cavity.stl",
         "moves": [{"dir": [0, 0.7071, 0.7071], "mm": 80}]}
      ],
      "caught": [
        {"name": "caught-1", "mesh": "lid/caught-1.stl", "note": "why it cannot come out"}
      ],
      "seconds": 0.9
    }
  ]
}
```

- `block` is the whole lump of steel the mold is cut from, part included. Any closed solid that contains the part.
- `pieces` are listed **in the order they leave**. The first one leaves first.
- `role` is one of `cavity`, `core`, `slider`, `lifter`, `pin`.
- `moves` are straight translations done one after another. A slider has one. A lifter usually has two: a short step, then the way out. `mm` is how far the window should show it travel.
- `caught` is steel that cannot come out. It must be listed. It is never moved.
- You may add extra fields. The judge ignores what it does not know.

## How the judge measures (it trusts nothing you say)

Run it yourself as often as you like:

```
C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe -B swarm\judge\judge.py run swarm\engines\<your-folder>
C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe -B swarm\judge\judge.py check <a-result-folder>
```

`run` calls `build.cmd <job.json> <out-folder>` in your engine folder for every case in `swarm/parts/cases.json`, times it from outside, and judges the result. For each part it checks:

1. **Fill.** Part + pieces + caught lumps add up to the block. Nothing is missing and nothing is outside.
2. **Overlap.** No two bodies share space (deeper than 0.01 mm).
3. **Opening.** Pieces leave in the listed order. Each move is swept as a whole solid, not sampled. Every move but the last is swept for its `mm`. The last move is swept far beyond the block, so the piece must be able to leave completely. Nothing may bite deeper than 0.02 mm into the part, a caught lump, or a piece that has not left yet.
4. **Caught volume.** Less is better, but only when 1 to 3 pass. Hiding a lump fails the fill check. Calling a trapped lump a slider fails the opening check.
5. **Time**, in seconds, measured from outside, start-up included. The limit is 300 seconds a case. The target is under 3.

The nine cases are the four example parts, the same four turned in space with the pull turned with them (the numbers must not change), and one file holding two parts. `swarm/engines/reference/` is a small working engine that passes every check and frees nothing: it leaves 15,348 mm3 caught across the nine cases. That is the baseline to beat.

Helpers you may import from `swarm/judge/solids.py`: `load`, `from_triangles`, `write_stl`, `sweep`, `clean`, `bite`, `thickness`. Reading its 100 lines is the fastest way to understand the judge.

## Where things go

```
swarm/engines/<lane>-<id>/     one engine each, with build.cmd
swarm/windows/<look>-<id>/     one window each, with index.html
swarm/vocabulary/<id>/         the tool list and a tool server
swarm/hard-parts/<id>/         new test parts with known answers
swarm/samples/                 ready-made result folders for the windows to show
swarm/reports/<id>.md          every agent's final report
```
