# Prometheus.exe: where it stands and what is next

Written by the coordinating session on 18 December 2026, about 02:15, after joining the night's work.
To try the app and leave comments, use `TESTING.md` in the repository folder.
Everything below was run on the joined build unless a line says otherwise.

## How to start it

**Switched over on 18 December, 11:30.** The native app is now your Prometheus on port 8765, and `draft` holds this
build (the folder `.swarm\draft`).

1. Double-click `prometheus\native\start-prometheus.bat` (on the owner's computer the repository is the folder
   `.swarm\draft`). The window starts the tool server itself and stops it again when the window closes.
2. Tell Claude what to open. The `mcp__prometheus__*` tools now drive this window. After a start nothing is open; your
   last session is `prometheus\sessions\assembly-10\session.json` in the draft folder (the nine parts, 15 decisions).
3. Move it by hand: left drag turns, right or middle drag pans, the wheel zooms at the cursor. A 3D mouse should work as
   soon as it moves (see "Not checked").
4. Section by face: press S or the Section button, then click any face of the part or of any mold piece.

Three things to know:

- **One window at a time.** The tool server talks to the window that asked last. The browser page
  (`http://localhost:8765/`) open beside the native window would take the tools away from it.
- **The browser version is kept** as the preview named `prometheus-browser` on port 8764 (`.claude\launch.json`). It
  no longer starts by itself on 8765.
- **A Claude session that began before the switch-over** does not know the new `view` arguments (`section_on`,
  `section_depth`) through the MCP tools. A new session does.

Rebuild after a code change: `prometheus\native\build.bat` (about 20 s; 2 minutes from nothing). Build notes and the
test flags are in `README.md` beside this file.

## What works

- **A real app.** `Prometheus.exe` is the window in C++ (Win32, OpenCASCADE 8.0.1, Dear ImGui). It starts the Python
  tool server hidden and stops it when the window closes or is killed. It refuses to start without `--port`.
- **It moves well.** Drawing a frame takes 1.6 to 1.9 ms (median) at 1920x1080 with all nine parts, labels, issues and
  a cut on; the slowest drawn frame in 600 was 5 to 7 ms. The screen's 60 Hz is the limit, not the app.
- **Mouse.** A 300 px drag turns 71 degrees, tilt stops at 89 degrees either way, the wheel zooms to the cursor (it
  drifted 0.14 mm), a drag is never taken for a click. Checked through the window's own mouse messages.
- **Section by clicking a face.** On the part's real STEP faces and on any piece. A handle on the model pushes and
  turns the cut; the bar has Face, X, Y, Z, Pull, Across, View, a distance box and flip. Cut faces are filled in each
  body's colour, the part hatched, caught steel striped red. Some of the part always stays, and the app says when it
  stopped a push. The camera and the timeline never move when a cut changes.
- **Agents.** The same `view` tool as the browser: `section_on` (`"clicked"` or `{name, near}`), `section_push`,
  `section_flip`, `show_way`, the switches, `highlight`, `look_from`, `opening`. On the section job's own build the
  answers matched the browser window in 41 of 41 calls; on the joined build I ran 43 calls (nine-part demo and end cap) with no refusal and no crash.
- **The approved look, ported.** Parts bar, the four switches (L, I, W, A), the issue list with the demolding score,
  the Fusion-style timeline with step brackets, the part switcher, corner axes and home, the faint globe, the
  "what is hidden" chip. Switches are remembered between runs.
- **Caught view.** Faint red lumps, stripes on the faces that hold them, lines along the pull, numbered pins, name
  tags that never overlap each other, hover cards. Touching pieces never share a colour and no piece is red.
- **Joined by the coordinator** (the three jobs could not see each other): resting on an issue row lights that issue
  on the model; resting on a way chip plays that way; the cut bar moves up a row where it would cover the zoom, fit
  and 3D-mouse buttons; tags and cards keep off the issue list and the cut bar.
- **The Python side is unchanged in behaviour.** Quick self-check on the joined copy: 31 of 31 checks
  passed in 158 s (`.venv\Scripts\python.exe -B prometheus\tests\run.py quick --port 8772`).
- **Your two real cases open and play:** the box with its chosen sliders and steps, and the end cap with pin, core,
  ten lifters and four steps (pictures `pictures\join-6` and `join-7`).

## What does not work, or is rough

- **The window has no "open file".** A file is opened by an agent (or the tool server). Dropping a STEP file on the
  window would be the natural addition.
