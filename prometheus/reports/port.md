# Job `port`: a port of its own (build round 3, pick 5)

Branch `build/port`, cut from `draft` (d843d57). Tester comment C-001: on the tester's PC port 8765 belongs to
Logitech's plugin service, so the agent's tools talked to Logitech's server until the window started.

**Status: the brief's scenarios all ran and held, on this PC, on 18 December, once each** (the restart twice). The
self-check is 31 of 32; the one failure (`engine-ways-deferred`) fails the same way on the base commit d843d57 and
calls only the engine, which this job did not touch. What was not run is listed at the end.

**After the check (job `port-fix`):** the checker's one regression (`./run start <port>` left the command-line door
on the old port) and two weaknesses (the book forgetting a moved copy or everything when lost; a port file with a
byte-order mark) are fixed and rerun, with the wording it named. See "Fixes after the check" at the end.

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

The check (`prometheus/reports/check-port.md`, commit 74ba055) found one regression and two weaknesses, plus
wording. All are fixed in commit ed076a7; this section is the proof. Every run below was made on 18 December on this
PC, once each unless it says otherwise, on ports 8787 to 8789 only, with `PROMETHEUS_PORT_BOOK` set to a scratch file
and `PROMETHEUS_PORT_RANGE=8787-8789`. `%LOCALAPPDATA%\Prometheus\ports.json` did not exist before and did not exist
after. The copies: two fresh clones of `build/port` at ed076a7, `<scratch>\pfix\c1` and `c2` (`<scratch>` is a folder
under `%TEMP%`), each set up with `./setup.sh -NoProof` (14 s each, unpacking included): c1 took 8787, c2 8788. Each
window was stopped with `taskkill /PID <pid> /T /F`, the pid from `runtime\...\sessions\running.json`, and
`ports.py who <port>` said free after each.

### 1. One source of truth: `.prometheus-port`. `./run start <port>` makes that port this copy's own

**What I chose.** `.prometheus-port` is the copy's port. Every reader takes it from there, through one function
(`ports.recorded`): launch.py, `app.py`, `tool.py`, `mcp.py` and setup's check. `.mcp.json` is written from it and is
read for the port only by `tool.py`, and only when `.prometheus-port` is missing (a copy set up before this job).
`./run start <port>` (and `Start Prometheus.bat <port>` in a shared folder, which runs the same launch.py) now makes
that port this copy's own. It writes `.prometheus-port`, the book and `.mcp.json` together, before the window starts,
and says so, with "restart Claude Code". It refuses, changing nothing, when another copy wrote the port down or
another program holds it, and says what to do.

**Why not the other two ways the checker offered.**
- Leaving `.mcp.json` alone (the port for this run only) leaves both doors on the file's port while the window is on
  another: the same break the other way round.
- Making the door read the running window's port adds a third place a port lives.
- Refusing every port but the copy's own leaves `[port]` in `./run start [port]` with no use, while the brief says a
  port given on the command line still wins.
- On `draft`, `./run start <port>` also moved `.mcp.json` for good; now `.prometheus-port` moves with it.

