# Brief: Prometheus as a real app, the skeleton (id `native-a`)

You build the first working `Prometheus.exe`: a native Windows app in C++ that takes the place of the browser
window. Three builders will extend it straight after you, at the same time, in separate copies. So two things
matter equally: it works, and it is laid out so three people can add to it without colliding.

Your folder: `C:\Users\<user>\Documents\prometheus\.swarm\b2\native` (a git worktree, branch `build/native`).
You own the new folder `prometheus/native/` and the new report `prometheus/reports/native-a.md`. Do not change
anything else (not `app.py`, not the browser window, not the engine, not the judge). If you find you need a
change in `app.py`, do not make it: write what and why in the report.

Write the report early and keep it true as you go. If you run out of time, the report says exactly where you are.

## What the owner asked for (his words, by voice)

> "start building this into an app … MCP, where agents can connect … So I can test it as an app. But I can
> move it with my 3D mouse as well."
> "As long as in the actual app it is not junky. Sometimes it just wouldn't work as I wanted it to. It was
> hard to move it here and there. So as long as we can move it well."
> "instead of sections just being X, Y, Z, let me be able to click on any face on any mold or any body, and
> then do the section traditionally like that."

He is a mechanical engineer. He talks to an agent, the agent calls tools, the window shows the result. The
mouse is for pointing, turning the model and the timeline. **How it moves is the whole point of this job.**

## The shape (decided, do not change)

- `Prometheus.exe` is the window only. The tools, the engine, the sessions and the MCP door stay in the
  proven Python tool server, `prometheus/app.py`. The exe speaks the window's side of the bridge, exactly as
  the browser window does today: it waits at `GET /bridge/next`, answers at `POST /bridge/done`, reports
  clicks at `POST /bridge/click`, the current part at `POST /bridge/part`, and loads results from
  `/result/mold.json` and the mesh files beside it.
- Read how the browser window does it before writing a line: `prometheus/window/app.js` (the wait loop near
  the end, `window.prometheus`, `post(...)`, how results and meshes are loaded: also `pm-mesh.js`), the
  `Bridge` class and the `view`, `clicked` and `picture` tools in `prometheus/app.py`, and
  `prometheus/TOOLS.md`. The server has safety guards (Host, Origin, `Sec-Fetch-Site`, JSON only). Send what
  it needs; do not weaken it.
- The 3D view is OpenCASCADE's own viewer (V3d, AIS, `AIS_ViewController`). Panels are Dear ImGui drawn over
  it in the same window. Whether the window is plain Win32 (`WNT_Window`, ImGui Win32 + OpenGL3 backends) or
  GLFW with OpenCASCADE sharing its context is your choice; pick the one that gives the SpaceMouse raw input
  (`WM_INPUT`, `WNT_Window::ProcessMessage`, `WNT_HIDSpaceMouse`, no 3Dconnexion SDK) and smooth redraw with
  the least trouble, and say why in the report.
- OpenCASCADE here is **8.0.1**, newer than most examples. Read the headers in
  `C:\Users\<user>\Documents\prometheus\.swarm\vcpkg\installed\x64-windows-release\include\opencascade\`; do
  not trust memory of 7.x.

## What is installed (nothing more may be installed or downloaded)

Read `C:\Users\<user>\Documents\prometheus\.swarm\ROUND3.md`, the "Installed" part. In short: MSVC 19.44,
CMake, Ninja through `VsDevCmd.bat`; vcpkg at `.swarm\vcpkg`, triplet `x64-windows-release` (release DLLs
only, so build RelWithDebInfo or Release, never Debug); OpenCASCADE 8.0.1, Manifold, Dear ImGui 1.93.1 (win32,
glfw, opengl3 backends), GLFW 3.5.1, nlohmann-json, cpp-httplib, TBB, Eigen, stb, Catch2. The working flags are
in `.swarm\toolcheck\CMakeLists.txt` and `build.bat`: copy them as your start. Include `<httplib.h>` before
OpenCASCADE and GLFW headers. If something you need is missing, stop and say so in the report.

## What to build

1. **Build files.** `prometheus/native/CMakeLists.txt`, `build.bat` (one command builds everything into
   `prometheus/native/build/`, which must be git-ignored), sources under `prometheus/native/src/`.
2. **The window.** A normal resizable Windows app window titled "Prometheus", sharp on high-DPI screens,
   light theme. The view fills it. No console window in normal use.
3. **The helper.** The exe needs `--port N`. Tonight it refuses to start without it, in plain words (this
   keeps test runs away from the owner's running app). If a Prometheus tool server already answers on that
   port, attach to it. If not, start `python -B prometheus/app.py --port N` hidden (pass `--home` through
   when given) and stop it on exit, also when the exe crashes or is killed (a Windows job object). Stop it
   only if you started it. Find the repository root by walking up from the exe to the folder holding
   `prometheus/app.py`; find Python from `--python`, else `.venv\Scripts\python.exe` in that root or a folder
   above it (the real one is `C:\Users\<user>\Documents\prometheus\.venv\Scripts\python.exe`).
   Also write `prometheus/native/start-prometheus.bat` for the owner (it passes port 8765). **Never run that
   file yourself.**
4. **The bridge client**, on its own thread so the view never waits for the network. It handles every call
   the browser window handles. For tonight these must work for real: the state the tools ask for, `view`
   (camera directions, fit, the timeline position, the switches kept as state), `clicked`, `picture` (the
   whole window as the same kind of answer the browser gives), and "a new result is ready" (load it, show
   it, say so with `/bridge/done`). A call you have not built answers with a plain error ("not in the app
   window yet: NAME") so a tool never hangs.
5. **The model.** The part from the STEP file's exact faces (`AIS_Shape`, shaded, with edges), mold pieces
   from the engine's meshes. Pieces are closed volumes: show them so that a section plane with capping will
   fill the cut later (closed groups). Colours as approved: cavity blue `#3d7be0`, core teal `#14a394`,
   caught red `#e5483f` for caught steel only, sliders purple to pink, lifters indigo; take the rest from
   `prometheus/window/` (`style.css`, `app.js`). Pieces sit where the timeline puts them: port the browser
   window's position rule (how far each piece has moved at a given timeline position) and keep one function
   for it.
