# Job: package. A folder that runs by double-click

Read `share-common.md` first. Ports: 8781 and 8782.

## Build

`prometheus/package/make.py` (run with the project's Python): it makes `dist\Prometheus\` and
`dist\Prometheus-<date>.zip` from the checkout it is in, every time the same way. Add `dist/` and `feedback/` to
`.gitignore`.

1. **The app**: `prometheus\native\build\Prometheus.exe` and the DLLs beside it. No `.pdb`, no logs, no settings file.
   The Microsoft C++ runtime DLLs go beside the exe (from the Build Tools' own `Redist` folder), so a PC without
   them still starts it. Say in the report if they are not there to copy.
2. **The tool server**: only what runs. `prometheus\app.py`, `mcp.py`, `tool.py`, `engine\`, `window\`, `demo\`
   (parts and sessions), `TOOLS.md`. No reports, briefs, tests, native source, caches or old sessions.
3. **Python with no install**: a copy of the Python 3.12 that the project's `.venv` was made from, with the packages
   the tool server needs (`prometheus\requirements.txt`) and what they pull in. Leave out pip, tests, docs, Tcl/Tk,
   `Scripts` and every `__pycache__`. It must not look at this computer's own Python, registry or user folders
   (a `._pth` file does that). The exe takes it through `--python`.
4. **Start files**, each one double-click, none needing anything typed:
   - `Start Prometheus.bat`: starts the window with the shared folder's own Python and a `sessions` folder inside the
     shared folder, then opens the nine-part demo (`prometheus\demo\session.json`) by itself. It takes a port as an
     optional argument; with none it uses 8765, or the next free one if that is taken by something else.
   - `Open the box.bat` and `Open the end cap.bat`: the same with those two sessions.
   - `Send feedback.bat`: zips `feedback\` to `Prometheus-feedback-<date>.zip` beside it and opens the folder with
     the zip selected. Says so plainly when there is no comment yet.
   - `Connect Claude.bat`: writes `.mcp.json` into the shared folder with that folder's own paths, and says in two
     lines what to do next (open this folder in Claude Code).
5. **`READ ME FIRST.txt`**: one screen, plain words. What this is, in three lines. How to start. What a PC needs
   (64-bit Windows 10 or 11, a graphics card with current drivers). What Windows will say the first time (an
   unknown-publisher warning, because the app is not signed) and what to click. Three things to open, eight things
   to try (shortened from `TESTING.md`), how to comment (the Comment button, then `Send feedback.bat`), and the
   known rough spots in five lines.
6. **`LICENSES.txt`** and a `licenses\` folder: every bundled library, its licence by name, and its licence text
   where this computer has it (vcpkg keeps a `copyright` file per library; Python and its packages ship theirs).
7. **This computer's account name must not be in the shared folder.** It is inside the exe and all 31 DLLs today, in
   debug paths. For the exe, link so that only the file name of the `.pdb` is stored (a small `CMakeLists.txt`
   change; say so). For the library DLLs, in the shared folder's copies only, overwrite the account name with the
   same number of `x` wherever it appears, and prove the app still runs with them. Then scan every file of the
   shared folder, text and binary, and report the count: it must be zero.

## Done means

Unzip the zip into a new folder whose name has a space in it, outside the repository. With `PATH` cut down to
Windows' own folders and no `PYTHON*` variables set:

- `Start Prometheus.bat 8781` shows the window with the demo open, with no question asked. Give the seconds from
  start to the demo being shown, and a picture.
- The tools answer on 8781: `view`, `caught`, `picture`, and one build (`open_file` on a demo STEP, then `set_pull`).
- The box and the end cap start files work.
- `Connect Claude.bat` writes a `.mcp.json` whose paths exist and whose door starts (`mcp.py` answers a tool list).
- `Send feedback.bat` makes its zip from a made-up comment file.
- Nothing in the shared folder holds the account name; nothing it started is left running; the tool server was
  started from the shared folder's Python (give its path from the process list).
- Sizes: the folder and the zip, in MB. `make.py` again gives the same folder.

Not yours: the Comment button and the `comment` tool (the other job), `prometheus\app.py`, the panels.
