# Prometheus.exe, the native window

`Prometheus.exe` is the window only. The tools, the engine, the sessions and the MCP door stay in the Python tool
server, `prometheus/app.py`. The exe speaks the window's side of the bridge exactly as the browser window does:
it waits at `GET /bridge/next`, answers at `POST /bridge/done`, reports clicks at `POST /bridge/click` and the part
at `POST /bridge/part`, and loads results from `/result/mold.json` and the mesh files beside it.

## Build and run

    prometheus\native\build.bat                  builds everything into prometheus\native\build\ (git-ignored)
    build\Prometheus.exe --port 8781             a test window on port 8781
    start-prometheus.bat                         the owner's window, on his usual port (only that file names it)

`--port N` is required. If a Prometheus tool server answers on that port, the window joins it and leaves it
running on exit. If nothing answers, it starts `python -B prometheus/app.py --port N` hidden (passing `--home`
through) inside a Windows job object, so the server stops when the window closes, crashes or is killed. Python:
`--python`, else `.venv\Scripts\python.exe` in the repository root or a folder above it.

### What you need to build it

Built on one computer so far (Windows 11, an NVIDIA card), so treat this list as a first draft.

- Windows on x64 with OpenGL 3 or newer.
- Visual Studio Build Tools 2022 with the C++ workload (it brings the compiler, CMake and Ninja). `build.bat` looks
  for it in its usual folder under `C:\Program Files (x86)`.
- vcpkg with these libraries for the triplet `x64-windows-release`: `opencascade[freetype]`,
  `imgui[win32-binding,opengl3-binding]`, `nlohmann-json`, `cpp-httplib`, `stb`. Versions used: OpenCASCADE 8.0.1,
  Dear ImGui 1.93.1, nlohmann-json 3.12.0, cpp-httplib 0.71.0. Building them took about 17 minutes on a fast machine.
- `build.bat` finds vcpkg through `PROMETHEUS_VCPKG` (set it to your vcpkg folder), or in a folder named `vcpkg` or
  `.swarm\vcpkg` in the repository folder or up to three folders above it.
- Python 3.12 with `prometheus\requirements.txt` installed in `.venv` (in the repository folder or a folder above it):
  the window starts the tool server with it.
- Only release libraries are used, so build `RelWithDebInfo` or `Release`, never `Debug`.

Flags for testing without hands (all in the same exe):

| flag | what it does |
|---|---|
| `--home DIR` | the tool server's session folder (only when the window starts the server) |
| `--report FILE.json` | numbers and problems are written here |
| `--settle S` | a result counts as shown once no newer one came for S seconds (default 3) |
| `--opening T` | put the timeline at T (0..1) before the shot |
| `--all-parts` | the All parts switch on, every part framed |
| `--shot FILE.png` | save the whole window (view and panels) once the result is shown |
| `--click-test` | click the middle of the window through the window's own mouse messages |
| `--input-test` | left drag (turn), long drags down and up (tilt stops), right drag (pan), wheel (zoom at the cursor) |
| `--space-test` | feed made-up 3D mouse packets through the function `WM_INPUT` calls |
| `--spin N` | turn the camera one degree a frame for N frames; frame times to the report |
| `--no-vsync` | vertical sync off, only to measure how fast frames can come (the screen may tear) |
| `--size WxH` | the window's inside in pixels |
| `--quit`, `--timeout S` | leave when the above are done; with `--quit`, leave after S seconds whatever happened |

A log of what happened is written beside the exe: `build\prometheus-native.log`; the started server's own words
go to `build\helper-<port>.log`.

## Files: which is whose

Core (job A, done): one owner each; the next three jobs should not need to change these beyond small hooks.

