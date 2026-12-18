# Prometheus

> **Try it with Claude Code (Windows).** Clone this repository, open the folder in Claude Code and say *"set this up,
> then open my STEP file"* with its path. Claude reads [CLAUDE.md](CLAUDE.md), checks what this PC has
> (`./setup.bat -Check`), gets the ready-built app if it is missing (one zip of about 120 MB, checked; no compiler
> needed) and then drives the app for you. By hand: `./setup.bat` (Git Bash: `./setup.sh`), then `./run start`. To
> build it yourself instead: `./setup.bat -FromSource -WhatIf` (Git Bash: `./setup.sh -FromSource -WhatIf`) shows
> the plan first.
>
> The rebuild is in `prometheus/`: a native Windows app (`Prometheus.exe`) over a Python tool server that Claude
> drives. To try it and leave comments, read [TESTING.md](TESTING.md). Where it stands and what comes next is in
> [prometheus/native/NEXT.md](prometheus/native/NEXT.md). The rest of this page describes the small starting point it
> grew from.

Give it a STEP part and a pull direction; it builds the injection mold and shows it opening. The mold is glass, so the
part is always visible. This is a small starting point, meant to be rebuilt from the ground up (the prompt is below).

![The six-hook ring example, mold half open](docs/screenshot.jpg)

## Run it

Windows, Python 3.12.

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python start.py
```

It opens the finished example at http://127.0.0.1:8793. To build a mold yourself:

```powershell
.venv\Scripts\python start.py examples\lid-45-degrees.step --pull 0 0.7071 0.7071
```

Building needs [SolidCraft](https://github.com/tangency-labs/solidcraft) installed, because the engine uses its command-line
program to cut solids. Set `SOLIDCRAFT_CLI` if it isn't in `C:\Program Files\SolidCraft`. Looking at finished molds
doesn't need it. Keep your own parts inside this folder; the app refuses paths outside it.

## Rebuild it with Claude

Open this folder in Claude Code and paste this:

```text
Rebuild this app from the ground up. Treat the code here as a sketch to learn from, not a base to patch.

What the app is for: I give it a STEP part and it gives me the mold, so I can see how the part would be tooled. I want to
see which way each piece pulls and whether anything is trapped. Nothing else: no draft, filling, cooling or cost.

What it must do:
1. Part in, mold out, in under 5 minutes. I never have to pick faces.
2. Any pull direction, not only X, Y and Z. Sliders, lifters and ejector pins can sit at an angle too.
3. Every piece must really come out. Whatever can't is shown in red, never hidden.
4. The part is always visible through see-through mold pieces, and the pieces stay on screen whatever I click.
5. I can play the mold opening, drag it open by hand, and cut a section.
6. I can click a face and be told which piece forms it and how that piece pulls.
7. You can drive everything from outside (build, view, open, screenshot), so an agent can do the work and I just look.

The look: keep the feel of viewer/. Dark blue-grey, a faint grid, one small bar at the bottom, a short list of pieces,
and nothing I didn't ask for. No dashboards, no panels of numbers, no settings I have to learn.

How to work:
- First read README.md, viewer/, app.py and engine/mold.py, then run the example. Tell me in half a page what is worth
  keeping, what you would throw away, and the stack you would use. Wait for my yes.
- Then build the thinnest version that works end to end on examples/lid-45-degrees.step, and show it to me before you
  add anything.
- Make the other three examples work one at a time. After each, prove it with numbers: part + pieces fill the block, no
  two pieces overlap, and every piece moves out without hitting anything.
- Keep the code small. If a fix needs a special case for one part, stop and tell me, because the approach is wrong.
- Don't copy code, icons or styling from SolidCraft's interface: its licence doesn't allow that in another app.

What is wrong with the version here:
- The engine is about 4,000 lines of patches on patches, and hard to change.
- It is slow: seconds on a simple lid, 2 minutes on a ring with six hooks, and some parts never finish.
- It checks that the mold opens by sampling points, so a small catch can slip through.
- Clicking a face sometimes says it catches when a piece already frees it.
- It needs SolidCraft installed just to cut solids.
```

## What's here

| Folder | What |
|---|---|
| `viewer/` | The page: plain JavaScript and WebGL, no libraries |
| `app.py`, `start.py` | The local server: opens molds, runs builds, answers clicks |
| `engine/` | Builds the mold. Starts at `mold.py` |
| `faces/` | Reads a part's faces and works out which way they can release |
| `examples/` | Four made-up test parts |
| `results/` | One finished mold, so there is something to look at |

| Example | Pull | What it tests |
|---|---|---|
| `lid-45-degrees.step` | `0 0.7071 0.7071` | A plain lid that opens at 45 degrees |
| `angled-spout.step` | `0 0 1` | One slider at an angle |
| `skew-sliders.step` | `0 0 1` | Two sliders at different angles; two spots still catch, shown in red |
| `six-hook-ring.step` | `0 0 1` | Six lifters inside a ring |

The molds are for looking at how a part could be tooled. They are not checked for manufacturing.
