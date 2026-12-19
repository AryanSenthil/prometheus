# Job `port`: a port of its own (build round 3, pick 5)

Branch `build/port`, cut from `draft` (d843d57). Tester comment C-001: on the tester's PC port 8765 belongs to
Logitech's plugin service, so the agent's tools talked to Logitech's server until the window started.

**Status: the brief's scenarios all ran and held, on this PC, on 18 December, once each** (the restart twice). The
self-check is 31 of 32; the one failure (`engine-ways-deferred`) fails the same way on the base commit d843d57 and
calls only the engine, which this job did not touch. What was not run is listed at the end.

## What was found before changing anything

- Setup (`setup.ps1`, `Write-Mcp`) wrote 8765 into `.mcp.json`, or kept whatever port `.mcp.json` already had.
- `prometheus/package/launch.py` started on 8765, or quietly took the next free port when something held it; then
  `./run start` copied that port into the checkout's `.mcp.json`, which Claude Code had already read.
- `app.py`, `tool.py` and `mcp.py` fell back to 8765. `tool.py` took any JSON answer on the port as the app's.
- In a checkout, `./run start` ran the launch.py of the ready-built copy in `runtime\`: that is the beta v1.2 zip, so
  its Python is the released code and does not change with the checkout.
- Measured here (a Python listener of mine on 8787, stopped by process id): with the holder on 127.0.0.1, a server
  built like `app.py`'s is refused the port (WinError 10013). **With the holder on 0.0.0.0, a server on 127.0.0.1
  binds anyway**, and so does a plain bind. So "is the port free" cannot be answered by trying to bind; it comes from
  Windows' tables of listening ports (IPv4 and IPv6). This fits C-001: the tools reached Logitech until the app bound
  127.0.0.1 beside it.

## What changed

- `prometheus/ports.py` (new, standard library only): reads the listening-port tables (IPv4 and IPv6, any address),
  names the program on a port (file name, process id, and for a Prometheus tool server the copy it runs from, read
  from its command line), chooses a copy's port, and writes it down. Command line: `ports.py choose|check|who`.
- **Where the port lives:** `.prometheus-port` at the top of the copy, beside `.mcp.json`; both git-ignored. A book
  per user, `%LOCALAPPDATA%\Prometheus\ports.json`, records which copy wrote down which port; an entry whose folder no
  longer holds that port is dropped when read. For tests: `PROMETHEUS_PORT_RANGE=8787-8789` and
  `PROMETHEUS_PORT_BOOK=<file>`; setup also takes `-PortRange 8787-8789`.
- **Choosing** (setup's step): keep the recorded port (or, for a copy set up before this, the one in `.mcp.json`)
  while it is free or held by this copy's own tool server and no other copy wrote it down; otherwise the first port
  of the range (8765 to 8799; 8765 first) that is free and no other copy wrote down. Setup says what it did.
- **Setup:** `-Check` has a row "the port" and is not ready when the port is missing, taken, or differs from
  `.mcp.json`; setup writes `.mcp.json` with the chosen port.
- **Every start reads it:** `./run start` and `run.cmd start` now run the checkout's own launch.py with the app's
  Python (`PROMETHEUS_APP` names the copy in `runtime\`), so the fix does not wait for a new zip; the step that copied
  the runtime's `.mcp.json` over the checkout's is gone (it could bring back an old 8765). launch.py, `app.py`,
  `tool.py` and `mcp.py` use `.prometheus-port` when given no port; `--port` (or `./run start <port>`) still wins.
- **Taken at start:** launch.py, `app.py` and the doors say which program holds the port and what to do, and stop.
  They never move. If the holder is this copy's own tool server, the window joins it.
- `make.py` ships `ports.py` in the next package. `start-prometheus.bat` keeps 8765, unchanged. Docs: `TESTING.md`,
  `CLAUDE.md`, `prometheus/TOOLS.md`, the package's `CLAUDE.md`; `mcp.example.json` no longer names 8765.
- Not changed: `prometheus/engine/`, `prometheus/native/` (`git diff --stat d843d57 -- prometheus/engine
  prometheus/native` is empty).

## The scenarios, as run

Setting for all: two fresh clones of `build/port` (commit 23bb159) at `%TEMP%\pport\c1` and `%TEMP%\pport\c2`
(`git clone --branch build/port <worktree> c1`), Git Bash, `PROMETHEUS_PORT_BOOK=%TEMP%\pport\book.json` (so the
owner's real book was never written), setup with `-NoProof` (its proof otherwise uses a spare port outside my
range). Holders: `hold.py`, eight lines of Python that bind and listen; one on **0.0.0.0:8787** (process 101400), the
case where binding cannot tell; later one on 127.0.0.1:8788 (process 83524). Each window this job started was stopped
with `taskkill /PID <pid> /F` using the pid in `runtime\...\sessions\running.json`; its tool server went with it
(checked: `ports.py who <port>` said free each time).

**1. A fresh clone's setup with 8787 held picks 8788 and writes it** (14.7 s, which includes joining and unpacking
the 120 MB zip):

    $ ./setup.sh -PortRange 8787-8789 -NoProof            (c1)
    Joining the 3 pieces of Prometheus beta v1.2 that came with this folder (120 MB). Nothing is downloaded.
    ...
    The port: This copy now uses port 8788. (written in .prometheus-port)
    Wrote .mcp.json: Claude Code opened in this folder gets the prometheus tools (port 8788).
    Ready. Prometheus beta v1.2 is set up in runtime\Prometheus beta v1.2.
    .prometheus-port: 8788     .mcp.json: "--port", "8788"     book: {"8788": "%TEMP%\pport\c1"}

**2. `./run start` uses it, and the tools reach the app** (window up in 4 s):

    $ ./run start none                                   (c1)
    Starting Prometheus on port 8788 ...
    Prometheus is open with nothing in it.
    Claude Code opened in this folder drives this window (the "prometheus" tools, port 8788).
    $ ./run tools        -> the 18 tools listed (set_step, open_file, switch_part, set_pull, ...)
    $ ./run decisions    -> "say": "No file is open. Call open_file with the path of a STEP file."  (the app's answer)
    The MCP door exactly as .mcp.json names it (runtime python, runtime mcp.py, --port 8788), fed three messages:
    initialize -> {'name': 'prometheus', 'version': '2'}; tools/list -> 18 tools;
    tools/call decisions -> No file is open. Call open_file with the path of a STEP file.
    $ ports.py who 8788  -> python.exe (process 95440), from the copy in %TEMP%\pport\c1\runtime\Prometheus beta v1.2
    $ taskkill /PID 91128 /F   then ports.py who 8788 -> free

**3. A restart keeps the port, and setup run again keeps it** (restart through `run.cmd` from PowerShell this time):

    PS> & %TEMP%\pport\c1\run.cmd start none
    Starting Prometheus on port 8788 ...                 (ready in 3 s; run.cmd decisions answered by the app)
    PS> Stop-Process -Id 56200                           (8788 listeners after: 0)
    $ ./setup.sh -Check -PortRange 8787-8789
    found    the tools connection: .mcp.json, port 8788
    found    the port: 8788 (.prometheus-port), free
    Ready.                                               (exit 0)
    $ ./setup.sh -PortRange 8787-8789 -NoProof    -> Ready, nothing to do; .prometheus-port still 8788

**4. Two clones get different ports, and run side by side.** First run of c2's setup: 8789 (that run had 8788
held as well, so it alone does not prove the book). Proof of the book: 8788 freed (listener 83524 stopped), c2's
`.prometheus-port` and `.mcp.json` deleted, setup again:

    $ ./setup.sh -PortRange 8787-8789 -NoProof            (c2; 8788 free but written down by c1)
    The port: This copy now uses port 8789. (written in .prometheus-port)
    book: {"8788": "%TEMP%\pport\c1", "8789": "%TEMP%\pport\c2"}
    $ ./run start none  (c1) -> Starting Prometheus on port 8788 ...
    $ ./run start none  (c2) -> Starting Prometheus on port 8789 ...
    $ ./run decisions in each -> the app's "No file is open." in both
    ports.py who 8788 -> python.exe 2380, copy in %TEMP%\pport\c1\runtime\...
    ports.py who 8789 -> python.exe 15544, copy in %TEMP%\pport\c2\runtime\...
    taskkill /PID 76876 /F (c1 window), taskkill /PID 76152 /F (c2 window); both ports free after

**5. The port taken at start: say who and what to do, and stop** (8788 held by my listener on 127.0.0.1):

    $ ./run start none                                    (c1)  exit 1
    Prometheus did not start. Port 8788 is held by another program: python.exe (process 83524). Stop that program,
    or run setup again in this folder (./setup.bat, or ./setup.sh in Git Bash) to give this copy another port.
    $ ./run decisions                                     exit 1, the same sentence (no request was sent to it)
    $ ./setup.sh -Check -PortRange 8787-8789              exit 1
    missing  the port: Port 8788 is held by another program: python.exe (process 83524). Stop that program, or run
    ./setup.sh again to give this copy another port.
    .prometheus-port and .mcp.json still 8788: nothing moved.

The same from this branch's own files: `app.py --port 8788` prints "Prometheus did not start: Port 8788 is held by
another program: python.exe (process 83524). ..." and exits 2 (before this job it would have died on the bind, or,
with a 0.0.0.0 holder, started beside it); `mcp.py --port 8788` answers `initialize` with error -32603 "The
Prometheus app did not answer: Port 8788 is held by another program: python.exe (process 83524). ..."; `tool.py
decisions --port 8787` names the 0.0.0.0 holder, python.exe (process 101400), exit 1.

**6. The tester's case: an older setup whose `.mcp.json` names a port another program now holds** (8787 stands in
for 8765): c1 with no `.prometheus-port` and `.mcp.json` set to 8787.

    $ ./setup.sh -Check -PortRange 8787-8789   -> missing  the port: not chosen yet (no .prometheus-port); setup chooses one
    $ ./setup.sh -PortRange 8787-8789 -NoProof
    The port: The port in .mcp.json cannot be kept: Port 8787 is held by another program: python.exe (process
    101400), so this copy takes another. This copy now uses port 8788. (written in .prometheus-port)
    Wrote .mcp.json: ... (port 8788).

(The wording is from commit 247354f; the same run with 23bb159 said the same in clumsier words.)

**7. The holder is this copy's own tool server: join it.** c1's runtime `app.py` started by me with no window on
8788 (`ports.py who 8788 --app <c1 runtime>` -> `ours`, process 92908); then `./run start none` -> "Starting
Prometheus on port 8788 ... Ready in 0 seconds"; `./run decisions` answered. Stopped: window 100388, then 92908.

**8. A copy with nothing written down chooses at its first start** (as a shared folder's first double-click will):
c2 with `.prometheus-port` and `.mcp.json` deleted, `PROMETHEUS_PORT_RANGE=8787-8789 ./run start none` ->
"This copy now uses port 8789. Starting Prometheus on port 8789 ...", `.prometheus-port` 8789, `.mcp.json` 8789,
`./run decisions` answered; stopped by pid 102132.

**9. The owner's copy keeps 8765.** In a copy with no `.prometheus-port` (this worktree): `tool.port_from([])` ->
8765 and `app.py`'s default -> 8765. `prometheus/native/start-prometheus.bat` still passes `--port 8765` (unchanged).
If the owner runs setup in his own copy while his app runs on 8765, the chooser keeps 8765 (his own tool server holds
it: case 7's rule); **not run**, because the main checkout is off limits.

## The self-check

- `python -B prometheus\tests\run.py quick --port 8789` on 23bb159: **31 of 32 in 180.8 s**. Passed include
  `doors-agree` and `doors-every-tool` (HTTP, tool.py and mcp.py agree; 18 tools). Failed: `engine-ways-deferred`
  ("box odd pull: ways() status is partial").
- That check alone, on this branch: fails (23.6 s). On the base commit d843d57 in a temporary clone: **fails the same
  way** (21.3 s). It calls the engine directly (`engine().build`, `engine().ways`) and no file this job changed. My
  reading: a time budget running out while five builders share this machine; not proved.
- The docs commit (247354f) changed only a sentence in `ports.py` after the self-check; the quick run was not
  repeated on it. Scenarios 6 and 8 ran with that wording.

## Not checked

- A real program on 8765 such as LogiPluginService: 8765 is the owner's; stand-ins were my Python listeners on 8787
  (0.0.0.0) and 8788 (127.0.0.1). A holder on IPv6 only (::1) was not tried; the table is read for IPv6 too.
- The real book in `%LOCALAPPDATA%\Prometheus\ports.json`: every run used `PROMETHEUS_PORT_BOOK` in `%TEMP%`, so as
  not to leave test folders in the owner's book.
- Setup's proof: every setup ran with `-NoProof`. The proof itself is unchanged (spare port from Windows).
- `./setup.bat` from PowerShell (only `./setup.sh`; both run `setup.ps1` the same way); `-FromSource` with the port
  step; Windows refusing a port with nobody on it ("reserved"); a folder copied together with its
  `.prometheus-port` (the book should make it choose again: not run).
- The shared folder (zip): its launch.py is the released one until a new package is made; `make.py` now ships
  `ports.py`, but no package was built. Inside a checkout, `runtime\<name>\Start Prometheus.bat` and the runtime's
  own launch.py still behave as in v1.2 (8765, then the next free port); the documented route is `./run start`.
- In a checkout, `.mcp.json` names the runtime's (released) `mcp.py`, which takes `--port` from `.mcp.json`, so it
  uses the right port; but if a foreign program takes that port later, the released `mcp.py` does not name it (this
  branch's `mcp.py` does, scenario 5).
- The Claude Code side: no Claude Code session was restarted on a clone; the MCP door was driven by hand (scenario 2).

## Commits on build/port

- 23bb159 A port of its own: setup chooses one per copy and every start uses it
- 247354f Where the port lives, in the docs; plainer setup notes
- (this report's final state: the commit after 247354f)

## Fixes after the check (job `port-fix`)

The check (`prometheus/reports/check-port.md`, commit 74ba055) found one regression and two weaknesses. This section
is kept current while they are fixed; until each item below says "proved", it is not.

Plan, in this order:

1. The regression: `./run start <port>` wrote the port into `.mcp.json` but not `.prometheus-port`, so `./run
   decisions` (which reads `.prometheus-port`) could not reach the window. One source of truth: decide which file
   every reader uses, and make `./run start <port>` agree with it.
2. The book: re-enter this copy at every start (and at setup's "ready" path) when no other copy holds that entry;
   when choosing, a port held by a live Prometheus of another copy is taken even if the book does not know it.
3. A `.prometheus-port` with a byte-order mark (UTF-8 or UTF-16) or surrounding whitespace still reads as its port.
4. The wording: no "run setup again" advice for a port given on the command line; a checkout's own ready-built app
   is not called "another copy"; `tool.ensure_app` no longer names this very copy as "another copy" when its app is
   slow to answer.
5. Rerun the failing scenario and the ones these changes touch, and `run.py quick --port 8789`.