| file | what it holds |
|---|---|
| `src/main.cpp` | `wWinMain`, the window, the message loop, mouse and key routing (ImGui first, then modules, then the view) |
| `src/app.h/.cpp` | `App`: owns everything; result arrival, bridge jobs, frames, the timeline glide, the test flags |
| `src/state.h` | `State`, the one shared state struct (below) |
| `src/module.h` | the `Module` interface the three jobs implement |
| `src/options.*` | command line |
| `src/helper.*` | find the repository and Python, attach or start the tool server, job object |
| `src/bridge.*` | the bridge client: a waiting thread, a sending thread, and a thread that learns a session's STEP file |
| `src/result.*` | `mold.json`, the STL meshes, the STEP file's exact faces (face number = the engine's order) |
| `src/timeline.*` | the browser window's position rule, in one place: segments, `pieceU`, `offsetAt`, words |
| `src/scene.*` | AIS objects for parts, pieces, lumps; showing, hiding, placing on the timeline; clicking |
| `src/mesh_prs.*` | a piece or lump from triangles: shaded triangles in a closed group (capping fills a cut), feature edges |
| `src/viewer.*` | OpenCASCADE viewer, view controller, the mouse, the 3D mouse, camera moves (look from, home, fit) |
| `src/calls.cpp` | the bridge calls: `state`, `view`, `clicked`, `picture`, `say`; anything else is refused plainly |
| `src/overlay.*` | ImGui setup (light theme, Segoe UI) and the thin layer: file and part, timeline slider, status line |
| `src/capture.*` | the window's pixels: PNG for `--shot`, JPEG data URL for `picture` |

The three next jobs, each in its own files under `src/modules/` (wired in, empty now). Every `.cpp` in that folder
is built (`CMakeLists.txt` globs it), so adding a file there needs no other edit. Each module's part of the shared
state is a struct in its own header, so no job needs to edit `state.h` for its state:

| module | file | job |
|---|---|---|
| section | `src/modules/section.cpp`, `section.h`, `section_geo.*`, `section_state.h` (`State::section`) | section by clicking a face; a handle to push and turn the cut; capped cut faces. Owns the view tool's `section` key and `state.section`. Built: see "Section (job B)" below. |
| panels | `src/modules/panels.cpp`, `panels_state.h` (`State::panels`) | parts bar, the four switches, issue list with the demolding score, Fusion-style timeline, part switcher, the "what is hidden" chip. Replaces the thin layer: set `state.panels.replacesThinLayer` and `overlay.cpp` draws nothing of its own. |
| caught | `src/modules/caught*.cpp/h`, `caught_state.h` (`State::caught`) | red caught steel, stripes on holding faces, hold lines, numbered pins; touching pieces never share a colour; name tags; hover cards; a way played on the model. Owns the view tool's `show_way` key. |

Each module gets the same calls from the main loop (`src/module.h`):

- `setup(App&)`: once, after the viewer and ImGui exist
- `resultArrived(App&)`: a new result is in `App::state`, with its AIS objects
- `bridgeCall(App&, call, args, result, error)`: return true to answer a bridge call yourself
- `viewKey(App&, key, value, error)`: a key of the view tool the core does not handle
- `shown(App&)`: the core has just shown, hidden or moved the bodies (switches, show/hide, the timeline): change
  how they look here (colours, see-through, whether lumps show) rather than in `scene.cpp`
- `addState(App&, json&)`: add to the state the tools read
- `input(App&, InputEvent)`: mouse and keys over the model, before the camera; return true to keep them
- `draw3d(App&)`: each frame before the view draws
- `drawPanels(App&)`: each frame inside the ImGui frame

## The shared state (`src/state.h`, `State`)

- the result: `version`, `session`, `said`, `stepFile`, `parts` (each `Part` has its `pieces`, `caught` lumps,
  `pull`, exact `shape` and `faces` from the STEP file, `faceRuns`, timeline `segs`, its AIS object `prs`, and
  `envLo/envHi`, what fit frames); `cur`, the current part
