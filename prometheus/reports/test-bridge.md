# Round 4 tester `bridge`: the window's link to the tool server

Build round 4, 18 December 2026. Branch `build/t-bridge`, cut from `build/next` at 6cadee6. Ports 8819 to 8822 only.
**Status: stopped early on the coordinator's word (token budget).** Three defects found and reproduced; **none
fixed**. One window test was written; parts of it ran (below). The Python checks (`checks_r4_bridge.py`) and the
`run.py` wiring were **not written**. The final `run.py quick` was **not run** (the coordinator said to skip it).

## Read

| file | lines | what it does |
|---|---|---|
| `prometheus/native/src/bridge.cpp` / `bridge.h` | 180 / 66 | three threads: the wait at `/bridge/next` (then fetches each new result), the sender of posts, the learner of a session's STEP file |
| `prometheus/native/src/helper.cpp` / `helper.h` | 168 / 31 | probe `/tools`; join a Prometheus server, refuse a foreign one, or start `python -B prometheus\app.py --port N [--home H]` hidden in a kill-on-close job object; wait up to 60 s for it |
| `prometheus/native/src/calls.cpp` | 199 | the bridge calls the window answers: `state`, `view`, `clicked`, `picture`, `say` |
| `prometheus/native/src/app.cpp` (parts), `main.cpp` (parts), `result.cpp` `fetchResult` | | shutdown order (the Bridge is kept, `release()`; the Helper is freed in `~App`), status words, the result fetch |
| `prometheus/app.py` `Bridge` (lines 424 to 506), the handler (2895 to 3027), `main` | | the long wait (20 s), the "shown" gate, one page at a time, calls with a 3 s "ask once more" |

## Failure modes listed

1. **A `/bridge/next` answer of JSON of the wrong shape** (`[]`, `null`, `{"version": 5}`, a job whose `n` or `call`
   has the wrong type): **tested, a defect (D1)**, `bridge_window.py` cases `malformed-array`, `-null`,
   `-number-version`, `-bad-job`.
2. **A `/bridge/next` answer with status 200 that is not JSON, or has no version** (HTML, empty, non-UTF-8, `{}`):
   **tested, a defect (D2)**, case `malformed-spin`.
3. HTTP 500 and truncated answers: **tested, holds** (case `malformed-errors`: 5 requests in 6 s, then recovered).
4. A 30 MB `/bridge/next` answer (valid, and garbage) and a 30 MB `mold.json`: **tested, holds** (case `huge`).
5. A server that answers: join, show, answer two calls, leave the server running: **tested, holds** (case `join`).
6. **Two windows on one port with a file open: tool calls that need the window time out** after a page change:
   **a defect (D3)**, shown in-process on the app's `Bridge` class (below); the window-level case `two-windows` is
   written and **not run**.
7. Slow server (0.5, 5, 25 s), restart mid-session, restart with no file open, port held by another program (404,
   foreign JSON, silent), the window closing with a call in flight (`fast-close`), and every case where the window
   starts the server (no Python, missing `--python`, server fails, slow start with `--home` holding spaces and
   non-ASCII and a grandchild, never answers, closing while it starts, killed, replaced by another server, a started
   server sending `[]`): **cases written in `bridge_window.py`, not run** (stopped first).
8. Not reached: the Helper freed in `~App` while `ensure()` may still run on the waiting thread (a read of the code:
   the same kind of use-after-free as the round 3 `pollLoop` crash, during "the window closing while it starts"); a
   Prometheus server too busy to answer `/tools` within 2.5 s is called "not the Prometheus tool server"
   (`helper.cpp` `probe`, a read only); two windows started together on a free port both start a server, and the
   second may say "stopped while starting" while the first one's server answers (a read only).

## Tests written

`prometheus/native/tests/bridge_window.py` (window test, not in `run.py`):
`python -B prometheus\native\tests\bridge_window.py --port 8819 --out <folder> [--only a,b]`. A stand-in for the tool
server runs as its own process (the same file with `--serve`), with bad behaviours switched on per case, and logs
every request and post. For the window-starts-the-server cases the exe is copied into a fake repository folder in
the temporary folder (name with a space and `ü`) whose `prometheus\app.py` is the stand-in. Every process is stopped
by its id (Popen objects only), and each case ends by checking that nothing listens on the port.