- **Camera moves jump** (home, fit, look from, switching part). The browser glides.
- **A click on a closed mold goes through the see-through halves to the part**, as in the browser. To cut on a half by
  hand, open the mold a little or lay any cut first. The `view` tool can name a half at any time.
- **Tags stay for pieces a cut has removed** (a tag with a line to nothing), and pins stay for lumps that are cut away.
- **A picked issue keeps its card on screen**, which covers part of the model until "Show all" or Esc.
- **For the first seconds after a pull, an opened issue row says "No proved way out"** while the ways are still being
  searched. The header says "scoring", but the row's sentence is wrong until the ways arrive.
- **Caught-steel cut faces** are striped in the cut plane, not on the screen, so the stripes slant on a cut seen at an
  angle.
- **`view {"all_parts": ...}` is refused** by the tool server (the browser has the same gap). The A key and the pill work.
- **With All parts on, only the current part shows its caught steel.** The browser keeps the other parts' stripes.
- **Tags sit at the middle of a piece**, not at the point the eye can see, so on the end cap a few tags are left out
  that the browser shows.
- **A window shrunk below about 900x520 while running can leave the 3D view black** until restart (seen once by the
  panels job, not followed up). Starting at a small size is fine.
- **Tooltips of the section bar** are plain ImGui boxes; the panels' tips are the dark ones from the browser.
- **The exe reads the session's STEP path from disk** and can race the server rewriting it. The clean fix is for
  `app.py` to put the STEP path and each part's solid number into `mold.json`.
- `prometheus\native\build-old-builder` is a leftover copy from a check. Deleting it was refused by the permission
  system; it is git-ignored and can be deleted by hand.

## Not checked

- **A real 3D mouse.** None is connected. Made-up packets turned the view 60 degrees and left a cut untouched, but the
  axis directions are a guess until a real device moves it.
- **A real hand on the mouse.** Every click and drag tonight was sent as window messages by a script.
- Joining a tool server that is already running. (`start-prometheus.bat` was run at the switch-over and works: the
  window and its server came up on 8765.)
- The tool server dying while the window is open.
- A screen at 100% scaling (only emulated) and window sizes other than 1280x720 to 2560x1440.
- The lip cup's thirteen-piece collapsing core in the native window.
- The full self-check (`run.py full`) on the joined copy, and Hawkscan (it cannot run on this computer: no runtime,
  no key).
- Every tool through the MCP door. At the switch-over `view` and `picture` drove the native window through it; the
  other calls went over HTTP, which the door wraps.

## What I would build next, in order

1. **Try it by hand**, with the 3D mouse (the switch-over is done). Fix the axis directions and speeds from what you
   feel.
2. **Small server changes** the window is waiting for: the STEP path in `mold.json`, `all_parts` in the `view` tool.
3. **Feel:** gliding camera moves, tags pinned to a visible point, tags and pins hidden with what a cut removes, a
   card that gets out of the way.
4. **Opening a file from the window** (drop a STEP file on it), if you want the app usable before an agent is attached.
5. **Packaging.** Today the exe needs its DLL folder, this repository and the Python environment beside it. A folder
   that runs on another computer needs Python bundled and a start file; that is a job of its own.
6. **Engine speed is not in C++.** Codex rewrote the halves and caught-steel step in C++ (branch `build/core-cx`):
   same answers, but only 1.2 times faster, and only with a parallel Manifold build, because the Python library
   already uses every core. Time is better spent on the ways search and on caching.

Still held from before, for your word: a core segment you choose yourself, a step for any piece, score tuning,
"caught-N" or "Issue N" as the one name, whether face sliders and bore pins may take caught steel.

## Where things are

- Code: `prometheus\native\src\` (core) and `src\modules\` (`section*`, `panels*`, `caught*`).
- Reports, each with what its checker refuted: `prometheus\reports\native-a.md`, `native-b.md`, `native-c.md`,
  `native-d.md` and the `check-native-*.md` files.
- Pictures: `prometheus\native\pictures\` (`b-*`, `c-*`, `d-*` from the jobs beside the browser's own; `join-*` from
  the joined build). They are on this computer only, not in git.
- On GitHub the rebuild is one commit on top of the starting point. The step-by-step history stays on the owner's
  computer in the local branches `build/native`, `build/nat-b`, `build/nat-c`, `build/nat-d`, `build/web` and
  `build/core-cx` (the Codex speed trial). Those are not pushed: their older commits hold this computer's folder names.