- the timeline: `opening` (0 closed .. 1 open) and `glide`
- the switches: `labels`, `issues`, `ways`, `allParts`; `hidden` ("part/body"), `highlighted`
- clicking: `lastClick` (the record sent to `/bridge/click`), `marks` (faces marked on the part; Shift adds)
- words and status: `text`, `connected`, `status`, `lastFrameMs`
- `covered`: how far the panels reach in from each window edge, in pixels; fit and home frame the model in the
  space left free and turning keeps that space's middle still (the browser window's inset). Whoever draws the
  panels sets it each frame.
- `section`, `panels`, `caught`: each module's own state (`src/modules/*_state.h`). `section.on` already makes
  every piece solid (`Scene::place`), as the browser does while a cut is shown.

### Where the three jobs would still meet

With the hooks above, none of the three should need to edit `state.h`, `scene.cpp`, `calls.cpp`, `overlay.cpp`,
`viewer.*`, `main.cpp` or `CMakeLists.txt`:

- clip planes: `Graphic3d_ClipPlane` added to `App::viewer->view` or to a presentation from the module;
- name tags: `App::viewer->view->Convert(x, y, z, px, py)` gives window pixels;
- keys, mouse and a handle: `input()` sees them before the camera and the core's own keys;
- colours and lumps: `resultArrived()` and `shown()`, with `MeshPrs::setColour` and `setSeeThrough`.

If a job still needs a change in a core file, keep it small and say so in its report. This README has one section
per module above; each job edits only its own rows and adds notes under its own heading at the end.

Change the timeline with `App::setOpening`, `App::glideTo`, `App::stepBy`; the part with `App::setPart`; after
changing switches or `hidden`, call `App::scene->refresh()`.

## Panels (job C, `src/modules/panels*`)

