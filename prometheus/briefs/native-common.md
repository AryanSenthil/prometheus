# The native window, second wave: what all three jobs share

`Prometheus.exe` (in `prometheus/native/`) is a working skeleton: a Win32 window on OpenCASCADE's viewer with
Dear ImGui over it, a hidden Python tool server as helper, the bridge, the part from the STEP file's exact
faces, the mold pieces from the engine's meshes, mouse and 3D mouse. Three builders now add to it at the same
time, each in their own copy of the repository:

| job | id | what | owns |
|---|---|---|---|
| B | `native-b` | section by clicking a face | `src/modules/section*.{cpp,h}` |
| C | `native-c` | panels, switches, issue list, timeline, globe | `src/modules/panels*.{cpp,h}` |
| D | `native-d` | caught view, piece colours, name tags, hover cards, showing a way | `src/modules/caught*.{cpp,h}` |

The three copies are joined afterwards. So: **work in your own files.** Read `prometheus/native/README.md`
first; it says which hooks the core gives every module (`setup`, `resultArrived`, `bridgeCall`, `viewKey`,
`shown`, `addState`, `input`, `draw3d`, `drawPanels`) and what the shared state holds. You may add files
under `src/modules/` freely (they are built automatically). If you truly need a change in a core file
(`app.*`, `scene.*`, `viewer.*`, `calls.cpp`, `overlay.*`, `state.h`, `main.cpp`, `mesh_prs.*`,
`timeline.*`, `result.*`), keep it small and general (a new hook, a new field, a getter), never a rewrite,
and list every such change with its reason at the top of your report: two other people are editing the same
tree and somebody has to join it.

## The reference is the browser window

The owner approved the browser window's look and behaviour piece by piece over two days. It is in this
repository and it runs: `prometheus/window/` (`app.js`, `style.css`, `pm-gl.js`, `index.html`). **Port it;
do not redesign it.** Same words, same colours, same sizes relative to the window, same keys, same things on
hover. Where ImGui's stock widgets do not look like it, draw your own with the draw list (rounded white
cards, soft borders, pills). A light theme, Segoe UI, no stock ImGui grey windows with title bars.
Run the browser window beside your work (your own server on your reference port, your own browser tab) and
compare the same session in both. Background reading: the top sections of `prometheus/reports/look.md`,
`prometheus/TOOLS.md`, and the report of the skeleton, `prometheus/reports/native-a.md`.

What the owner has said, which decides doubts:

- "As long as in the actual app it is not junky … as long as we can move it well." How it moves comes first.
- "Too much information translates to slop." Little on screen; detail on hover or click.
- The app shows consequences and never decides. The agent and the engineer decide in conversation.
- Red is only for caught steel. Touching pieces never share a colour. Cavity blue `#3d7be0`, core teal
  `#14a394`, caught red `#e5483f`, a way out green `#1a9e4b`, sliders purple to pink, lifters indigo.
- Score bands and words: Plain 80 and up, Moderate 50 to 79, Hard 20 to 49, Revise 0 to 19.
- The timeline never resets and nothing moves the camera or the timeline unless he asked.
- He uses a 3D mouse; there are no orbit buttons; a faint globe shows which way is up.

## Where things go on screen (so three jobs do not land on the same spot)

Follow the browser window's layout. In short: C owns every panel and sets `state.covered` each frame. B
draws only its own Section button, shortcut chips and cut bar, where the browser has them, from one function
that returns their rectangle. D draws tags and cards that belong to the model: use the background draw list
so they sit under C's panels, and keep them out of the area in `state.covered`.

## Moving must stay as good as it is

- A drag that starts on the model keeps going when the cursor crosses a panel or a tag. A drag that starts on
  a panel never moves the model. A click is still a click when the hand moves a few pixels (the skeleton's
  rule; do not loosen or tighten it without saying so).
- Measure with `--spin 600 --size 1920x1080` on the nine-part demo with All parts on, before and after your
  work. Drawing time must stay under 4 ms median and no frame may pass 33 ms. If something you add costs
  more, make it cheaper (build geometry once, not every frame).
- Nothing on the window's thread waits for the network or the disk.

## Build, run, test

- `prometheus\native\build.bat` builds into `prometheus\native\build\` in your own copy.
- `build\Prometheus.exe --port N --home <your scratch folder>` plus the test flags in the README. Add flags
  for your own checks if you need them (in `options.*`, small) and list them in the README under your heading.
- Sessions to try: the nine-part demo (`prometheus/demo/assembly.step`, pulls in
  `prometheus/demo/assembly.json`), the owner's box (`open_file` on
  `prometheus/demo/usecases/box/session.json`), the end cap (`prometheus/demo/usecases/endcap/session.json`).
  Tools are called with `POST http://127.0.0.1:N/tool/NAME` and a JSON body (see `prometheus/tool.py`).
- Pictures with `--shot`, kept in `prometheus/native/pictures/` with your job's letter in the name. Look at
  every picture you put in the report.
- At the end: a clean build, then `python -B prometheus/tests/run.py quick --port <your self-check port>`.

## Report

`prometheus/reports/native-<your letter>.md`, written early and kept true: what works with the command and
what came back, side-by-side pictures against the browser window, frame times before and after, every change
outside your own files, what does not work, what you did not check. Add your notes to the README only under
your own heading.

## Rules

- Ports: B has 8781 (app), 8782 (browser reference), 8783 (self-check). C has 8784, 8785, 8786. D has 8787,
  8788, 8789. Port 8765 is the owner's running app: never call it, never start anything on it, never use the
  `mcp__prometheus__*` tools, never run `start-prometheus.bat`. Always pass `--port`.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. OpenCASCADE is 8.0.1: read its
  headers in `C:\Users\<user>\Documents\prometheus\.swarm\vcpkg\installed\x64-windows-release\include\opencascade\`.
- No installs, no downloads, nothing leaves this computer. No git commit, no git push.
- Stop only programs you started, by process id. Close every window and browser tab you opened (never touch
  a tab you did not open). The owner is asleep; nobody can approve anything, so if something needs approval,
  do not do it, work around it and say so.
- Draw your own artwork and icons. Copy nothing from any CAD program.
- No rule keyed on a file name, a case or a part name. Nothing unproved is written as working.
- Words on screen are plain English, short, no jargon, no dashes used as punctuation.
