# Report: package (a folder that runs by double-click)

Build: `.venv\Scripts\python.exe -B prometheus\package\make.py` (builds the exe with `build.bat` first; `--no-build`
skips that). It writes `dist\Prometheus beta v1.2\`, `dist\Prometheus-beta-v1.2.zip` and `dist\release.json`. The
name comes from `prometheus\VERSION` (one line, LF, no BOM).

## What works (each checked on 18 December 2026)

The zip was unzipped into a new folder named `clean test` outside the repository, and everything was run there with
`PATH` cut to `C:\Windows\system32;C:\Windows;C:\Windows\System32\Wbem;...\WindowsPowerShell\v1.0` and no `PYTHON*`
variable set.

- **`Start Prometheus.bat 8781`**: exit 0 after 17 to 19 s; the black window said "Opened assembly.step: 9 parts ...
  15 decisions replayed ... 9 parts built. Ready in 13 seconds." The window answered `view` 17.3 s (first run) and
  19.7 s (last run) after the double-click equivalent. A picture through `picture` showed the nine-part demo with
  HookRing:1, its six caught lumps, the parts bar, the issue list and the timeline. No question was asked.
- **Tools on 8781**: `view`, `caught` ("caught-1 scores 82, plain ... 6 of 6 have a proved way out"), `picture`
  ("Picture taken and saved as picture-1.jpg", 51 KB), `open_file` on `prometheus\demo\assembly.step` (9 parts),
  `set_pull` `[0,0,1]` ("Pull for Lid:1 set to +Z, recorded as d1. Built in 0.11 s. 1 lump caught"), `view
  opening 0.5` ("Cavity open.").
- **`Open the box.bat 8781`**: "20 decisions replayed ... 1 part built", ready in 10 s. **`Open the end cap.bat`**
  asked for 8781 while a made-up non-Prometheus server held it: "Port 8781 is taken by another program, so Prometheus
  uses port 8782", then "16 decisions replayed ... 1 part built".
- **`Start Prometheus.bat 8782 none`**, called from `C:\Windows` (another folder): window up with nothing open, the
  file returned after 7.5 s. A second start file (`Open the box.bat 8782`) while it ran opened the box in the same
  window ("Prometheus is already open on port 8782; opening the box in it"); one `Prometheus.exe` ran.
- **`.mcp.json`**: written by every start file, with the folder's own `python\python.exe` and `prometheus\mcp.py`
  (both exist) and the port in use (8781, then 8782 when moved). Started exactly as `.mcp.json` says, the door
  answered `initialize` (serverInfo prometheus, the rules as instructions) and `tools/list` (17 tools).
- **`tool.py`** from the folder's Python: `tool.py decisions` with `PROMETHEUS_PORT=8781` answered "15 entries in the
  list ...". The tester's Claude learns the port from `.mcp.json` (the number after `--port`); `CLAUDE.md` says so,
  and the start file's black window says it too. `sessions\running.json` also holds it.
- **`Send feedback.bat`**: with no comment it said "There is no comment yet, so there is nothing to send."; with a
  made-up `feedback\C-001.md` and `.jpg` it made `Prometheus-feedback-2026-12-18.zip` holding both.
- **Processes**: the tool server ran from the folder's own Python (`clean test\Prometheus beta v1.2\python\python.exe
  -B ...\prometheus\app.py`, its parent the folder's `Prometheus.exe`; the engine worker the same Python). After
  stopping the exe by its process id nothing from the folder was left and 8781 and 8782 were free.
- **Account name**: overwritten with `x` in the 31 library DLLs (123 places) and in `python\DLLs\unicodedata.pyd`
  (1 place: a Unicode character name happens to contain it). The exe holds it nowhere after the link change. Scan of
  every file of the folder, text and binary, ASCII and UTF-16, any case, and file names: **0**. The demo, box and
  end cap ran on the patched DLLs (above). make.py refuses to zip if the scan finds anything.
- **The same folder again**: two runs of make.py (with the build) gave the same hash over every file's name and bytes,
  and the same zip SHA-256.
- **Self-check**: `.venv\Scripts\python.exe -B prometheus\tests\run.py quick --port 8782`: "quick: 31/31 checks
  passed in 156.1 s".

Sizes: folder 380 MB in 2,397 files; zip 120 MB (119,777,725 bytes), SHA-256
`ad7a594b3b254c9f246a162ea977d73bf3fdb08f5f467d832d3678e8cec091d8` (same in `dist\release.json`). This is the build
of this worktree (without the Comment button); the hash changes when the joined repository is packed.

## What the folder holds

`Start Prometheus.bat [port] [none]`, `Open the box.bat`, `Open the end cap.bat`, `Send feedback.bat`, `READ ME
FIRST.txt`, `CLAUDE.md` (the repository root's `CLAUDE.md` when it exists, else `prometheus\package\CLAUDE.md`),
`LICENSES.txt`, `licenses\` (30 texts), `prometheus\` (app.py, mcp.py, tool.py, TOOLS.md, VERSION, engine, window,
demo, `package\launch.py` and `feedback.py`, `native\build\Prometheus.exe` with its 31 DLLs and the Microsoft C++
runtime), `swarm\judge\solids.py` and `strict.py` (the engine imports them), `python\` (3.12.10 with numpy, scipy,
manifold3d, cadquery-ocp-novtk; no pip, tests, Tcl/Tk, Scripts, `__pycache__` or install records; a `python312._pth`).
`sessions\`, `feedback\` and `.mcp.json` are made when used.

Start files return once the window is up. On a failure they wait for a key so a person can read why, unless
`PROMETHEUS_NO_PAUSE=1` is set (for scripts and for Claude), and they pass the exit code on.

## What does not work, or differs from the brief

- `Connect Claude.bat` was dropped: every start file writes `.mcp.json` itself.
- Licence texts not on this computer, named by licence only in `LICENSES.txt`: the Microsoft C++ runtime, and the
  image libraries bundled inside the cadquery-ocp-novtk wheel (FreeImage, OpenEXR, LibTIFF, LibRaw and others).
  cadquery-ocp-novtk itself is Apache-2.0; the Apache text is in `licenses\manifold3d-2.txt`.
- `swarm\judge\` ships two files of the repository outside `prometheus\`, because `engine\geometry.py` and
  `engine\worker.py` import them; without them every build failed ("No module named 'swarm'").
- `python312._pth` puts `..\prometheus` on the path as well as `..`, because Python with a `._pth` does not add the
  script's folder and `mcp.py` does `from tool import ...`.
- `READ ME FIRST.txt` and `CLAUDE.md` describe the Comment button and the `comment` tool, which this worktree's exe
  does not have; they arrive with the other job.

## Not checked

- A second computer, a PC without the Visual C++ runtime installed, Windows 10, another graphics card, or 100%
  screen scaling. The runtime DLLs are beside the exe, but a PC without them was not tried.
- What Windows says when the zip was downloaded (SmartScreen and the unknown-publisher prompt): the wording in
  `READ ME FIRST.txt` is from how Windows usually behaves, not seen here.
- A real Claude Code session in the folder (only the door was driven, by a small stdio client).
- The default port 8765 (never used here): the "next free port" rule was tested from 8781.
- `Send feedback.bat` opening Explorer with the zip selected (turned off in the test with `PROMETHEUS_NO_EXPLORER=1`).
- A double-click by a hand: the start files were run through `cmd /c`.

## Files changed outside `prometheus/package/`

- `prometheus/native/CMakeLists.txt`: one link option, `/PDBALTPATH:%_PDB%`, so the exe stores only the `.pdb`'s
  file name and not the folder it was built in (that folder holds the builder's account name).
- `.gitignore`: `dist/` and `feedback/`.
- `prometheus/VERSION`: new, the build's name (the comment job makes the identical file).
- `prometheus/reports/share-package.md`: this report.

## After the check (`prometheus/reports/check-share-package.md`)

Test builds went to a scratch folder with the new `make.py --out DIR`; `dist\` was left as it was.

1. **One window per shared folder.** `launch.py` no longer trusts only `sessions\running.json`. It reads the
   system's table of listening ports and, for each one, which process holds it. A port counts as this folder's window
   when its listener is this folder's `python\python.exe` and that process's parent is this folder's `Prometheus.exe`.
   If such a window is up, every start file uses it, whatever port was asked, and says "Prometheus is already running
   on port N."; `.mcp.json` names that port. Otherwise, on the asked port (or 8765): a Prometheus from elsewhere gets
   "Another copy of Prometheus is on port N, so this one uses the next free port."; anything else listening gets
   "Port N is taken by another program, so Prometheus uses the next free port."; this folder's tool server with no
   window (started by a door) is joined.
   Re-runs on 8781 and 8782, in a fresh unzip, PATH cut, no PYTHON* variables:
   - `Start 8781`, then `Start 8782 none`: "Prometheus is already running on port 8781.", one window, `.mcp.json`
     8781. With `running.json` made stale by hand (port 8782, a dead pid), `Start 8781 none`: the same sentence, one
     window. The checker's exact steps cannot be repeated, because a second window of one folder can no longer start.
   - `Open the box.bat 8782` and `Open the end cap.bat 8782` while the window ran on 8781: both opened in it, one
     window. `Open the box.bat` with no port while a window ran on 8782: opened in it, and port 8765 was not used.
   - A plain socket answering HTTP on 8781: "Port 8781 is taken by another program ...", started on 8782.
   - A second unzipped copy running on 8781: "Another copy of Prometheus is on port 8781 ...", started on 8782.
   - Afterwards nothing was left running and 8781 and 8782 were free.
2. **Logs.** READ ME FIRST.txt no longer asks for `prometheus\native\build\*.log`. It now says: "If it does not start,
   say so by e-mail, with what the black window said." The demo's two `steps.md` files (they named the builder's
   folders) and `prometheus\engine\cache\` (left by a test run) are no longer copied.
3. **Where the source can be had.** Each LICENSES.txt line now ends with a source address. The addresses come only
   from this computer: the vcpkg port files' `homepage`, and the Python packages' `Project-URL` metadata. Where none is
   recorded, the line says so: FreeImage, IJG libjpeg, cadquery-ocp. A line at the top says OpenCASCADE is LGPL-2.1,
   that its source is at the address on its line, and that its libraries are the separate `TK*.dll` files. A last
   heading lists every library whose licence text is not on this computer, each by name with its licence.
4. **READ ME FIRST.txt and CLAUDE.md** were read again. The Comment button and the `comment` tool stay, since they come
   with the join. Nothing else they describe is missing from the folder.

Two builds of the same checkout give the same folder hash and the same zip: 119,775,031 bytes, SHA-256
`22e138acf06dbf5e960faf482a1d7243fcbd5ff5443622ad6ccbcc3e2756755e`, in scratch. The folder is 367 MB in 2,395 files.
The account-name scan found 0. These numbers will change when `dist\` is rebuilt at the join.

Self-check after the fixes: `run.py quick --port 8782` gave 30/31. The one failure was engine-ways-deferred, the
timing-sensitive check ("box odd pull: ways() status is partial"). Run alone it failed twice, then passed
("quick: 1/1 checks passed in 21.1 s"). No engine or app file changed in this job.

## After the join (build/pack at 23af538, with the comment and setup jobs)

Changed:
- `prometheus/package/make.py` copies `setup.ps1`, `setup.bat`, `setup.sh`, `run.cmd` and `run` to the top of the
  folder (`.bat` and `.cmd` with Windows line endings there). The root `CLAUDE.md` ships as before. After each build
  it writes `bytes` and `sha256` into `prometheus/package/release.json` and keeps `url`. That file is not in the zip.
- `prometheus/package/launch.py`: when this folder's window is already up, `Start Prometheus.bat` and `./run start`
  change nothing in it: "Prometheus is already running on port N." / "Nothing in it was changed." The box and end cap
  files still open their session. `.mcp.json` is now merged through the same code `./run start` uses in a checkout.
- `prometheus/tool.py`: `take_mcp` split so that `put_mcp_entry(target, entry)` is the one rule. It adds or updates
  only the `prometheus` entry, keeps other servers and keys, and copies a file that is not valid JSON aside first.
- `prometheus/package/feedback.py`: leaves out the comment tool's own `.last-number` counter, and names key C.
- `READ ME FIRST.txt`: "(or the key C)". `CLAUDE.md` (the setup job's file) was not changed: every line of it held
  in both routes below.

Proved with PATH cut to Windows' folders, no PYTHON* variables, in scratch folders named `zip route` and `repo route`:
- **A, the zip.**
  - `setup.bat -Check` in a fresh unzip: "missing the tools connection ... Not ready. Run ./setup.bat to connect
    Claude Code to the app; it fetches nothing."
  - `Start Prometheus.bat 8781`: demo, `view` answered at 16.4 s. Window title "assembly.step · Prometheus beta v1.2".
  - POST `/tool/comment`: "Comment 1 saved with a picture."; `feedback\` holds `C-001.md`, `C-001.jpg`,
    `.last-number`. The note (text, who, what was on screen, build) and the picture (the demo, with the Comment pill)
    were looked at.
  - `Send feedback.bat`: a zip holding `feedback/C-001.md` and `feedback/C-001.jpg`.
  - `./run where` and `./run caught` from PowerShell and from Git Bash: exit 0.
  - `setup.bat -Check` then: "Ready.".
  - With the box opened through the tool, a second `Start Prometheus.bat`: "Nothing in it was changed." The title
    stayed "skew-sliders.step · Prometheus beta v1.2" and the decisions were the same.
  - `.mcp.json` with another server and a key: both kept. A broken `.mcp.json`: copied aside as
    `.mcp.json.broken-<time>`, then written new.
- **B, the repository**, a fresh clone with the uncommitted files copied in:
  - `-Check`: "Not ready. Run ./setup.bat to get the ready-built ...".
  - `-Zip <dist zip> -ProofPort 8781`: the SHA-256 matched; ends "Ready.".
  - `./run start 8782 none`.
  - `./run open_file` on `my parts\end cap copy.step`: "Opened end cap copy.step: 1 part".
  - `set_pull direction=0,0,1`: "10 lumps caught".
  - `caught`: "10 of 10 have a proved way out".
  - `comment`: "Comment 1 saved with a picture."
  - `picture`: looked at; the end cap copy with 10 issues.
  - `./run feedback` (Git Bash): made its zip.
  - `./run start` again: "Nothing in it was changed."; `decisions` still "end-cap-copy ... 1 decision".
  - `-Check`: Ready, port 8782.
- **C.**
  - Name scan of the folder (2,400 files) and of every zip entry: 0.
  - Two builds: the same folder hash and the same zip, 119,829,114 bytes, SHA-256
    `3efef09c21003ae840f5fbea8436932ba1d84d67f9dd32aee0d9adea6ba7a936`.
  - Quick self-check: "quick: 32/32 checks passed in 152.6 s".
  - Nothing left running; 8781 and 8782 free.

Not checked: `setup -Check` says "Ready." in the shared folder only once a start file (or `./setup.bat`) has written
`.mcp.json`; a fresh unzip says what to run. Not tried: a real Claude Code session in either folder, Explorer opening
the feedback zip, a second PC, the default port 8765.
