# Testing Prometheus

This is the place to come back to with comments. Try the app, then write what you found under
[Comments](#comments) at the bottom. Each comment gets a number, and the next round of building starts from that list.

Prometheus turns an engineer's decisions (which way a part pulls, which sliders, in what order) into a tooling
concept you can open, cut and judge in seconds. You talk to Claude, and Claude drives the app. The mouse is for
looking and pointing.

## Start it

**On the owner's computer:** double-click `prometheus\native\start-prometheus.bat`. One window opens. Then tell
Claude what to open.

**On another computer** (not tried yet on a second one, so expect a comment or two here):

1. Python 3.12, then the packages:

       python -m venv .venv
       .venv\Scripts\pip install -r prometheus\requirements.txt

2. The browser version needs nothing else:

       .venv\Scripts\python -B prometheus\app.py --port 8765

   and open `http://127.0.0.1:8765/`.
3. The native window (`Prometheus.exe`) has to be built first. What it needs is listed in
   `prometheus\native\README.md` under "What you need to build it". Then run `prometheus\native\build.bat` and
   `prometheus\native\start-prometheus.bat`.
4. To let Claude Code drive it, copy `prometheus\mcp.example.json` to `.mcp.json` in the repository folder and put
   your own paths in it.

Keep **one window** on the app at a time. The tools talk to the window that asked last, so the browser page open
beside the native window takes the tools away from it.

## Three things to open

Say it to Claude, or call the `open_file` tool with the path.

| say | file | what it shows |
|---|---|---|
| "open the demo" | `prometheus\demo\session.json` | nine parts, several with caught steel, scores and ways out |
| "open the box" | `prometheus\demo\usecases\box\session.json` | a slider chosen for every wall, in an order |
| "open the end cap" | `prometheus\demo\usecases\endcap\session.json` | a center pin, a collapsing core in ten lifters, four steps |

## What to try

Tick what you tried. A line that did not behave as written is a comment.

| # | try this | you should see |
|---|---|---|
| 1 | Left drag, right drag, wheel | The mold turns, slides, zooms toward the cursor. Nothing jumps, and a drag is never taken for a click. |
| 2 | A 3D mouse, if you have one | The view turns, slides and zooms. **Never tried on a real device: say which directions feel wrong.** |
| 3 | Drag the playhead on the timeline; Space; the arrow keys | The mold opens piece by piece in the decided order. Pieces with the same step move together. |
| 4 | Click a part in the bar on the left, or the arrows bottom right | That part and its tooling show. The timeline stays where it was. |
| 5 | The switches: L, I, W, A | Labels, Issues, Ways, All parts go on and off. The camera and the timeline do not move. |
| 6 | Rest the cursor on a row of the issue list | That issue lights on the model, the others go quiet. |
| 7 | Ways on, open an issue row, rest on a green chip | That way out plays on the model. Nothing is decided by looking. |
| 8 | S, then click any face of the part or of any mold piece | A cut lies on that face, looking into the material. Cut faces are filled in each body's colour. |
| 9 | Drag the arrow on the cut, drag the ring, type a distance, flip | The cut pushes, turns, jumps to the distance, shows the other side. Some of the part always stays. |
| 10 | Esc | Leaves the cut. |
| 11 | Ask Claude: "what is caught on this part?" | The lumps, hardest first, each with a demolding score and its proved ways out. Claude does not choose for you. |
| 12 | Click a face, then ask Claude: "cut on that face" or "put a slider on that face, straight out" | The app does it and says in one sentence what came of it. |
| 13 | Ask Claude: "show me issue 2 going out" | That way plays on the model while you talk it over. |
| 14 | Open one of your own STEP files and give it a pull | Two halves in a second or two; what is caught, in red. **This is the test that matters most.** |

## Known before you start

So that nobody spends a comment on these. The full list is in `prometheus\native\NEXT.md`.

- The window has no "open file" of its own yet. An agent opens files.
- Camera moves jump (home, fit, switching part).
- On a closed mold a click goes through the see-through halves to the part. Open the mold a little to click a half.
- A picked issue keeps its card on screen until "Show all" or Esc.
- Tags stay for pieces a cut has removed.
- The section was built the way section-by-face usually works in CAD. It was **not** compared with SolidCraft's own
  section tool, so say where it differs from what your hands expect.
- Every click and drag so far was sent by a script. How it feels in a real hand is exactly what is being asked.

## How to leave a comment

Easiest, in the app window: press **C** (or the **Comment** button at the top right, beside the home button), type
what you did and what you saw, and Save. Or tell Claude, "add a comment", in your own words: Claude saves exactly
what you said. Either way the comment is saved as `feedback\C-001.md` (the next free number) in the folder that
holds the `prometheus` folder, with `C-001.jpg`, a picture of the window as it was, and a note of what was on screen
(the file's name, the part, the timeline, the switches, the cut, the build). Nothing is sent anywhere: zip the
`feedback` folder and send it back by hand. You can also edit this file yourself.

One comment, one thing. Copy this and fill it in:

    ### C-000 · 2026-12-18 · your name
    - **Where:** the window (which panel), or which tool
    - **I did:** what you clicked or asked, on which part
    - **It did:** what happened
    - **I wanted:** what should have happened
    - **How much it matters:** stops me / slows me / an idea
    - **Picture:** file name, if there is one
    - **Status:** open

Status goes `open`, then `planned`, then `fixed in <commit>`, then `checked by <name>`. A comment is closed by the
person who made it, not by whoever fixed it.

## Comments

### Open

Nothing yet. The first comment is C-001.

### Closed

Nothing yet.