Runs made on the unfixed window (build of 6cadee6), port 8819, loaded machine, once each:

| case | result | time |
|---|---|---|
| join | PASS 9/9 | 3.1 s |
| malformed-spin (6 s of text, empty, non-UTF-8, `{}`) | **FAIL**: 468 requests in 6 s (limit 60); recovered after | 9.0 s |
| malformed-errors (6 s of 500, truncated) | PASS 9/9: 5 requests in 6 s | 10.2 s |
| malformed-array, -null, -number-version, -bad-job | **FAIL**: each window ended with exit 0xC0000409 (3221226505), no report | 1.7 s each |
| huge | PASS 7/7 | 3.5 s |

An earlier version of the spin case mixed 500 and truncated answers into the cycle and passed (24 requests in 6 s):
a failure's wait hid the spin, so the cases were split. The other cases listed in 7 above were not run.

## Defects found (none fixed)

**D1. One `/bridge/next` answer of the wrong JSON shape ends the window.** Reproduction:
`python -B prometheus\native\tests\bridge_window.py --port 8819 --out <folder> --only malformed-array` (also `-null`,
`-number-version`, `-bad-job`): the window exits 0xC0000409 at the first such answer and writes no report. Cause:
`bridge.cpp` lines 94 and 116 to 117: `msg.value("version", std::string())` throws on a non-object `msg` or a
non-string version, and `j.value("n", 0LL)` / `j.value("call", ...)` on wrong types; nothing catches it on the
waiting thread, so `std::terminate`. The real app always sends the right shape; a program that takes the port after
the app died (the window does not probe again) can send anything. Smallest fix: treat a reply that is not an object
with a string `version` as a failure (as the browser window's `.catch` does), and read `n`/`call` only when their
types are right. Test before: 4 of 4 cases fail (above). After: not done.

**D2. A 200 answer that is not the bridge's JSON makes the window ask again at once, hundreds of times a second.**
Reproduction: `--only malformed-spin`: 468 requests in 6 s against about 5 for failures. Cause: `bridge.cpp` line 93,
`catch (...) { continue; }` with no wait, and `failures = 0` (line 90) before the body is read; `{}` reads as version
`""`, equal to the starting `have`, so it loops the same way. The browser window (`window/app.js` `bridge()`) counts
a bad body as a failure and waits 0.5 s more each time. Fix: the same lines as D1 (count it as a failure, reset
`failures` only after a good message). Test before: fails (468 > 60). After: not done.

**D3. Two windows on one port with a file open: after one window asks again, no window gets calls.** Reproduction
(in-process, the app's own `Bridge`, about 5 s): window A takes version v and says shown; window B does the same;
A's 20 s wait ends and it asks again with `have=v`; `Bridge.call('state', wait=5)` then refuses "The window did not
answer within 5 s." Cause: `app.py` `Bridge.next` line 444, `self.visible = None` on every page change; a window
that already has the version never says "shown" again, so `ready()` stays false for it, and the other page is no
longer the current one. With two live windows (two native windows, or the native window and a browser tab on the
app) `view`, `clicked` and `picture` time out until the next build is published. `CLAUDE.md` says only one window
may be on the app, so this needs the owner's word on whether it counts; the smallest fix would reset `visible` only
when the new page does not have the current version (`if have != str(self.version)`). The script used was a scratch
file; the case `two-windows` in `bridge_window.py` is the window-level test (written, not run).

The round 3 `pollLoop` use-after-free (`quick-window.md`): the difference test (`fast-close` on a build without the
fix against one with it) was **not run**.

## For the owner

- D3: is a second live window (a browser tab on the app beside the native window) something to support? If yes,
  the fix above is small and in `app.py`.
- After the server restarts with no file open, the window keeps showing the old result (`fetchResult` answers
  "No file is open yet." and nothing is cleared); the browser window does the same. Read only, not run here.

## Could not be tested

A crash through Windows Error Reporting with a dialog (the job object holds the server until the crashed process
ends): not tried. Everything in "Failure modes" 7 and 8: stopped before running.

## Final runs

None: the coordinator asked to stop and to skip `run.py quick`. Only the window test runs in the table above were
made. Every process those runs started was stopped by its id; each case checked port 8819 free at its end.