**The checker's failing case, rerun** (c2, its port 8788; 8789 free and no copy's):

    $ ./run start 8789 none
    This copy now uses port 8789 (it was 8788): written in .prometheus-port and .mcp.json. If Claude Code is open in
    this folder, restart it so its tools use port 8789.
    Starting Prometheus on port 8789 ...
    Prometheus is open with nothing in it.
    Ready in 4 seconds. ...                                                               exit 0
    .prometheus-port 8789, .mcp.json 8789; book {8787: c1, 8789: c2} (c2's 8788 entry is gone)
    $ ./run decisions
    { "say": "No file is open. Call open_file with the path of a STEP file.", ...         (the app's answer)
    $ ./setup.sh -Check
    found    the tools connection: .mcp.json, port 8789
    found    the port: 8789 (.prometheus-port), in use by this copy's own tool server
    Ready.

Before the fix the same `./run decisions` said "Prometheus is not running on port 8789" (check-port.md, case C).

**Another copy's port** (8787 is c1's), first with c2's window open on 8789, then closed:

    $ ./run start 8787 none
    This folder's window is already open on port 8789, not 8787; it stays there until it is closed.
    Prometheus is already running on port 8789. Nothing in it was changed.                exit 0, files unchanged
    $ taskkill /PID 95328 /T /F                                                           (8789 free after)
    $ ./run start 8787 none
    Prometheus did not start. Port 8787 is written down by another copy, in <scratch>\pfix\c1; two copies on one
    port would answer each other's tools. Give a port no other copy uses, or start without a port to use this
    copy's own, 8789.                                                                     exit 1
    both copies' files and the book unchanged
    $ ./run decisions
    Prometheus is not running on port 8789. Start the window first: ./run start           exit 1 (true: none runs)

The port file changed while the window runs (c1m, window open on 8787, run while the self-check held 8789).
Before, the start wrote the window's port into `.mcp.json` and left the file as it was.

    $ printf '8788\n' > .prometheus-port                                                  (a hand edit)
    $ ./run start none
    This folder's window is open on port 8787, but this copy's port is 8788 (.prometheus-port), so the tools cannot
    reach it. Close the window, then start again.                                         exit 1, .mcp.json still 8787
    $ rm .prometheus-port
    $ ./run start none
    Prometheus is already running on port 8787. Nothing in it was changed. ...            exit 0
    .prometheus-port 8787 again (written back), .mcp.json 8787, book {8787: c1m}; ./run decisions answered
    $ taskkill /PID 114196 /T /F                                                          (8787 free after)

### 2. The wording

A port given on the command line or in `PROMETHEUS_PORT` now gets advice to leave it out, not "run setup again". 8788
was held by my listener (python.exe 112100); c2's own port was 8789; c2's checkout:

    $ ./run start 8788 none
    Prometheus did not start. Port 8788 is held by another program: python.exe (process 112100). Stop that program,
    or start without a port to use this copy's own, 8789.                                 exit 1
    $ runtime python prometheus/tool.py decisions --port 8788
    Port 8788 is held by another program: python.exe (process 112100). Stop that program, or leave out --port to use
    this copy's own port, 8789.                                                           exit 1
    $ PROMETHEUS_PORT=8788 runtime python prometheus/tool.py decisions
    ... Stop that program, or unset PROMETHEUS_PORT to use this copy's own port, 8789.    exit 1
    $ .venv python prometheus/app.py --port 8788 --home <scratch>\home
    Prometheus did not start: ... Stop that program, or leave out --port to use this copy's own port, 8789.  exit 2
    .prometheus-port and .mcp.json still 8789 after all four

The copy's own port held (8789, my listener 115836) still gets "run setup again", which is right there:

    $ ./run start none      and      $ ./run decisions                                    exit 1 each
    ... Port 8789 is held by another program: python.exe (process 115836). Stop that program, or run setup again in
    this folder (./setup.bat, or ./setup.sh in Git Bash) to give this copy another port.

`.mcp.json` passes `--port` to `mcp.py` too. When that port is the copy's own, the door's advice stays "run setup
again" (read in the code, not run).

A checkout's own ready-built app is no longer "another copy". c2's window was open on 8789; c2's checkout
`prometheus\app.py` was run by hand with no `--port`:

    $ .venv python prometheus/app.py --home <scratch>\home
    Prometheus did not start: Port 8789 is held by this folder's own Prometheus, run from
    <scratch>\pfix\c2\runtime\Prometheus beta v1.2: python.exe (process 102112). It is running already: use it
    (./run start joins it), or close its window first.                                    exit 2

Before, this said "held by another copy of Prometheus ... from the copy in ...\c2\runtime\..." (check-port.md, 3).

**`tool.ensure_app` and a slow app of this same folder** (check-port.md, 4: read in the code there, reproduced here).
- The stand-in: a folder `slow-old` or `slow-new` holding `prometheus\tool.py` and `ports.py` (from 74ba055, or from
  this fix) and a stand-in `prometheus\app.py`. That stand-in listens on 8788 at once but answers only after a
  delay, like a busy or starting app.
- `PROMETHEUS_APP` was unset, as outside `./run`.
- Each stand-in was stopped by its process id; 8788 was free after each.

The server tracebacks printed during the runs are the stand-in writing to requests the door had already given up on.

    old, answers after 6 s:  $ python slow-old/prometheus/tool.py decisions --port 8788
    Port 8788 is held by another copy of Prometheus: python.exe (process 90904), from the copy in <scratch>/pfix/
    slow-old. Close that copy's window, or run setup again ...                            exit 1 after 2 s
    new, answers after 6 s:  $ python slow-new/prometheus/tool.py decisions --port 8788
    { "say": "The stand-in app answered." }                                               exit 0 after 6 s
    new, answers after 60 s: $ python slow-new/prometheus/tool.py decisions --port 8788
    This folder's Prometheus holds port 8788 (python.exe, process 83920) but did not answer within 20 seconds. Try
    again in a minute; if it still does not answer, close its window and run ./run start.  exit 1 after 24 s

Before, inside `./run` (`PROMETHEUS_NO_START` set), this copy's own slow app was also met with "Prometheus is not
running on port N". It now gets the same wait (read in the code, not run).

### 3. The book heals

- Every start re-enters this copy in the book under its port, unless another copy holds that entry. That covers
  launch.py: `./run start`, and the shared folder's start files once a new package is made.
- Setup's "ready, nothing to do" path does the same, through a new `ports.py enlist`. `-Check` still changes nothing.
- The book is written only when something changes.
- A port held by a live Prometheus of another copy was already taken when choosing, whatever the book says: `state`
  calls it `copy`, and `choose` takes only `free` or `ours`. Shown below, unchanged.

Offline, against the old `ports.py` (74ba055) and the new one (`<scratch>\pfix\offline.py`, throwaway folders and a
scratch book):

    old: A (8787) moved to A-moved; new copy B chooses -> 8787 (A-moved has 8787 too)
         book lost; new copy C chooses -> 8787 (A-moved, B and C all 8787)
    new: A-moved started once; book {8787: A-moved}; new copy B chooses -> 8788
         book lost; A-moved and B started once; book {8787: A-moved, 8788: B}; new copy C chooses -> 8789
    both: a stand-in tool server run from copy X's prometheus\app.py on 8787, the book empty:
         state of 8787 for copy D -> copy; D chooses -> 8788

(My first offline run of the old code said "free" for that live stand-in: the stand-in was not yet listening when
the script's 5-second wait ended. With a 10-second wait the old code said `copy` in three runs out of three.)

With the clones, in order:

    $ mv c1 c1m                                         book {8789: c2}            (c1 dropped: its folder is gone)
    $ c1m runtime python .../prometheus/app.py --port 8787 --home <scratch>\home7    ports.py who 8787 -> ours, 114024
    $ ./run start none            (c1m)                 "Starting Prometheus on port 8787 ... Ready in 0 seconds"
                                                        book {8787: c1m, 8789: c2}; .mcp.json names c1m's mcp.py
                                                        ./run decisions answered; 114024 the only listener (joined)
    $ taskkill /PID 101484 /T /F; taskkill /PID 114024 /T /F                          8787 free after
    $ rm book.json                                      book {}                    (the book is lost)
    $ ./setup.sh -NoProof         (c1m)                 "Ready ... nothing to do."   book {8787: c1m}
    $ ./run start none            (c2)                  window on 8789               book {8787: c1m, 8789: c2}
    $ ports.py choose --root c3   (a new, empty copy)   {"ok": true, "port": 8788, "say": "This copy now uses port 8788."}
    $ rm book.json                (c2's window still open on 8789)
    $ ports.py choose --root c4 --range 8789-8789
    {"ok": false, ... "No port from 8789 to 8789 is free and unclaimed by another copy. ..."}   exit 1
    $ ports.py who 8789 --root c4 --app c4
    copy | Port 8789 is held by another copy of Prometheus: python.exe (process 109764), from the copy in
    <scratch>\pfix\c2\runtime\Prometheus beta v1.2. ...

That `./run start none` in c2 printed a Python "Invalid argument" traceback after its first line. My `| head -1`
had closed the pipe. The window was up, `.mcp.json` written and the book updated before that line; it is not a fault
of the start.

What the healing cannot do: a copy that has not started since its folder moved, or since the book was lost, is
unknown until it starts. A new copy set up in between can take its port. That copy's next start then sees the
other's claim and chooses again (as before), and its Claude Code needs a restart.

### 4. A port file with a byte-order mark or spaces

`ports.recorded` now reads the file as UTF-8 with or without a mark, or as UTF-16 with its mark. Spaces and line ends
around the number are fine. The book and `.mcp.json` are read the same way.

Offline (`offline.py`, old and new `ports.py`):

    file bytes                     old       new
    b'8788\n'                      8788      8788
    b'  8788 \r\n'                 8788      8788
    UTF-8 mark + '8788\r\n'        None      8788
    UTF-16 mark + '8788\r\n'       None      8788
    choose on the UTF-8-marked 8788:  old -> 8787 (replaced it)   new -> 8788 (kept)

With c2 (its port 8789, its window closed):

    PS> '8789' > .prometheus-port            (Windows PowerShell 5.1: b'\xff\xfe8\x007\x008\x009\x00\r\x00\n\x00')
    $ ./run start none
    Starting Prometheus on port 8789 ... Ready in 4 seconds.                              (no new port chosen)
    $ ./run decisions -> "No file is open. ..." (the app's answer); book still {8787: c1, 8789: c2}
    PS> Set-Content .prometheus-port ' 8789 ' -Encoding UTF8        (b'\xef\xbb\xbf 8789 \r\n')
    $ ./setup.sh -Check  -> found the port: 8789 (.prometheus-port), free / Ready.
    $ ./setup.sh -NoProof -> "Ready ... nothing to do."; the file's bytes unchanged

### Self-check after the fixes

- `python -B prometheus\tests\run.py quick --port 8789` on ed076a7, with the scratch book. Before it started, no
  window or listener of mine was running and 8787 to 8789 were free. Result: **31 of 32 in 196.7 s.**
- The doors passed: `doors-agree` (HTTP, `tool.py` and `mcp.py` agree, 18 tools), `doors-every-tool` and
  `doors-refusal-has-do`.
- The one failure is `engine-ways-deferred`, "box odd pull: ways() status is partial" (22.3 s). The builder and the
  checker both saw it fail the same way on the base commit d843d57. It calls only the engine, and `git diff --stat
  74ba055..ed076a7 -- prometheus/engine prometheus/native` is empty. Why it fails was not looked into.
- After the self-check, 8787 to 8789 were free, and `%LOCALAPPDATA%\Prometheus\ports.json` still did not exist.

### Not checked in this fix

- Claude Code itself restarted after `./run start <port>`. `.mcp.json`'s port was checked; the MCP door was not
  driven by hand this time.
- A new package (`make.py` was not rerun). launch.py ran only through `./run start` in the clones; the shared
  folder's start files call the same file.
- `setup.bat` from PowerShell; the `-FromSource` path; setup's proof (every setup ran with `-NoProof`).
- A book or `.mcp.json` written as UTF-16 (read by the same function as the port file; not run).
- Two starts or setups at the same moment: the book still has no lock.
- A Prometheus run by another Windows account, whose command line this account may not read. It is then known only
  by answering `/tools`; not run.
- The owner's own copy. It has no `.prometheus-port`. If he runs `./run start` there while his window from
  `start-prometheus.bat` is open, the start now writes that window's port (8765) into `.prometheus-port` and into his
  real book, as for a deleted file above. This keeps 8765 his, and other copies then avoid it. Not run: the main
  checkout is off limits. `start-prometheus.bat` itself is unchanged.
- The checker's other cases (A, B, D to G) were not rerun. Their code paths changed only by the `enlist` call at
  start and the words above.

### Commits of the fix

- d5762c5 Report for job port-fix: the plan for the three findings of the check
- ed076a7 Port fixes after the check: one source of truth, the book heals, a marked port file reads
- (this report's final state: the commit after ed076a7)
