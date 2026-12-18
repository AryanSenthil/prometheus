# Job: setup. The repository sets itself up, and a tester's Claude can drive it

Read `share-common.md` first. Ports: 8785 and 8786.

The owner's words: the repo should be such that a tester can tell their Claude a STEP file and it does all the
importing. Many testers have no C++ compiler and no OpenCASCADE. So the repo must hold setup instructions where
Claude first verifies what is there and, if something is missing, does the setup. "Write the setup shell script."

Every tester has Claude Code on a Windows PC. The build is called "Prometheus beta v1.2"; the name lives in
`prometheus/VERSION` (one line, `Prometheus beta v1.2`, then one LF; the other two jobs create the same file).

## What the other jobs give you

The package job makes `dist\Prometheus-beta-v1.2.zip`. It holds one folder, `Prometheus beta v1.2\`, that runs with
nothing installed: `Start Prometheus.bat [port] [none]` (starts the window, opens the demo unless `none`, writes
`.mcp.json` in that folder), `prometheus\` (`app.py`, `mcp.py`, `tool.py`, `VERSION`, engine, window, demo),
`python\python.exe` with the packages, `prometheus\native\build\Prometheus.exe`, `CLAUDE.md`, `READ ME FIRST.txt`.
It also writes `dist\release.json` with the zip's name, size and SHA-256.

## Build

1. **`setup.ps1` in the repository folder**, with `setup.bat` and `setup.sh` as one-line ways in (the `.sh` calls
   PowerShell on Windows, and on anything else says in one sentence that this beta is for Windows).
   - `setup.ps1 -Check` changes nothing. One line per thing, found or missing: 64-bit Windows; the app (which
     version, where); the tools connection (`.mcp.json`); and, only for building from source, Python 3.12, the
     Python packages, the C++ Build Tools, the libraries. It ends with one sentence, "Ready." or what to run, and
     the exit code says which. `-Json` gives the same as JSON.
   - `setup.ps1` with nothing: if ready, says so. Otherwise it gets the ready-built app, so no compiler is needed:
     from `-Zip <file>` if given, else from the address in `prometheus/package/release.json` (it says the size
     before it starts, checks the SHA-256 and refuses a file that does not match). It unpacks into `runtime\` in the
     repository folder (add it to `.gitignore` yourself: this one line is yours), writes `.mcp.json` in the
     repository folder with that copy's own Python and `mcp.py`, proves it works (starts that copy's tool server on
     a spare port with no window, opens the demo session, expects nine parts built, stops it), and prints what to do
     next in three lines. With no address published yet and no `-Zip`, it says so plainly and names the other ways.
   - `setup.ps1 -FromSource` is for a PC that should build it. It lists what it will install and how big, shows
     Microsoft's licence note for the Build Tools, and goes on only after a yes (or `-Yes`): Python 3.12, Git and
     the Visual Studio 2022 Build Tools with the C++ workload through winget; vcpkg at the public commit this build
     used, and the libraries named in `prometheus\native\README.md`; a `.venv` with `prometheus\requirements.txt`;
     `prometheus\native\build.bat`; `.mcp.json`; the same proof. `-WhatIf` prints the plan and does nothing.
   - Safe to run twice. Works from a folder with spaces in its name. Never needs anything typed unless it asks a
     yes or no. Every message is a plain sentence a person can act on.
2. **One start command, the same in every layout** (a checkout with `runtime\`, a checkout built from source, or
   the unzipped shared folder), so `CLAUDE.md` can name it once.
3. **The command-line door made painless.** A tester's Claude may have no `prometheus` tools in its list yet (they
   appear only after Claude Code is restarted in the folder). So calling a tool from Claude Code's shell, PowerShell
   or Git Bash, must be one short line with no quoting trap, also for a file path with a space in it. Keep any
   change to `prometheus/tool.py` small and additive (another job may touch that file).
4. **`CLAUDE.md` in the repository folder**, written for the tester's Claude, under 80 lines. The package job ships
   this same file in the shared folder, so it must read right in both places. It says:
   - what Prometheus is, in three lines;
   - first, check (`setup -Check`); if something is missing, tell the person what setup will fetch and how big,
     and run it when they agree;
   - how to start the window, and that only one window may be on the app;
   - how to call tools: the `prometheus` tools if they are in your list, else the command-line door, with three
     working examples;
   - when the person names a STEP file: open it, say what is in it, ask which way each part pulls (a clicked face
     can be the direction), build, say what is caught and the proved ways out;
   - the rule: decisions belong to the engineer. Never choose a pull, slider, lifter or pin yourself; `guess` only
     when asked. Every answer starts with `say`: give the person that sentence;
   - "add a comment" saves their words unchanged with the `comment` tool (text, optional who); "send feedback"
     runs the feedback start file and tells them where the zip is;
   - their parts stay on their computer; nothing is uploaded.
   Take rules and tool names from `prometheus/TOOLS.md` and the door's own instructions in `prometheus/mcp.py`.
5. **The top of `README.md` and the "Start it" part of `TESTING.md`** rewritten to this route: clone, open the
   folder in Claude Code, say "set this up, then open my STEP file". Keep the rest of both files.

## Done means

In a fresh clone of your worktree, in a scratch folder whose name has a space:

- `-Check` says what is missing, exits non-zero and changes no file.
- `setup.ps1 -Zip <the package job's zip>` ends "Ready."; `-Check` then agrees; the proof ran; `.mcp.json` names
  paths that exist. A second run changes nothing. A zip with a wrong SHA-256 is refused. No address and no zip
  gives the plain message. (If the package job's zip does not exist yet when you get here, do everything else, say
  so, and leave this one test to the coordinator.)
- The start command opens the window on your port; the three examples in `CLAUDE.md` run as written from PowerShell
  and from Git Bash, one with a space in the path, and you pasted what came back.
- `-FromSource -WhatIf` prints a plan that matches what this computer really has. The `.venv` step and the build
  step each run for real in the scratch clone. The winget and vcpkg steps are NOT run; say so.
- The self-check still passes. Nothing you started is left running.

Not yours: the package's `make.py` and start files, the Comment button, `prometheus/app.py`, `CMakeLists.txt`.
