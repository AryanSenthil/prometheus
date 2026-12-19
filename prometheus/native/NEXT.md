# Prometheus.exe: where it stands and what is next

Written by the coordinating session on 18 December 2026, about 02:15, after joining the night's work.
To try the app and leave comments, use `TESTING.md` in the repository folder.
Everything below was run on the joined build unless a line says otherwise.

## Sharing it: Prometheus beta v1.4

Beta v1.4 (19 December, night) is beta v1.3 plus build round 5 (`prometheus\reports\round5.md`): the proved halves
drawn while a part is checking and the last proved state at the ceiling, `open_file` reading the STEP once, and the
defects rounds 4 and 5 found in the app and the window.

Beta v1.3 (18 December, evening) is beta v1.2 plus build rounds 3 and 4: the quick draft mold on open, the part card
and pictures, the exact build carrying on in the background, the graze fix, a port per copy, the window that no
longer goes black on a resize, the corner axes as a drag handle, the faint globe following a pan, the Comment card
gone from the window, and the defects round 4's testing found (`prometheus\reports\round4.md`). What follows was
written for beta v1.2 and still describes how it is shared.

Beta v1.2 was published on 18 December. A teammate clones the repository and their Claude sets it up; the line to paste into
Claude Code is at the top of `README.md`.

- **The ready-built app travels in the repository.** `prometheus\package\make.py` (run with the project's Python)
  builds `dist\Prometheus-beta-v1.4.zip`, about 120 MB: the app with its DLLs and the Microsoft runtime, the tool
  server, a Python that needs no install, start files, a read-me and the libraries' licences. It also cuts the zip
  into three pieces in `prometheus\package\download\` and names them in `prometheus\package\release.json`, so a
  clone carries the app. There is no GitHub release; the owner chose a plain clone instead.
- **Setup.** `setup.bat` / `setup.sh` (one script, `setup.ps1`): `-Check` lists what is there and changes nothing;
  with nothing it joins the pieces, checks the SHA-256, unpacks into `runtime\` and proves the app runs, with no
  download; `-Zip <file>` takes a zip handed over by itself; `-FromSource` installs the tools and builds, after a
  yes. `./run start` starts the window and `./run <tool> name=value` calls any tool from PowerShell or Git Bash.
  `CLAUDE.md` tells a tester's Claude all of it.
- **Comments.** The `comment` tool (through Claude Code) saves a note and a picture of the window
  into `feedback\`; `./run feedback` or `Send feedback.bat` zips them for the tester to send. Nothing is sent by the
  app. Returned comments get their numbers in `TESTING.md`.

What was run on the published build: a clone from GitHub set itself up in 16 s with nothing downloaded. A fresh
agent, given only the README's line in an empty folder, cloned, set up, started the window, opened a STEP file from
a path with spaces, set the pull it was told, saved a comment with its picture and made the feedback zip, with no
failure. The quick self-check passes 32 of 32. A never-started copy of the app holds this computer's account name
in 0 of 2,400 files. Each of the three jobs behind this was also checked by an independent agent; their findings
are in `prometheus\reports\check-share-*.md`.

Not checked, and worth a comment from the first tester:

- A second PC of any kind: Windows 10, another graphics card, a PC without the Microsoft C++ runtime.
- A real Claude Code session on a tester's PC. An agent on the build computer followed `CLAUDE.md` literally.
- The build-from-source route end to end. Its plan, its Python step and its build step ran; installing the compiler
  and fetching the libraries were only read, because the build computer already has them.
- What Windows says when the zip, handed over by itself, is unzipped and started (the app is not signed).

Known costs and oddities: each new beta adds about 120 MB to the repository for good, which a GitHub release would
avoid; the start scripts' default port is 8765 for everyone; the shared DLLs had the build computer's account name
in their debug paths, so the copies in the zip have it overwritten with `x` (same length, nothing else changed),
and one hit inside Python's own Unicode table was overwritten too, though it was only a character's name.

To cut the next beta: run `make.py`, run the self-check, try a fresh clone, commit the new pieces and
`release.json`, push.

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

## The colour rules

The window's colours, as `roleHex` (`src/scene.cpp`) and the panels (`src/modules/panels_draw.h`) have them. No job
adds a colour.

- **Pieces:** cavity blue `#3d7be0`, core teal `#14a394`, sliders on a purple-to-pink run, lifters indigo, ejectors
  slate. Touching pieces never share a colour. No piece is red. The part is `#e2d9c8`.
- **Red is caught, and only caught.** `#e5483f`: caught steel (faint red glass, the faces of the part that hold it
  striped, numbered balloons, lines along the pull). The darker `#7c1d18`: caught steel the exact engine found no way
  out for. The steel of an exact build that is still being checked is never drawn: the status line above the
  timeline says "Checking: ..." instead (job `background`). The one other red on screen is the quick draft's,
  always marked as a draft (below).
- **Green `#1a9e4b`** is a way out the exact engine proved. **Amber `#b7791f`** is what the engine or the draft
  proposes and nobody proved ("proposed by the engine", a draft's proposed move).
- **The draft look** (added 18 December, evening, job `quick-window`). A part's quick draft (the `draft` block on its
  entry in `mold.json`, `CONTRACT.md` section 2) is drawn only while its `status` is `"draft"` and no exact caught
  steel is drawn for the part: before the first exact build, and under the checking line while one runs. `"checked"`
  (the exact result is drawn instead) and `"stale"` (the engineer chose another pull) draw nothing of it. A draft
  lump is drawn in the caught red, never the darker red (a draft proves no ways, which is not the same as finding
  none), and the **stripes are on the draft lump's own mesh**, not on the part's faces: a draft lump is only roughly
  where the steel is, so no face of the part is claimed to hold it. A striped box is therefore a draft; faint glass
  with striped part faces is the exact engine's. Its balloon carries the draft's number `n` (the same number as the
  card and the pictures). Its proposed move is one thin dashed amber arrow from the lump along `dir`, labelled
  "slider?" or "lifter?" ("proposed slider +X" with Ways on); it is never the green of a proved way and never goes
  into the lump's ways. The issue list heads "N caught" and says "draft, not proved" once; each row has the number,
  the rough size, "proposed slider" in amber and the lump's name (with Ways off, the pieces of a name that give an
  axis are left out). The hover card says "Draft n about ... mm³, draft, not proved", the proposed move and the
  share the draft says it frees.
- How it was tried, and what was not: `prometheus\reports\quick-window.md`. The test is
  `prometheus\native\tests\draft_window.py --port <yours>` (a hand-made draft served by a stand-in, four cases).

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
- ~~A window shrunk while running can leave the 3D view black~~: found and fixed on `build/resize` (tester comment
  C-005), see `prometheus\reports\resize.md`. Any resize could do it, not only small sizes.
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