The browser window's chrome, ported: parts bar (B), the four switches as pills (L, I, W, A), the "what is hidden"
chip (Esc), the axes in the corner (a click on an axis end looks from there; a left drag that starts on them turns
the view, with the same turn as a drag on the model) and the home button, a faint globe round the part (drawn round
the current part's own middle, so it follows a pan, a zoom and a turn), the issue list with the demolding score, the nav cluster (zoom drag, fit, 3D mouse), and the bottom
bar: transport (Home, arrows, Space plays, End), the Fusion-style timeline, the part switcher (`[` `]`).

- Files: `panels.cpp` (the module), `panels_state.h` (`State::panels`), `panels_draw.h` and `panels_icons.cpp` (the
  browser's own icons redrawn with ImGui's draw list, and the css colours).
- Every panel is an ImGui window with no look of its own, drawn with the draw list in the browser's css sizes times
  the window's scale; so the mouse over a panel is the panel's. `State::covered` is set each frame (app.js measure).
- Remembered between runs: the switches, the parts bar open or closed, and `words` (a line of what the tool last said,
  off by default because the owner had the browser's caption removed). File: `build\prometheus-panels.json`, beside
  the exe, written off the window's thread. `--all-parts` wins for its run and is not remembered.
- Narrow windows follow style.css's `@media` rules in css pixels (window pixels over the scale): under 900 the issue
  list is 240 wide and starts folded; under 640 it is 210, the pills and the Section slot (`sectionW` 30) show icons
  only, the part switcher drops "N of M", and the parts bar starts closed for that run (the remembered choice is kept).
  The pills also go to icons whenever their full row would reach the corner's home button and axes.
- `PROMETHEUS_UI_SCALE=1.0` (environment, for tests only): draw the panels at that scale instead of the screen's, to
  try 100% on a 150% screen.
- For the other jobs: `state.panels.hover` is the body under the cursor in a panel or on the model
  (`hoverFromPanel` says which); the panels light it on the model themselves. A timeline marker under the cursor gets
  the panels' own card. `state.panels.wayLump/wayIndex`: the way-out chip the cursor rests on (Ways on). The Section
  button's place in the bottom bar: `state.panels.sectionX/Y/W/H` (window pixels).
- The panels draw with the frame buffer's sRGB conversion off (a draw-list callback), and back as it was after.
- The window's title is the build's name from `prometheus\VERSION` ("Prometheus beta v1.4"), with the STEP file's
  name in front once one is open (from the session, or from `file` in `mold.json` when this window cannot read
  the session); without that file it stays "Prometheus".
- The core draws a frame only on events; the panels ask for the next one with `InvalidateRect` (WM_PAINT sets
  `App::dirty`) while something moves (play, a tooltip's wait, the globe fading after a turn).

## Moving the view (as the browser window)

Left drag turns (a turntable about the middle of the space the panels leave free, +Z up, tilt stops at 89 degrees either way); Ctrl+left drag
also turns; Shift+left, middle and right drags pan; Shift+middle turns; the wheel zooms toward the cursor; a click
(no drag) picks. Keys: left and right arrows step the timeline, Home and End glide to closed and open, H home view,
F fit, `[` `]` and Page Up/Down switch part. The 3D mouse turns about the view's centre, slides and zooms, with the
browser window's speeds and smoothing; its axis signs are a guess until a real device is tried.

## Section (job B)

The browser window's section by face, ported (`src/modules/section*.{cpp,h}`): the Section button (right end of the
bottom bar) and S wait for a face; moving over the model lights the face under the cursor on any shown body of the
current part (the part's real STEP face; on a mesh, the flat or smooth patch round the triangle, as `pm-mesh.js`
and `app.js faceAt` find it); a click lays the cut on it, looking into the material. Then the handle on the model:
the arrow pushes one to one, the ring turns, Alt+drag turns anywhere, Alt+wheel pushes; the cut bar has Face, X, Y,
Z, Pull, Across, View, the distance box (Enter sets it) and flip; a double-click on another face moves the cut
there; Esc or Section again leaves. The cut is one `Graphic3d_ClipPlane` per shown object (capping on for bodies,
each in its own colour a shade lighter, the part with a hatch texture; other objects are only clipped), plus a dark
outline where the plane meets each body. Some of the part always stays, said in words. Nothing here moves the camera
or the timeline.

- Hooks it added to the core: `Module::click` (a click before the core takes it) and `Module::viewDone` (the view
  tool after the core's keys, with words for the answer). `App::requestShot(file)` for its checks.
- `sectionRects(app)` (`section.h`): where the button and the cut bar are this frame, for the panels job.
- Faces of every body are found on a worker thread when a result arrives.

Test flag: `--section-test FILE.json` runs scripted steps through the window's own message queue, one message a
frame (the window is kept on top while it runs, and the cursor is put back after). The file is
`{"out": "result.json", "quit": true, "steps": [...]}`; a step is one of `{"waitFor": part, "settle": s}`,
`{"wait": s}`, `{"key": "S" | "ESC" | "RIGHT" | ...}`, `{"type": "12.5"}` (then Enter), `{"move": P}`,
`{"click": P}`, `{"dbl": P}`, `{"drag": {"from": P, "by": [dx, dy] (CSS px), "steps": n}}`, `{"record": name}`
(the section state, camera, timeline, words), `{"shot": file.png}`. P is `[x, y]` window pixels,
`{"world": [x, y, z]}`, `{"body": name, "near": [x, y, z]}` or `{"body": name, "eye": true}` (the point of that body
nearest the given point, or nearest the eye), or `"knob"`, `"tip"`, `"ring"`, `"button"`, `"box"`, `"chip:x"`,
`"chip:pick"`, `"chip:flip"` and the other chips, or `{"report": ["panels", "corner", "ends", "+X"]}` (a point the
window's report holds now). A drag may carry `"to": P` instead of `"by"`, `"button": "middle" | "right"`, `"shift": true`
and `"back": true` (out to the end and back before the release); `{"wheel": P, "notches": n}` turns the wheel there.
Each record also has the panels' report of the faint globe and the corner axes (`panels`), and the test's file gets
the window's whole report at its end (`report`).

While the test runs it takes only its own mouse messages (they carry a mark): the one real cursor is shared with every
other window on the desktop, and its moves (another test run moving it, the "mouse left" Windows then sends) used to
turn the camera or break a click in the middle of a scripted press. `"exclusive": false` lets them in again, as
before. To show what they did, a click, dbl or drag step may carry `"stray": [{"after": k, "msg": "move" | "leave" |
"cursor", "at": [x, y]}]`: an unmarked message after the step's k-th one ("cursor" also takes the real cursor
there). `{"waitSpaceEvents": n}` waits until the 3D mouse test (`--space-test`) has sent n reports. A record also
has `cursor` (crosshair, arrow or other) and `mouse_kept_out`.

While a face is being chosen the pointer is a crosshair over the model (the module subclasses the window procedure
for `WM_SETCURSOR`; no core file changed for it). Cut faces are coloured as `pm-gl.js` fills them, worked on sRGB
values and lit by the browser's cap light: pieces in their own colour a shade lighter, the part hatched, caught steel
in red stripes 8 CSS px wide on screen.

## Caught (job D): notes

Files: `src/modules/caught.cpp` (the module: looks on the bodies, pins, lines, tags, cards, `show_way`),
`caught_geom.*` (ported from `window/app.js`: which pieces touch, the colour rule, the part's faces that hold each
lump, the lines along the pull, a way's preview path, the words), `caught_prs.*` (the stripes: the held triangles of
the part drawn just in front of it with a small GLSL program, diagonal stripes fixed to the screen as `pm-gl.js`).

- Colours: set in `resultArrived` with `MeshPrs::setColour`; `Piece::slot` and `Piece::colour` then hold the
  module's choice. Shades are remembered per session and part for the life of the window (the browser keeps them in
  localStorage).
- Caught lumps are faint red glass in the model's own layer (solid steel in front hides them), with a fainter copy
  of each in OpenCASCADE's `Topmost` layer, so they show faintly where the part or steel hides them, as the browser
  (pm-gl.js step 6b); the ghost of a way being played is in `Topmost` too.
- The stripe programs carry their numbers in their source (no pushed uniforms: OpenCASCADE drops those when it frees
  and remakes a program). A program that fails to compile is caught from OpenCASCADE's messages: the held faces then
  get a plain red tint and the report a problem.
- The module keeps its per-part objects tagged with the result they were built for: the core shows a new result
  (`Scene::install` calls `refresh`, so `shown`) before `resultArrived`, and old lists are not used then.
- A module may add words to the view tool's answer through `st["view_words"]` in `addState`, and refuse a view key
  with `"what is wrong\nwhat to do instead"` (`module.h`); this module uses both for `show_way`, as the browser words it.
- Tags, pins, lines and cards are drawn on ImGui's background list, inside the space `State::covered` leaves free.
- For the panels: set `State::caught.listHover` (a lump name) while the cursor rests on an issue's row, and
  `chipLump` + `chipWay` while it rests on a way chip (Ways on): the model lights that issue, or plays that way.
  `State::caught.hover` says which body the mouse is on.
- A pin is a click target: a click on it picks its lump (and a second click lets go), as in the browser; a press
  that starts on a pin does not turn the view.
- The view tool's state carries `show_way` (what the agent is playing, or null).
- `--test KEY=VALUE` (core flag, any module may read its own keys). This module's: `caught.hover=NAME` (a piece,
  a lump, `issue N` or `part`: hover it, for pictures of cards), `caught.hover_after=S`, `caught.highlight=NAME`,
  `caught.labels=0|1`, `caught.issues=0|1`, `caught.ways=0|1`, `caught.show_way=ISSUE:WAY:HOLD`,
  `caught.lump_alpha=A`, `caught.stripe_break=1` (the stripe programs get a line that does not compile, to see the
  failure caught). The report also gets `caught.stripes` (per lump of the current part: triangles, shown, look) and
  `caught.stripe_program_ok`. The report gets `caught.colours` (the touching check per part), `caught.words_check`,
  `caught.tags` (each tag and why one was left out), `caught.card`, `caught.tags_spin` (with `--spin`).

## The quick draft (job quick-window)

How the draft looks is in `NEXT.md` (the colour rules). In the code: `result.cpp` `readDraft` reads a part's `draft`
block (on its `file_parts` entry, else its `parts` entry); draft lumps go into `Part::caught` with `Lump::draft` set
and the name `draft <n>`, so `issueNo` gives the balloon `n`; their own name is `Lump::label`. A lump that came with
no mesh gets a cube of its volume at its point (`Lump::boxed`). `caught.cpp` stripes a draft lump's own mesh and
draws its proposed move (`drawDraftMoves`); `panels.cpp` words the issue list. The `state` call lists draft lumps
under the part's `draft` (with `status` and `shown`), not under `caught`; a click on a draft lump sends `draft`, `n`
and `draft_name` with the click.

`--report` gains `caught.drafts` (every part's draft block as read: status, drawn or not, each lump's `n`, name,
mesh, triangles and stripe triangles), `caught.draft_moves` (each arrow, drawn or why not), `caught.pins` (the
balloons drawn, with their numbers), `panels.issues` (the list's title, what it says once, each row) and
`panels.status_line`. The window's own test: `python -B prometheus\native\tests\draft_window.py --port N` writes a
session folder by hand (the synthetic housing and the frozen draft `tests\housing-draft.json`), serves it with a
stand-in for the tool server, and runs four cases (draft, checking, checked, stale) headless.

## Resizing (job resize)

Tester comment C-005: the view went black after a resize or full screen. The cause and the fix are in
`prometheus\reports\resize.md`; in short, a resize now also marks the OpenCASCADE view for a full redraw
(`Viewer::resized`), frames are drawn while Windows' own sizing or moving loop runs (`WM_SIZE` and a timer in
`main.cpp`), and a picture asked while the window is minimized is refused at once with the reason.

- OpenCASCADE's own graphics warnings and errors now go to `build\prometheus-native.log` as `opencascade: ...` (the
  first 60). A failed copy of the view to the window is drawn again in full in the same frame ("the view was left
  black by a failed copy; drawn again in full"); a GL error other drawing left pending is cleared before the view
  draws ("a GL error was pending ..."). The report's `gl` has the three counts.
- `--test viewer.resize_as_before=1`: resize as before the fix (no full redraw), to try that repair.
- `python -B prometheus\native\resize_check.py --port N`: starts a test tool server and this window, opens a part,
  then resizes as a hand would (sizes, a storm of 30, the sizing loop with a picture while the border is held,
  maximize, restore, minimize) and measures every picture's dark share. Exit 0 when none is dark and every picture
  came back in time. `--exe`, `--part`, `--steps`, `--start`, `--window-test KEY=VALUE`; see its first lines.

## The corner axes and the faint globe (job globe, round 4)

The owner's word: the corner axes are a handle, as Fusion's view cube; the faint globe is there to find the part, so
it stays on the part; the Comment pill, card and C key are gone (comments go through Claude Code and the `comment`
tool). A drag on the corner turns the view in `Panels::draw3d`, before the view draws, through `Viewer::dragTurn`,
the turn a drag on the model uses too. `--test space.slide=1` makes `--space-test` slide and push the cap (report id 1)
instead of twisting it. The report gains `panels.globe` (where the globe was drawn, round what, its camera) and
`panels.corner` (the axis ends, looks, turns). The window's own test:
`python -B prometheus\native\tests\globe_window.py --port N --out FOLDER` (a stand-in server, two runs, exit 0 when
every fact holds); see its first lines.
