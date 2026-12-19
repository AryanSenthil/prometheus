# Round 4 test: setup, run, ports and the package (job `t-setup`)

Branch `build/t-setup`, cut from `build/next` at 6cadee6. Ports 8851 to 8858 only. Every run set
`PROMETHEUS_PORT_BOOK` to a scratch file, so the real book in `%LOCALAPPDATA%\Prometheus\ports.json` (it holds only
the owner's try-out copy, 8777) was never written: it reads the same before and after. Scratch clones were under
`%TEMP%\r4setup` and are deleted. The machine was shared with about a dozen agents; times are loaded times, one run
each unless it says otherwise.

**Status: stopped early at the coordinator's word (token budget).** One defect fixed with its test; two defects found
and not fixed (reproductions below); the final whole `run.py quick` was skipped as told. Only the two new checks ran.

## Read

| file | lines | what it does |
|---|---:|---|
| `setup.ps1` | 885 | `-Check [-Json]`; the default route (pieces, else a found zip, else a download); `-Zip`; `-FromSource [-WhatIf] [-Yes]`; port step through `ports.py`; `.mcp.json`; the proof (app on a spare port opens the demo, needs "9 parts built") |
| `setup.sh`, `setup.bat` | 15, 4 | run `setup.ps1` with Windows PowerShell; setup.sh turns a `/c/...` `-Zip` path into `C:\...` |
| `run`, `run.cmd` | 66, 101 | find the app (shared folder, source build, `runtime\<VERSION name>`, else any `runtime\*`); `start` runs the checkout's `launch.py` with the app's Python; `where`, `tools`, `feedback`, tool calls |
| `start.py` | 58 | the first version's browser start (port 8793); the beta does not use it |
| `prometheus/ports.py` | 484 | the copy's port (`.prometheus-port`), the book, who holds a port (Windows tables), `choose`/`check`/`enlist`/`who` |
| `prometheus/package/launch.py` | 189 | start the window on the copy's port; refuse a held port naming the holder; join this folder's window; write `.mcp.json` |
| `prometheus/package/make.py` | 513 | builds the shared folder and zip, cuts the pieces, rewrites `release.json` (read only; not run, as told) |
| `prometheus/package/feedback.py` | 38 | zips `feedback\` beside the app's `prometheus` folder and prints where |
| `prometheus/package/release.json` | 12 | name, zip, bytes, SHA-256, pieces |
| `prometheus/native/start-prometheus.bat` | 4 | the owner's start on 8765 (unchanged) |
| `.mcp.json` as setup writes it | - | `command` = the runtime's `python.exe`, `args` = `-B <runtime>/prometheus/mcp.py --port <copy's port>`, forward slashes, UTF-8 without a mark |

## How setup chooses a port (read in `ports.choose`, and seen in the runs below)

1. Keep the port in `.prometheus-port` (else, for an older copy, the one in `.mcp.json`) when no other copy wrote it
   in the book and it is free or held by this copy's own tool server.
2. Otherwise the first port of the range (default 8765 to 8799, 8765 first; `-PortRange a-b` or
   `PROMETHEUS_PORT_RANGE`) that is free and not written in the book by another copy.
3. "Free" comes from Windows' listening tables (IPv4 and IPv6, any address), not from a bind, so a holder on 0.0.0.0
   counts. The book is `%LOCALAPPDATA%\Prometheus\ports.json` (or `PROMETHEUS_PORT_BOOK`); an entry whose folder no
   longer holds that port is dropped when read.
4. The port is written in `.prometheus-port`, the book and `.mcp.json`. The proof uses another port: `-ProofPort`, else
   one Windows hands out (an ephemeral port, never 8765).

## Failure modes listed

1. Fresh clone, path with spaces and `ü`, set up end to end, started, tools called, stopped. **Tested** by hand (run 1).
2. Setup twice. **Tested** (run 1): "nothing to do", every file's hash the same, book unchanged.
3. Two copies on one PC. **Tested** (run 2): the book alone moved copy B off copy A's free port; both windows ran.
4. A held port (Python listener on 0.0.0.0, not Prometheus). **Tested** (run 3): start, door and check name it; setup
   again moves the copy, as the words say.
5. Missing `.venv` and missing `runtime\` (a fresh clone). **Tested** (run 1, before setup): every `./run` verb says
   "not set up yet ... ./setup.sh -Check ... ./setup.sh", exit 1; `./run` alone prints the usage.
6. A piece missing. **Tested** (run 4): refused, but with words that are wrong for this case (For the owner, 1).
7. A piece truncated; one byte changed. **Tested** (run 4): "Refused ... Nothing was changed", exit 1. Not a defect:
   an empty, git-ignored `runtime\download\` is left; the next run works.
8. A stale zip of the same name in Downloads. **Tested** (run 4): **defect D2, not fixed** (below).
9. A path with a letter outside cp1252 (`ł`). **Tested** (run 5): **defect D3, not fixed**; and `./run feedback`
   crashed there: **defect D1, fixed**.
10. `-Check -Json` on a fresh clone. **Tested** (run 1): valid JSON, `ready: false`, four rows, exit 1. The variant with
    PATH cut to System32 (no Python, no Git) was **not run** (stopped early); by reading, plain `-Check` looks for
    neither (only `-FromSource` does).
11. `setup.sh` from Git Bash. **Tested** (runs 1 to 5, every setup ran through it).
12. `run.cmd` from cmd and PowerShell with quoted paths. **Tested** (run 2): `& "<...Prüf Kopie A>\run.cmd" start none`,
    `where`, `open_file "<path with ü and spaces>"` from PowerShell; the same with `cmd /c ""<copy B>\run.cmd" ..."`.
13. `./run where`, `./run tools`, `./run feedback` with no comment and with one. **Tested** (runs 1, 5).
14. The version name everywhere a tester sees it. **Tested** by check `setup-release-agrees` (VERSION, release.json,
    zip and piece names, README and CLAUDE.md titles, setup.sh's line; the pieces' bytes and SHA-256).
15. `run.cmd`'s `set /p` of the LF-only VERSION (it picks the `runtime\` copy when two are there, as after an
    upgrade). **Tested**: it reads `Prometheus beta v1.2` exactly.
16. Setup's proof words against the current app (v1.3 will ship this app.py): read only. app.py still says "N parts
    built", but a part still checking after the 8 s budget is left out of N, so on a slow PC the proof could fail
    with "not with nine parts built" (For the publish step).
17. `.mcp.json` with a UTF-8 byte-order mark: read only. `tool.put_mcp_entry` (used by `./run start`) reads it with
    plain `utf-8`, calls it "not valid JSON", copies it aside and keeps only the prometheus entry; setup and ports.py
    read a mark fine. Not run, not fixed (needs a hand-written file between setup and start).
18. The window's own messages, launch.py's prints with a folder in them in Git Bash: same cp1252 cause as D1, read
    only (a copied port file under a user folder with `ł`); not fixed.
19. Upgrade from v1.2 to v1.3 in one clone while the v1.2 window runs: read only. `choose` treats the old runtime's
    tool server as "this folder's own Prometheus" but not as `ours`, so it takes another port and a second window can
    start. Not run.
20. Not reached: `-FromSource -WhatIf` (never run without `-WhatIf`, and not run at all this round), a junction or
    8.3-name clone path, two setups at the same moment (the book has no lock).

## Runs (all on 18 December, this PC, Git Bash unless it says otherwise)

1. **Fresh clone** `git clone --branch build/t-setup <worktree> "%TEMP%\r4setup\Prüf Kopie A"`, range 8851-8851.
   Before setup: `./run where|start|tools` exit 1 "Prometheus is not set up in this folder yet. Run ./setup.sh -Check
   ...". `./setup.sh -Check -Json`: exit 1, `"ready": false`, rows Windows found, app/tools connection/port missing,
   next "Run ./setup.sh to set up the ready-built Prometheus beta v1.2 that came with this folder (120 MB)".
   `./setup.sh -ProofPort 8854`: joined 3 pieces, SHA-256 matches, unpacked, "This copy now uses port 8851", proof
   "9 parts built", Ready, exit 0, **23.1 s**. `-Check`: four rows found, Ready, exit 0. Setup again: "nothing to do",
   2.7 s; a SHA-1 over every file (3,667 paths) identical before and after. `./run start none`: up in 5.7 s; `where`
   names the runtime copy; `tools` lists 18; `open_file 'prometheus/demo/usecases/box/session.json'` "1 part built";
   `feedback` with no comment says so; `comment` "Comment 1 saved with a picture"; `feedback` made a zip holding
   `feedback/C-001.jpg` and `C-001.md`, **but printed the folder as `Pr�f`** (D1). Stopped with `taskkill /PID <window>
   /T /F` (pid from `running.json`): window, tool server and worker gone, 0 listeners on 8850-8858.
2. **Two copies.** Fresh clone "copy B", range 8851-8853, 8851 free but in the book under A: "This copy now uses port
   8852", 18.4 s. Both started (A by `run.cmd` from PowerShell, B by `cmd /c`); A opened the end cap, B the box;
   `./run decisions` in each answered from its own app; `./run decisions --port 8851` in B: "The Prometheus on port
   8851 is another copy, not this folder's." exit 1.
3. **Held port.** A's window stopped; a Python listener on 0.0.0.0:8851 (pid 95840). A: `./run start none` exit 1 and
   `./run decisions` exit 1, both "Port 8851 is held by another program: python.exe (process 95840). Stop that
   program, or run setup again ..."; `-Check` "missing the port: ..." exit 1; files still 8851. `./setup.sh -ProofPort
   8854`: "This copy's port cannot be kept: ... so this copy takes another. This copy now uses port 8853" (8852 is B's),
   Ready, 18.9 s; `./run start none` on 8853. The MCP door started exactly as A's `.mcp.json` says (stdio):
   `initialize` serverInfo prometheus, `tools/list` 18 tools, `tools/call decisions` the app's "No file is open."
   Windows and listener stopped by pid; 0 listeners after.
4. **Pieces** (fresh clone "copy C", `-NoProof`). Piece 2 moved away: "The ready-built Prometheus beta v1.2 did not
   come with this folder, no download address is published, and no zip was given. Ask the person who shared
   Prometheus for Prometheus-beta-v1.2.zip ..." exit 1; then `-Check` says "Run ./setup.sh to get the ready-built ...".
   Piece 3 cut by 1,000 bytes, and one byte of piece 1 flipped: each "Refused: ... its SHA-256 is 09B7.../1E64...,
   not E03A... Nothing was changed." exit 1, no app installed. **A file named `Prometheus-beta-v1.2.zip` (29 bytes)
   in `<scratch>\Downloads` with `USERPROFILE` pointed there for this one process**: "Found Prometheus-beta-v1.2.zip
   in ...\Downloads. ... Refused ... Get Prometheus-beta-v1.2.zip ... again, or pull the newest checkout." exit 1; the
   three good pieces in the clone were never tried (D2).
5. **A clone at `%TEMP%\r4setup\Kopie ł D`**, range 8855. Setup: Ready, proof "9 parts built", 26.1 s. `./run start`:
   "The tool server did not answer on port 8855 within two minutes", exit 1 (D3). `./run where` prints the path
   right. Window stopped by pid 77704. Separately, `feedback.py` copied into a folder named `enc test Michał` with a
   comment: zip made, then a `UnicodeEncodeError` traceback, exit 1 (D1).

## Tests written

`prometheus/tests/checks_r4_setup.py`, wired into `run.py` under `# round 4: setup`, both in quick, neither needs the app:

| check | asserts | time | runs |
|---|---|---:|---|
| `setup-release-agrees` | VERSION = release.json name; zip name = name with dashes; README and CLAUDE.md first lines and every "Prometheus beta v..." in setup.sh name it; every piece named, present, prefixed by the zip name; the joined pieces' byte count and SHA-256 equal release.json's | 0.1 s | 4, all PASS |
| `setup-feedback-non-ascii` | feedback.py in a folder named with `ł` and `ü`, output piped, no `PYTHONIOENCODING`: with no comment exit 0 and "There is no comment yet"; with one, one zip made, exit 0, its exact path printed in UTF-8 | 0.6 s | before fix 1 FAIL; after 3 PASS |

The publish step benefits from `setup-release-agrees`: a v1.3 `release.json` committed without matching pieces, or a
name left at v1.2 in README, CLAUDE.md or setup.sh, fails it.

## Defects found

**D1, fixed: `./run feedback` crashes when its output is piped and the folder has a letter outside cp1252.**
- Reproduction: a folder `...\Michał\` holding `prometheus\package\feedback.py` and `feedback\C-001.md`; run it from Git
  Bash or Claude Code's Bash tool (no `PYTHONIOENCODING`): the zip is made, then `UnicodeEncodeError`, exit 1. With
  `ü` the path prints as `Pr�f`. (Claude Code's PowerShell tool sets `PYTHONIOENCODING=utf-8`, so it is fine there.)
- Cause: `prometheus/package/feedback.py` `main` printed with the pipe's cp1252.
- Fix: 5a86b57, `sys.stdout.reconfigure(encoding='utf-8')`, as `tool.py` already does.
- Test `setup-feedback-non-ascii`: before the fix FAIL ("exit 1 with one comment: UnicodeEncodeError ... '\u0142'");
  after PASS, three runs.
- Note: in a clone, `./run feedback` runs the **runtime's** feedback.py (from the v1.2 zip), so the fix reaches
  testers only with the v1.3 zip.

**D2, not fixed: a stale zip of the same name in Downloads (or in the clone's folder) blocks setup.**
- Reproduction (run 4): in a fresh clone, put any other file named `Prometheus-beta-v1.2.zip` in
  `%USERPROFILE%\Downloads`, run `./setup.sh`: refused, exit 1, while the right pieces sit in the clone. The advice
  "get it again, or pull the newest checkout" cannot help; only deleting that file does.
- Cause: `setup.ps1` `Main` (around line 844): `Find-Zip` (the folder, then Downloads) is tried before `Join-Pieces`.
- Fix, proposed: when no `-Zip` is given, join the pieces first and look for a zip only when there are none. Not done:
  stopped before writing its test (a fake-pieces copy with `USERPROFILE` pointed at a scratch Downloads).

**D3, not fixed (not my area: app.py): the window never starts from a folder whose path has a letter outside
cp1252, and setup says Ready.**
- Reproduction (run 5): clone to a folder named `Kopie ł D`, `./setup.sh` (Ready), `./run start`: "The tool server did
  not answer on port 8855 within two minutes." The helper log ends in `UnicodeEncodeError: ... '\u0142'` at
  `print(f'Prometheus at http://127.0.0.1:{port}/  (sessions in {options["home"]})')`.
- Cause: `prometheus/app.py` line 3063 (the same line is in the v1.2 runtime): the window sends the tool server's
  output to a file, which Python writes in cp1252, and the sessions folder holds the `ł`.
- Setup's proof misses it because its `--home` is in `%TEMP%`. A tester whose Windows user name has such a letter
  (`C:\Users\Michał\...`) cannot start the window at all.
- Fix, proposed: the same one line as D1 at the top of app.py's `main` (stdout and stderr to UTF-8), and a check that
  starts app.py with a `--home` named with `ł` and its output to a file. It must go into the v1.3 zip to reach testers.

## For the owner

1. **Words for a missing piece** (run 4): setup says the app "did not come with this folder" and to ask for the zip,
   and `-Check` then says to run setup to get it. With two of three pieces there, the remedy is to restore the
   piece (`git checkout -- prometheus/package/download`, or clone again). New words would need your yes.
2. **D2 and D3** above want your yes before the v1.3 zip is cut; D3 blocks every tester with such a letter in their
   user name.

## Could not be tested

- `-Check -Json` with PATH cut to System32: not run (stopped early).
- `-FromSource`: never run without `-WhatIf` by rule; `-WhatIf` itself not run this round.
- Claude Code itself restarted in a clone: the MCP door was driven by hand (run 3).
- A real Logitech service on 8765; another PC; PowerShell 7 (not installed); `make.py`'s full build (the integrator's).

## For the publish step (v1.3)

- After `make.py`: commit the new pieces and `release.json` together; `setup-release-agrees` then checks they agree and
  that README, CLAUDE.md and setup.sh all say the new name (today they all say beta v1.2).
- Fixes in `prometheus/package/feedback.py` (D1) and any to `app.py` (D3) reach a clone only through the new zip:
  in a checkout, `./run feedback` and the tool server run the runtime's copies.
- Setup's proof needs "9 parts built" in the demo's answer. The new app leaves a part still checking after 8 s out of
  that count, so a slow PC could fail the proof; worth one run of the new zip's proof on a loaded machine.
- A clone already set up with v1.2 whose v1.2 window is running when v1.3's setup runs: read only (failure mode 19);
  it probably takes a new port and leaves two windows possible. Worth one try before Monday.

## Final runs

- `python -B prometheus\tests\run.py quick --port 8852 --only setup-release-agrees,setup-feedback-non-ascii`: before
  the fix 1/2 (the feedback check failed, 0.7 s); after, twice, 2/2 in 0.7 s each.
- The whole `run.py quick` was **not run**: skipped at the coordinator's word. The two new checks need no app and
  change no shared state; the other 40 were not touched by this job's commits.
- Left behind: nothing. 0 listeners on 8850-8858; no Prometheus or Python of mine running; `%TEMP%\r4setup` deleted;
  no `prometheus-proof-*` folder left in `%TEMP%`; the real port book unchanged.