6. **Moving the view.** Mouse buttons and wheel mapped as in the browser window (read it there and list the
   mapping in the report), zoom toward the cursor, turning that never flips or jumps, redraw at once on
   input (no timer lag), vertical sync on, 4x anti-aliasing. The SpaceMouse hooked up through raw input. No
   device is connected on this machine, so prove the path another way (for example feed a made-up device
   packet through the same code and show the camera moves) and say plainly that a real device was not tried.
7. **Clicking.** A click (not a drag) on anything picks it and sends `/bridge/click` with the same kind of
   record the browser sends (which part, which piece, the point, the face's direction), so the `clicked`
   tool answers. Hover highlights what is under the cursor.
8. **A thin ImGui layer**, only enough to prove it draws over the view in the light theme with a clean
   system font (Segoe UI from the Windows fonts folder): the file and part name, a small status line (bridge
   connected or not, last frame time), and a plain timeline slider. The real panels are the next job.
9. **Flags for testing without hands**, in the same exe: `--shot FILE.png` (save the whole window once the
   result is shown), `--spin N` (turn the camera for N frames and write frame times: median, 95th percentile,
   worst), `--report FILE.json` (where numbers and errors go), `--quit` (leave when the above are done).
10. **Seams for the next three jobs.** Each of these gets its own source file(s) with an empty but wired-in
    module, so the three builders mostly touch only their own files:
    - `section` : section by clicking a face, a handle to push and turn the cut, capped cut faces;
    - `panels` : parts bar, the four switches, the issue list with the demolding score, the Fusion-style
      timeline, the part switcher, the "what is hidden" chip;
    - `caught` : the caught view (red steel, stripes on holding faces, hold lines), piece colours so touching
      pieces differ, name tags.
    Give each module the same small set of calls from the main loop (set up, a new result arrived, a bridge
    call for me, input, draw 3D, draw panels) and one shared state struct they read. Write the seams in
    `prometheus/native/README.md`: which file is whose, what the shared state holds, how to build and run.
    Do not build these three; make the place for them.

## Done means (each shown in the report with the command and what came back)

- `build.bat` builds from a clean folder with no errors.
- `Prometheus.exe --port 8781 --home <your own folder>` starts the helper; opening
  `prometheus/demo/assembly.step` through the tool server (`POST /tool/open_file`, then pulls from
  `prometheus/demo/assembly.json` the way `prometheus/tests/` or `tool.py` do it) shows the part, both halves
  and the pieces in the native window. A picture of it, taken with `--shot` and looked at by you.
- `view` and `clicked` answer over the bridge with the exe as the window (show the request and the answer),
  and `picture` returns an image.
- Frame times while turning the nine-part demo with everything shown, at about 1920 by 1080 with 4x
  anti-aliasing. Aim for a median under 8 ms and no frame over 33 ms; report what you get honestly.
- Closing the exe leaves no helper process behind. Killing the exe from Task Manager does not either.
- Without `--port` it refuses in plain words.
- `python -B prometheus/tests/run.py quick --port 8785` still passes (you changed nothing outside your
  folder, so it should; run it once at the end).
- What you did not check, listed.

## Rules

- Your ports: 8781 for the app, 8785 for the self-check. Port 8765 is the owner's running app: never call
  it, never start anything on it, never use the `mcp__prometheus__*` tools. Always pass `--port`.
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`.
- No installs, no downloads, nothing leaves this computer. No git commit, no git push.
- Stop only programs you started, by process id. Close every window you open. The owner is away and his
  desktop must look the same in the morning.
- Draw your own artwork. Copy nothing from any CAD program's pictures or icons.
- No rule keyed on a file name, a case or a part name. Nothing unproved is written as working.
- Words on screen are plain English, short, no jargon, no dashes used as punctuation.
