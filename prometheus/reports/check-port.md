# Check of job `port` (pick 5): independent checker

Branch `build/port` at baeccaa (the builder's commits 23bb159, 247354f, baeccaa), checked on 18 December 2026 on
the owner's PC. Every case ran once unless the text says otherwise.

**Setting.** Only ports 8787 to 8789. Each holder was `hold.py` (eight lines of Python that bind and listen), started with
`Start-Process` and stopped with `taskkill /PID <launcher> /T /F`. The `.venv` `python.exe` is a launcher, so the
listening process is its child; that child is the process id the messages name. Every run set
`PROMETHEUS_PORT_BOOK=%TEMP%\pcheck\book.json` and `PROMETHEUS_PORT_RANGE=8787-8789`, so the owner's real book was never
written: `%LOCALAPPDATA%\Prometheus\ports.json` did not exist before the check and did not exist after it. The copies
were three fresh clones of `build/port` (`git clone --branch build/port <worktree> c1`, also `c2` and `c3`, in
`%TEMP%\pcheck`), a package made by this branch's `make.py` (`pkg`) and a byte copy of that package (`pkg2`). Every
window I started was stopped by the process id in its `sessions\running.json`.

## Verdict

- All nine scenarios in the report held when rerun. Scenario 9 held in the parts that can run here.
- Of the extra cases in the check brief, all held but one: **`./run start <port>` leaves the command-line door on the
  file's port** (C below). That is a regression against `draft`.
- Two weaknesses lie outside the report's claims:
  - The book forgets a copy whose folder moved, and it is never rebuilt. A new copy can then take that copy's port.
  - A port file saved with a byte-order mark reads as "no port".
- Nothing in code was changed by me.
- Self-check: see the end.

## The report's claims, rerun

| # | Claim | Held | Command and output (short) |
|---|-------|------|------------------------------|
| 1 | A fresh clone's setup with 8787 held picks 8788 and writes it | yes | c1: `./setup.sh -PortRange 8787-8789 -NoProof`, holder on 0.0.0.0:8787, and the environment range set to `8789-8789`, so the run also shows that `-PortRange` wins over it. Output: "The port: This copy now uses port 8788. (written in .prometheus-port)". Result: `.prometheus-port` 8788, `.mcp.json` `"--port", "8788"`, book `{"8788": c1}`. 13.0 s, unpacking included. |
| 2 | `./run start` uses it; the tools reach the app | yes | `./run start none` printed "Starting Prometheus on port 8788 ... Ready in 3 seconds". `./run decisions` gave the app's "No file is open. ...". The MCP door exactly as `.mcp.json` names it (runtime `python.exe`, `mcp.py --port 8788`), fed three messages: `initialize` returned `{'name': 'prometheus', 'version': '2'}`, `tools/list` returned 18 tools, `tools/call decisions` returned "No file is open. ...". `ports.py who 8788 --app <c1 runtime>` gave `ours`, python.exe 94776. Stopped with `taskkill /PID 12408 /T /F`, then 8788 had no listener. |
| 3 | A restart keeps the port; setup again keeps it | yes | PowerShell `& c1\run.cmd start none`: port 8788 (window 33692), and `run.cmd decisions` answered. `./setup.sh -Check`: "found the port: 8788 (.prometheus-port), free / Ready.", exit 0. `./setup.sh -NoProof`: "... nothing to do.", both files still 8788. |
| 4 | Two clones get different ports and run side by side | yes, and more directly than in the report | c2's setup ran with 8788 free and unheld, but written down by c1, and 8787 held. Output: "This copy now uses port 8789." So the book alone decided it. Both windows then ran: c1 on 8788 (72124), c2 on 8789 (51332). `./run decisions` in each answered from its own app. `who 8788` gave python.exe 93596 from `c1\runtime\...`; `who 8789` gave python.exe 82696 from `c2\runtime\...`. |
| 5 | Port taken at start: say who and what to do, and stop | yes, on every route | 8788 held on 127.0.0.1 (listener 101680). `./run start none`, exit 1: "Prometheus did not start. Port 8788 is held by another program: python.exe (process 101680). Stop that program, or run setup again in this folder (...) to give this copy another port." `./run decisions`: exit 1, the same sentence. `./setup.sh -Check`: exit 1, "missing the port: Port 8788 is held by ...". Both files still 8788. Worktree `app.py --port 8788`: exit 2, "Prometheus did not start: Port 8788 is held by ...". Worktree `mcp.py --port 8788`: `initialize` returned error -32603 "The Prometheus app did not answer: Port 8788 is held by ...". Worktree `tool.py decisions --port 8787`: exit 1, naming the 0.0.0.0 holder, python.exe (process 85400). |
| 6 | An older setup whose `.mcp.json` names a held port | yes | c3 with no `.prometheus-port`, `.mcp.json` on 8787, 8787 held and not written down by any copy, range 8787-8788. `-Check`: "missing the port: not chosen yet (no .prometheus-port); setup chooses one". Setup: "The port in .mcp.json cannot be kept: Port 8787 is held by another program: python.exe (process 3108), so this copy takes another. This copy now uses port 8788." Both files 8788. (The same run with 8787 written down by another copy said "The port in .mcp.json, 8787, is written down by another copy, in ...\pkg\Prometheus beta v1.2." and also moved.) |
| 7 | The holder is this copy's own tool server: join it | yes | c1's runtime `app.py --port 8788 --home %TEMP%\pcheck\home7` started alone (81016). Then `./run start none` printed "Starting Prometheus on port 8788 ... Ready in 0 seconds" (window 77984). 81016 stayed the only listener on 8788, and `./run decisions` answered. |
| 8 | A copy with nothing written down chooses at its first start | yes | The package's first start (D below): "This copy now uses port 8787. Starting Prometheus on port 8787 ...". |
| 9 | The owner's copy keeps 8765 | yes, as far as it can run here | In this worktree (no `.prometheus-port`, no `.mcp.json`), `tool.port_from([])` returns 8765, computed offline with no request sent. `app.py` line 2265 reads `ports.recorded(HERE.parent) or 8765`. `start-prometheus.bat` line 4 still says `--port 8765`. `git diff --stat draft..HEAD -- prometheus/engine prometheus/native` is empty. The owner running setup in his own copy was not run: the main checkout is off limits. |

Other claims:

- `make.py` ships `ports.py`: **held**. A package was built (D), and its `ports.py`, `launch.py`, `tool.py`,
  `app.py` and `mcp.py` are byte for byte the branch's.
- No account name and no path of this PC in the commits: **held**. `git show <c>` piped through a case-blind count
  of the account name gives 0 for all three commits, and a search for a drive-letter `Users` path also gives 0.

## The extra cases the check brief named

**A. Two clones with the same port file copied over: held.**

- Clone. c3 was set up on 8787. Then c1's `.prometheus-port` and `.mcp.json` were copied over c3's while c1's window ran
  on 8788.
  - c3 `./setup.sh -Check`, exit 1: "missing the tools connection: .mcp.json points to another copy of the app" and
    "missing the port: 8788 is written down by another copy too, in %TEMP%\pcheck\c1; run ./setup.sh again ...".
  - c3 `./run decisions`, exit 1: "The Prometheus on port 8788 is another copy, not this folder's. Start this folder's
    window first: ./run start".
  - c3 `./run start none`: "This copy's port, 8788, is written down by another copy, in ...\c1. This copy now uses
    port 8787. Starting Prometheus on port 8787 ...". It rewrote `.mcp.json` with c3's own paths, and `-Check` was then
    clean.
  - Until that start (or setup), Claude Code opened in c3 would read the copied `.mcp.json`, which names c1's door.
    That comes with copying a folder, and `-Check` says so.
- Package. pkg2, a byte copy of pkg made while pkg's window ran on 8787, started with `Start Prometheus.bat "" none`:
  "This copy's port, 8787, is written down by another copy, in ...\pkg\Prometheus beta v1.2. This copy now uses port
  8789." Its `.mcp.json` names pkg2's own `mcp.py`.

**B. The port file deleted: held.**

- c2's `.prometheus-port` was deleted; `.mcp.json` said 8789.
- `tool.port_from([])` returns 8789 (it falls back to `.mcp.json`).
- `./run decisions`: "Prometheus is not running on port 8789. Start the window first: ./run start".
- `-Check`: "missing the port: not chosen yet (no .prometheus-port)".
- `./run start none`: "This copy keeps port 8789. Starting Prometheus on port 8789 ...". The file was back, and the
  tool answered.

**C. `--port` on the command line against the file: the window follows it, the command-line door does not (failed).**

What held:

- In `tool.py`, `--port` beats `PROMETHEUS_PORT`, which beats the file. `port_from` printed 8788 (file only), 8789
  (`--port 8789`), 8787 (env 8787) and 8789 (env plus `--port`).
- `app.py --port 8788` used 8788 (row 5).
- `./run start 8789 none` in c1 while c2 ran on 8789 was refused: "Port 8789 is held by another copy of Prometheus:
  python.exe (process 82696), from the copy in ...\c2\runtime\Prometheus beta v1.2. Close that copy's window, or ...".
  Nothing moved.
- `./run start 8787 none` in c2 while c2's own window was open on 8789: "This folder's window is already open on port
  8789, not 8787; it stays there until it is closed."

What failed. With c2 and c3 closed, c2 `./run start 8787 none` opened the window on 8787 and **rewrote `.mcp.json` to
8787 while `.prometheus-port` stayed 8789**. Then:

    $ ./run decisions                      (c2, window open on 8787)
    Prometheus is not running on port 8789. Start the window first: ./run start        exit 1

- On `draft`, `tool.py` took its port from `.mcp.json`, which `./run start <port>` had just written, so the two agreed.
  On this branch `tool.py` reads `.prometheus-port` first. So the command-line door, which `CLAUDE.md` tells Claude to
  use until the tools show up, cannot reach a window started with a port. The `run` usage still offers
  `./run start [port]`.
- Also, 8787 was c3's written-down port. `--port` took it without a word, and c3's `./run start none` then refused:
  "Port 8787 is held by another copy of Prometheus: python.exe (process 34572), from the copy in ...\c2\runtime\...".
  That refusal is right, since the person asked for the port.
- `-Check` in c2 then said "8789 in .prometheus-port, but .mcp.json says 8787; run setup again", and setup mended it
  (kept 8789 and rewrote `.mcp.json`).
- **For the builder** (not changed by me), pick one:
  - `./run start <port>` leaves `.mcp.json` alone (the port is for this run only), or
  - the tool door in a checkout takes the port of this folder's running window (`runtime\<name>\sessions\running.json`)
    before `.prometheus-port`, or
  - `./run start <port>` also writes `.prometheus-port`, after the book check.

**D. The package's `launch.py` path: held.** The report had not built a package.

- `make.py --no-build --out %TEMP%\pcheck\pkg` ran from clone c3, its build folder filled from the runtime's ready-built
  window. It took 69 s and made 380 MB in 2391 files; the account-name scan found 0. (It also rewrites that clone's own
  `release.json` and pieces, which is what it is meant to do.)
- pkg's first `Start Prometheus.bat "" none` chose 8787 (8788 and 8789 were written down by c1 and c2). It wrote
  `.prometheus-port` and a `.mcp.json` naming `<pkg>/prometheus/mcp.py --port 8787`. pkg's `tool.py decisions` with no
  `--port` answered from the app. A restart (`./run start none` in pkg) kept 8787.
- pkg2 with 8789 held by my listener (process 7704), `Start Prometheus.bat "" none`, exit 1: "Prometheus did not start.
  Port 8789 is held by another program: python.exe (process 7704). Stop that program, or run setup again in this
  folder ...". The file was unchanged. After the holder was stopped, the next start came up on 8789.
- Setup in a shared folder, with 8789 held:
  - `./setup.sh -Check` named the holder.
  - `./setup.sh -NoProof`: "This copy's port cannot be kept: Port 8789 is held by another program: python.exe (process
    41964), so this copy takes another. This copy now uses port 8788."
  - So the refusal's advice works in a shared folder. The package `CLAUDE.md`'s other advice ("delete .prometheus-port
    and start again") was not run; it follows from `launch.py` as read.

**E. Setup run twice: held** (row 3; pkg2 too).

**F. A held port whose holder exits before start: held.** In c1, the start was refused while 8788 was held (row 5).
The holder was stopped (`taskkill /PID 80872 /T /F`). With no setup in between, `./run start none` printed "Starting
Prometheus on port 8788 ...", and `-Check` then said "in use by this copy's own tool server". The same happened for pkg2
(D).

**G. Also tried:**

- **IPv6-only holder on `[::1]:8788`** (the report had not tried it).
  - `ports.py who 8788`: `other`, python.exe (process 95392).
  - c1 `./run start none`: exit 1, naming it.
  - Worktree `app.py --port 8788`: exit 2, naming it.
  - A plain bind of 127.0.0.1:8788 beside it succeeded, so the table read is what catches it. **Held.**
- **Range exhausted.** c1 setup with 8787 held, 8788 held and 8789 c2's: "No port for this copy: This copy's port
  cannot be kept: Port 8788 is held by another program: python.exe (process 101680), so this copy takes another. No
  port from 8787 to 8789 is free and unclaimed by another copy. Close some programs, or give setup another range
  (-PortRange 8800-8830)." Exit 1, files unchanged. **Held.**
- **A second `./run start` while the window is open**: "Prometheus is already running on port 8788. Nothing in it was
  changed." **Held.**
- **Setup's proof** (the report never ran it). pkg2 `./setup.sh -ProofPort 8789`: "This copy keeps port 8788 ...
  Proving it works: starting the tool server with no window on port 8789 ... Proof: Opened assembly.step: 9 parts, read
  in 3.34 s. 15 decisions replayed from the saved session; 9 parts built. Ready." It took 14.2 s, and no listener was
  left on 8789. **Held**, in the shared-folder layout only. `-ProofPort` was given because the default proof port lies
  outside my range.
- **A corrupt book** (`{not json`): read as empty and rewritten on the next choose. **Held**, offline (below).

## Weaknesses outside the report's claims (for the builder; not changed)

1. **The book forgets a copy that moved, and is never rebuilt.**
   - A copy enters the book only when it chooses: setup's port step, or a start that had to choose. A start or a "ready"
     setup never adds it again.
   - So a copy whose folder was moved or renamed drops out, because its old folder no longer holds the port. Every copy
     drops out when the book is lost or the copies run under different Windows accounts.
   - A new copy can then take that copy's port. Shown twice:
     - c2 against an empty book (`PROMETHEUS_PORT_BOOK=...\book2.json`), its two files deleted, setup: "This copy now
       uses port 8787", the port c3 had written down. c2 and c3 both had 8787.
     - Offline (`offline.py` in the checker's scratch folder, throwaway folders, a third book): copy A (8787) was moved
       to A-moved. A new copy B's `choose` gave 8787. A-moved's `check` then said "8787 is written down by another copy
       too, in <tmp>\B".
   - It is not silent: the moved copy's next start sees B's claim and chooses again (as in A). But then its Claude Code
     has to be restarted.
   - Suggested fix: every start that does not need to choose (`launch.py`), and setup's ready path, re-enter this copy
     in the book when no other copy holds that entry. That heals a moved copy or a lost book at its next start.
2. **A port file with a UTF-8 byte-order mark reads as no port.**
   - `ports.recorded` returns None for `\ufeff8788`, and the next `choose` silently replaced it with 8787 (offline).
   - Setup writes the file without a mark, so this matters only for a hand-edited file. Windows PowerShell's `>` writes
     UTF-16, and `Out-File -Encoding utf8` adds a mark.
   - `encoding='utf-8-sig'` in `recorded()` covers the mark; UTF-16 needs a few lines more.
3. **Wording.**
   - "... or run setup again in this folder to give this copy another port" also appears when the port came from the
     command line, where the copy's own port is fine.
   - `app.py` run from a checkout's `prometheus` folder, while that checkout's runtime app holds the port, calls it
     "another copy of Prometheus ... from the copy in <checkout>\runtime\...". The refusal is right; the words are odd.
4. **Read in the code, not reproduced.**
   - `tool.ensure_app` passes `PROMETHEUS_APP` to `ports.state`, and that is unset outside `./run`. If this copy's own
     app listens but does not answer `/tools` within 1.5 s, the door would say "held by another copy of Prometheus",
     naming this very copy.
   - The app is a `ThreadingHTTPServer`, so this should be rare.
   - `os.environ.get('PROMETHEUS_APP') or HERE.parent` would name it right.

## What I fixed

Nothing in code. This report is the only file I added.

## Not checked

- A real foreign program on 8765, such as LogiPluginService. 8765 is the owner's; the stand-ins were my listeners on
  0.0.0.0, 127.0.0.1 and ::1.
- The owner running setup or `./run start` in his own copy.
- Claude Code itself restarted in a clone. The MCP door was driven by hand (row 2).
- `setup.bat` from PowerShell or cmd (only `setup.sh` was used); `-FromSource` with the port step; a port Windows
  reserves (that needs `netsh` as administrator); the proof in a checkout layout (it ran in the shared layout).
- Two setups at the same moment. The book is written through a temporary file and `os.replace`, with no lock, so two
  `choose` runs at once could take the same port. This was read in the code, not run.
- Copies reached through short (8.3) names, junctions or `subst` drives.

## The self-check

- `python -B prometheus\tests\run.py quick --port 8789` on baeccaa, after every window and listener of mine was
  stopped: **31 of 32 in 185.0 s.** The one failure is `engine-ways-deferred`, "box odd pull: ways() status is
  partial" (20.8 s). This is the same as the report.
- That check alone (`run.py quick --only engine-ways-deferred --port 8789`), run back to back:
  - on the base commit d843d57, in a fresh clone: **fails the same way** (25.4 s);
  - on build/port: fails (24.6 s).
- It calls only the engine, and `prometheus/engine/` is unchanged on this branch. So it is not this job's doing,
  as the report says. Why it fails was not looked into.
- After the self-check, `%LOCALAPPDATA%\Prometheus\ports.json` still did not exist.
