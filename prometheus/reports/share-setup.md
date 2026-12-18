# Report: setup (the repository sets itself up)

A tester clones the repository, opens it in Claude Code and says "set this up, then open my STEP file". Their Claude
reads `CLAUDE.md`, runs `./setup.bat -Check`, and with the person's yes runs `./setup.bat`, which gets the ready-built
app from one zip (SHA-256 checked) into `runtime\`, writes `.mcp.json` and proves the copy works. `./run` then starts
the window and calls the tools, the same line in PowerShell and Git Bash.

## Files

| file | what |
|---|---|
| `setup.ps1` (new) | `-Check [-Json]`, the default route (`-Zip`, or the address in `release.json`), `-FromSource [-WhatIf] [-Yes]`. Windows PowerShell 5.1 syntax, ASCII only. `-ProofPort N` picks the proof's port (default: a free one); `-NoProof` skips it. |
| `setup.bat`, `setup.sh` (new) | one-line ways in: `setup.bat` for PowerShell and cmd, `setup.sh` for Git Bash (on anything but Windows it says in one sentence that the beta is for Windows). |
| `run.cmd`, `run` (new) | the one start command and the command-line door. PowerShell and cmd run `run.cmd` for `./run`; Git Bash runs `run` (a sh script). Both find the app the same way: the shared folder (`python\` beside `prometheus\`), a checkout built from source (`.venv` + `prometheus\native\build\Prometheus.exe`), or `runtime\<name>`. |
| `CLAUDE.md` (new) | for the tester's Claude, 68 lines; reads right in a checkout and in the shared folder. |
| `prometheus/VERSION` (new) | `Prometheus beta v1.2` and one LF (the other two jobs make the same file). |
| `prometheus/package/release.json` (new) | name, zip, bytes, sha256 of the package job's zip, and `url` empty. |
| `prometheus/tool.py` (changed, additive) | `tool <name> [value] [name=value ...]` besides the JSON form; port from the `.mcp.json` beside `prometheus` when no `--port`/`PROMETHEUS_PORT`; `PROMETHEUS_NO_START` (set by `./run`: refuse with a plain sentence instead of starting a window-less app); `PROMETHEUS_ASCII` (set by `./run`: `\u00b0` escapes, so PowerShell 5.1's code page cannot garble the answer); a relative `path` is made full. The JSON form and every old behaviour are unchanged. |
| `README.md`, `TESTING.md` | the top of README and "Start it" in TESTING rewritten to clone, open in Claude Code, "set this up, then open my STEP file". The rest is unchanged. |
| `.gitignore` | `/.mcp.json`, `/vcpkg/`, `/sessions/` added. `runtime/` was already there. |

Why `run` and `run.cmd`, not one file: from Git Bash, a `.cmd` in a folder whose path has a space cannot take a quoted
argument (cmd strips the first and last quote of the line: `'C:\...\fresh' is not recognized`). Proven both ways
below. For the same reason Git Bash uses `./setup.sh` for `-Zip '<path>'`; `./setup.bat -Check` works from both.

## Tests (a fresh clone of this worktree in a scratch folder named `fresh clone`; uncommitted files copied in)

All run on this computer: Windows 11, Windows PowerShell 5.1, Git Bash. PowerShell 7 is not installed here: not tried.

1. **`-Check` on a fresh clone**, Git Bash: `missing the app: not set up yet`, `missing the tools connection: no
   .mcp.json in this folder`, `Not ready. Run ./setup.bat to get the ready-built Prometheus beta v1.2 (120 MB); no
   compiler is needed.`, exit 1. `-Json` gives the same, exit 1. A checksum of every file before and after: no file
   changed.
2. **No address, no zip**: `No download address for Prometheus beta v1.2 is published yet, and no zip was given.`, then
   the two ways (ask for the zip and run `-Zip`, or `-FromSource`), exit 1.
3. **Wrong SHA-256** (the package zip with one byte added): `Refused: Prometheus-beta-v1.2.zip is not the zip this
   checkout expects (its SHA-256 is 65CA..., not AD7A...) ... Nothing was changed.`, exit 1, no `runtime\`.
4. **`-Zip` with the package job's zip** (path with a space), from PowerShell: SHA-256 matches, unpacked into
   `runtime\Prometheus beta v1.2`, `.mcp.json` written, `Proof: Opened assembly.step: 9 parts ... 9 parts built.`,
   `Ready.`, exit 0, 18 seconds. `.mcp.json` names the runtime copy's `python\python.exe` and `prometheus\mcp.py`;
   both exist. `-Check` then: three lines found, `Ready.`, exit 0. The proof's server was stopped (port free, no
   process left, its temporary session folder removed).
5. **Second runs**: `./setup.sh -Zip '<good zip>'` and `./setup.sh` again: `Ready ... nothing to do.`; file sizes and
   times of every file the same before and after.
6. **Start**: `./run start 8785` from PowerShell: `Starting Prometheus on port 8785 ... 9 parts built. Ready in 12
   seconds.` The window was on screen with the demo (picture taken through `./run picture`). `.mcp.json` in the
   checkout then says port 8785. `./run start 8785` again from Git Bash: `Prometheus is already open on port 8785;
   opening the nine-part demo in it.` (no second window).
7. **The three examples in CLAUDE.md, as written**, from PowerShell and from Git Bash, exit 0 each:
   `./run open_file 'prometheus/demo/usecases/box/session.json'` -> `Opened skew-sliders.step: 1 part ... 1 part
   built.` (the file it opened: `...\fresh clone\prometheus\demo\usecases\box\skew-sliders.step`, a space in it);
   `./run caught` -> `Nothing is caught on skew-sliders.`; `./run view opening=0.5 look_from=-Y` -> `Slider-12 out.`,
   `look_from` [0, -1, 0]. Also a full path with a space, both shells:
   `./run open_file 'C:\...\fresh clone\prometheus\demo\session.json'` -> `Opened assembly.step: 9 parts`.
   With nothing running: `./run caught --port 8786` -> `Prometheus is not running on port 8786. Start the window
   first: ./run start`, exit 1. `./run feedback` with no comment -> the package's "There is no comment yet" lines.
8. **`-FromSource -WhatIf`** (Git Bash): found Python 3.12, Git, the Build Tools; missing `.venv`, the libraries (no
   vcpkg is visible from a scratch folder) and the exe; the plan lists vcpkg at commit 2f5a750a236d plus the five
   libraries, the `.venv`, build.bat, `.mcp.json`, the proof, each with its size, and ends `That is the plan; -WhatIf
   did nothing.` With `PROMETHEUS_VCPKG` set to this computer's vcpkg: `found the libraries`, step 4 "already there,
   skip". With the Build Tools folder renamed in a scratch copy of the script, step 3 shows its size and the licence
   note is printed. Without `-Yes` and no way to ask: `Nothing was installed: this window cannot ask a question...`.
9. **`-FromSource -Yes` for real**, with `PROMETHEUS_VCPKG` set (so the winget and vcpkg steps were already there and
   skipped): `.venv` made and `pip` installed the four pinned packages, `build.bat` built `Prometheus.exe` in the
   folder with a space, `.mcp.json` rewritten to the `.venv`, `Proof: ... 9 parts built.`, `Ready.`, 84 seconds.
   `-Check` and `-Check -FromSource` then: everything found, `Ready.`, exit 0. `./run start 8785` (with the package
   job's `launch.py` copied into the scratch clone, as it will be after the merge) started the window from the source
   build; the MCP door named in `.mcp.json` answered `initialize` and `tools/list`.
10. **Self-check** (`run.py quick --port 8786`, log searched for "checks passed"): before any change `31/31 checks
    passed`; after: `30/31`, the one failure being `engine-ways-deferred` ("ways() status is partial", the
    timing-sensitive engine check; no file of this job is in its path). Rerun alone: `1/1 checks passed`.
11. **The whole zip route again** in a second fresh clone with the final files: `-Check` exit 1; wrong zip refused;
    `./setup.sh -Zip '<good zip>'` -> `Ready.`; `-Check` -> `Ready.` exit 0; a second run changed no file; `git status`
    shows only this job's files (`runtime\` and `.mcp.json` are ignored).

## Not run, and why

- `winget install` (Python, Git, Build Tools), fetching vcpkg and `vcpkg install`: not allowed on this computer.
  Tested only by `-WhatIf`, by their detection, and by reading. The winget ids, the Build Tools override
  (`--wait --passive --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended`) and the vcpkg commands are
  unproved.
- Downloading the zip from an address: no address is published. `Get-Download` is unproved.
- PowerShell 7, a second PC, a Restricted execution policy outside Claude Code (`setup.bat` passes
  `-ExecutionPolicy Bypass` for its own process), Windows long-path limits (a clone deeper than about 120 characters
  may fail to unpack; setup then says to clone to a shorter folder).

## For the package job and the coordinator

- Ship `setup.ps1`, `setup.bat`, `setup.sh`, `run.cmd` and `run` at the top of the shared folder, and the repository's
  `CLAUDE.md` (make.py already prefers it). In the shared folder `./setup.bat -Check` finds the app in place and only
  `.mcp.json` can be missing; `./run start` calls the folder's own `prometheus\package\launch.py`.
- `prometheus/package/release.json` must not go into the zip (its SHA-256 would describe itself), and must be updated
  (bytes, sha256; url once published) every time the zip is rebuilt. Simplest: make.py writes these fields into it,
  keeping `url`.
- `launch.py` and `feedback.py` must be in the repository at `prometheus/package/` for a source build's `./run start`
  and `./run feedback`; without them `./run start` says so plainly.
- `setup.sh` and `run` should be committed as executable (`git update-index --chmod=+x setup.sh run`); Git Bash runs
  them either way.

## After the check

The checker's faults (`check-share-setup.md`), fixed and re-run in a scratch clone named `clone [b] & c`:

1. **Download into a folder with `[ ] &`**: now `HttpWebRequest` into a `FileStream` (no wildcard reading). Served the
   zip from `python -m http.server` on 8786: `./setup.bat` downloaded, checked, unpacked, proof "9 parts built",
   `Ready.`, 17 s; the same from `./setup.sh`. With nothing serving: `The download failed: Unable to connect to the
   remote server. Check the internet connection...`, and no empty `runtime\download` (or `runtime\`) is left. After
   a good download the empty `download` folder is removed too.
2. **`setup.bat` from Git Bash with a quoted path**: cannot be fixed (cmd's own quote rule; still `'D' is not
   recognized` for `R&D [v2] x.zip`). CLAUDE.md now has one table with the PowerShell line and the Git Bash line for
   every setup command; README and TESTING give both. `./setup.sh -Zip '...R&D [v2] x.zip'` and the PowerShell
   `./setup.bat -Zip '...'` both reach the SHA-256 check.
3. **`./setup.sh -Zip /c/Users/.../x.zip`**: setup.sh turns it into `C:\...` (cygpath) and setup.ps1 accepts
   `/c/...` too: `The SHA-256 matches.`
4. **Wrong argument names**: `./run set_pull dir=+Z` -> `set_pull has no argument called dir. set_pull takes:
   direction, why.`; `./run view show_issues=false` -> `view has no argument called show_issues. view takes: ...`;
   a name given twice says so with the list. A value holding `=` still works: `./run open_file 'C:\a=b\none.step'`
   reaches the app ("There is no file at C:\a=b\none.step"); for a text main argument (`comment`) a word like
   `speed=slow` stays part of the text.
5. **JSON in PowerShell 5.1**: `./run set_pull '{"direction":[0,0,-1]}'` -> `Those arguments are not valid JSON
   (PowerShell takes the quotes out of it). Give them as name=value instead, for example: ./run set_pull
   direction=0,0,1. set_pull takes: direction, why.` CLAUDE.md shows no JSON form.
6. **`.mcp.json`**: setup keeps every other server and key and only adds or updates `prometheus` (tested with an
   `other` server and a `note` key: both kept). Not valid JSON: `a copy of it is kept as .mcp.json.broken-<time>`.
   `./run start` in a checkout now merges the copy's entry into the checkout's `.mcp.json` (tool.py `--take-mcp`)
   instead of copying the file over it: `other` and `note` survived a start. **Own copy**: before a tool call `./run`
   reads the command line of the process listening on the port; with another clone's tool server on 8785, both
   shells answer `The Prometheus on port 8785 is another copy, not this folder's. Start this folder's window first:
   ./run start`, exit 1. (If the command line cannot be read, the call goes through.)
7. **`./run where` with `&`**: prints the two paths in quotes, both shells. Git Bash's `run` also failed outright in
   that folder (Git Bash rewrote `/tmp/...clone [b] & c/...` to `C:\tmp\...`); it now works with the folder's
   Windows form (`pwd -W`).
8. **CLAUDE.md** (77 lines): how to see a picture (`file` in the answer names a JPEG; read it), the one-time
   question to allow the project's `prometheus` server after a restart, and that `./run start` with a window open
   leaves it alone. That last line is true only once the package job's launcher stops re-opening the demo: today
   `./run start 8785` into an open window still re-opened it ("opening the nine-part demo in it").
9. **build.bat**: the toolchain path is quoted. Built in `fresh clone 2` with `PROMETHEUS_VCPKG` set to a folder
   named `vc pkg` (a junction to this computer's vcpkg, removed after): `Built: ...Prometheus.exe`, 23 s.
   build.bat still cannot run from a folder with `&` in its path (`set HERE=%~dp0` is unquoted); not touched.

The three CLAUDE.md examples ran again as written in `clone [b] & c` from PowerShell and Git Bash, exit 0 each.
Quick self-check after the fixes: `31/31 checks passed in 146.5 s`.

Also changed now: `prometheus/native/build.bat` (one line), `.gitignore` (`/.mcp.json.broken-*`). The shared folder's
`.mcp.json` is still written whole by the package's `launch.py`, so other servers there are dropped at each start;
that is the package job's file.
