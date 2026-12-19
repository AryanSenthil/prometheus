# Round 4 tester `life`: the window's life (resize, DPI, off-screen, focus loss)

Branch `build/t-life`, cut from `build/next` at 6cadee6. Port 8815 used. Machine: Windows 11, NVIDIA, one
3840 x 2160 screen at 150%, shared with about a dozen other agents (all times are loaded times).

Status: **stopped early, on the coordinator's word (token budget)**. Two cases were written and run (resize, focus);
one defect was found and fixed. The long run, the shutdown paths, the options, two windows on one port and closing
during an exact build were **not tested**: what I found in them by reading only is under "Read, not tested". The
final `run.py quick` was skipped on the coordinator's word (the integrator runs it).

## Read

Every line of the area, plus what it calls for these cases:

| file | lines | what it does |
|---|---|---|
| `prometheus/native/src/main.cpp` | 240 (251 after the fix) | `wWinMain`, window class and size, the message loop, mouse/key routing, sizing-loop frames, `WM_DPICHANGED` |
| `app.cpp` / `app.h` | 490 / 91 | `App`: results, bridge jobs, frames, picture and shot capture, glide, the test flags and `--quit`/`--timeout` |
| `viewer.cpp` / `viewer.h` | 429 / 89 | OpenCASCADE view, mouse to view controller, 3D mouse, resize, camera moves |
| `capture.cpp` / `capture.h` | 68 / 10 | back buffer read, PNG for `--shot`, JPEG data URL (at most 1100 px wide) for `picture` |
| `options.cpp` / `options.h` | 94 / 26 | command line, log file, UTF-8 helpers |
| `state.h`, `common.h`, `module.h` | 141, 36, 58 | shared state, basics, the module interface |

Also read for the cases: `bridge.cpp`, `helper.cpp` (probe, start, job object), `calls.cpp` (`picture`, `state`),
`overlay.cpp` (scale set once), `modules/panels.cpp` setup (scale read once), `modules/section.cpp` (handle drag),
OpenCASCADE 8.0.1 `AIS_ViewController.cxx` (from the vcpkg source archive) and Dear ImGui 1.93.1's
`imgui_impl_win32.cpp` (it releases the mouse capture on every button-up, before the view sees the up).

## Failure modes listed

1. Tiny sizes (1x1, 100x80): pictures hang or come back wrong. **Tested** (resize): Windows' smallest inside here is
   176 x 1; picture back in 0.02 s at 176 x 1.
2. Larger than the screen (asked 6000 x 4000; Windows gave 6000 x 2130). **Tested**: picture 1100 x 391, 0.0% dark.
3. A storm of 40 sizes (1 to 5099 wide, 1 to 3099 high, 0 to 100 ms apart, seed 7). **Tested**: picture after it 0.9%
   dark in the middle.
4. Maximize, restore, minimize, the first picture right after restore, minimized straight to maximized. **Tested**:
   all came back; minimized refused at once with the reason.
5. Held border (Windows' own sizing loop). Not in this test: covered by `resize_check.py` (round 3); not rerun here.
6. Full screen: **not a defect**, the window has no full-screen mode (no F11, no popup style); maximize is the nearest
   and is tested.
7. Partly off-screen at negative x, at negative y, fully off-screen (-6000, -6000), and back. **Tested**: pictures
   full size, 0.1% dark in the middle third.
8. DPI change (`WM_DPICHANGED`). **Tested as far as one screen allows**: the message as Windows sends it (96 dpi,
   rectangle two thirds the size, then back). The window takes the new size, the picture is right (846 x 461, 0.7%
   dark). The panels' scale and the 3D view's resolution do not follow: see "For the owner".
9. Focus loss mid-drag (Alt+Tab, a window popping up): **defect, fixed** (below). Tested (focus).
10. A click and a drag still work after the fix. **Tested** (focus): click count 0 to 1; a drag turns 0.496 rad and
    stops when let go.
11. The section handle held when focus is lost: same pattern in `modules/section.cpp` (its `drag_` ends only on a
    MouseUp). **Read, not tested, not fixed** (another area).
12. Long run, `--spin` and idle (frame time, private memory, GDI and USER objects, handles). **Not tested** (stopped).
    `Window.counters()` in the test reads them (GetGuiResources, GetProcessHandleCount, PrivateUsage) but no case
    uses it yet.
13. Shutdown paths: WM_CLOSE (**tested** at the end of every case run: exit 0, no crash line in the log, 7 of 7
    windows);
    `--quit`, `--timeout` while a result loads or a picture is pending, closing during an exact build: **not tested**.
14. Options (unknown flags, missing values, bad `--size`, unknown `--test` keys, port in use or out of range):
    **not tested**; read only, see below.
15. The exe started twice on one port: **not tested**.

### Read, not tested (each is a lead for whoever goes on)

- `main.cpp` `WM_TIMER` (sizing timer): `app->tick()` can reach `automation()`, which may `DestroyWindow` on
  `--timeout`; the next line then calls `app->frame()` with no `IsWindow` check. Only when `--timeout` fires while a
  border is held (automated runs only).
- `main.cpp` `refuse()`: an unknown flag placed before `--report` stops the parse before `--report` is read, so no
  report is written; with no console and no stderr (a script started without a console) the words go to a message
  box, which waits for a hand.
- `--shot` while the window is minimized: frames are not drawn while iconic, so the shot never comes; with `--quit`
  the window waits for `--timeout` (forever without it).
- A picture pending when the window closes is never answered; the tool server then says "The window did not answer
  within 20 s" (its own wait).
- `--size` has no upper bound (`--size 100000x100000` is accepted; Windows clamps the window); `--size 1920x1080junk`
  is accepted. Unknown `--test` keys are stored and ignored (a typo does nothing, silently). Lenient, test-only.
- Two windows on one port: the second joins the first's tool server; closing the first ends that server (the job
  object), as `README.md` says. Two started at the same instant may both start a server; `app.py` checks the port
  before binding, so the second should stop with its words in `helper-<port>.log`. Not run.

## Tests written

`prometheus/native/tests/life_window.py` (window test, not in `run.py`):
`python -B prometheus\native\tests\life_window.py --port 8815 --out <folder> [--only resize,focus]`. A stand-in
tool server (HTTP/1.1, as `app.py`; jobs handed to the window on demand, answers collected), a synthetic block with
a cavity, a core and a caught lump written as a session in the out folder, the window driven with Win32 calls,
facts from the bridge's answers, the window's log lines by process id, and System.Drawing for the dark share.

- `resize` (53 facts, about 25 to 42 s): every picture back within 5 s and the size of the window's inside (scaled to
  1100 wide above that); not dark in the middle third (under 20%) wherever the inside is at least 60 x 60; the
  minimized picture refused at once with a reason; the window still running; exit 0; no crash in its log.
- `focus` (9 facts, about 9 s): a drag turns; buttonless moves after a let-go turn nothing; after focus loss mid-drag
  buttonless moves turn nothing; a click still picks; a later drag turns and stops; exit 0; no crash line.

Runs: `resize` 2 runs, 53/53 each (one before the fix, with the HTTP/1.0 stand-in noted below; one after). `focus` 2 runs before the fix, 8/9 each (the
defect); 3 runs after, 9/9 each. Last whole run on the fixed build: both cases, exit 0, and no Prometheus.exe left on
port 8815 afterwards (counted with Win32_Process).

Note for anyone writing a stand-in: with `BaseHTTPRequestHandler`'s default HTTP/1.0, every answer the window posts
takes 1.0 s more (the window's client waits for "100 Continue"). `app.py` speaks HTTP/1.1, so this is not an app
defect; the first `resize` run above was made that way (pictures 1.0 s; all facts still held).

## Defects found

### 1. A drag cut off by focus loss kept turning the view (fixed, a73fc75)

- Reproduction: `python -B prometheus\native\tests\life_window.py --port 8815 --out <folder> --only focus`. The window
  gets a left press and moves (a drag), then what Windows sends when Alt+Tab takes the keyboard (`WM_NCACTIVATE`,
  `WM_ACTIVATE` inactive, `WM_ACTIVATEAPP`, `WM_KILLFOCUS`) and no button-up (it goes to the other window), then
  mouse moves with no button held.
- What a person sees: after coming back to the window, the model turns as the mouse moves over it with no button
  held, until the next click.
- Cause: `viewer.cpp` `Viewer::message` passes moves to OpenCASCADE's `AIS_ViewController::UpdateMousePosition`,
  which keeps the active gesture whatever the buttons say; only a button message ends it, and none came.
  `Viewer::dragging` also stayed true, so moves over a panel went to the view.
- Fix (`main.cpp` only; `viewer.cpp` untouched, job `globe` is in it): on `WM_KILLFOCUS` or `WM_CANCELMODE` while
  dragging, `ResetViewInput()` (ends the gesture without counting a click), `dragging = false`, the capture let go.
  Not on `WM_CAPTURECHANGED`: ImGui releases the capture on every normal button-up before the view sees it, so that
  would have eaten every click.
- Before: 8/9, "yaw -1.8120 to -0.8820" on buttonless moves (2 of 2 runs). After: 9/9, "yaw -1.8120 to -1.8120"
  (3 of 3 runs); clicks and drags still work.
- Limit: simulated with the messages Windows sends; a real hand doing Alt+Tab mid-drag was not tried.

## For the owner

- **The window does not follow a change of screen scaling** (`WM_DPICHANGED`, a second screen at another scaling).
  The size follows; the panels' scale (`overlay.cpp` and `panels.cpp` read it once at start), the 3D view's
  resolution and the pick tolerance (`viewer.cpp` `init`) and the mouse's turn speed per pixel do not. Read from the
  code, not seen: moved from this 150% screen to a 100% one, the panels and their text would stay 1.5 times their
  size in a window two thirds as big, and the panels would switch to their narrow layout; moved the other way, they
  would be two thirds size. Nothing goes black or wrong in the model (tested: the picture after the message is right).
  Following the scale needs `overlay.cpp`, `panels.cpp` (job `globe` is in it) and `viewer.cpp`; it is a visible
  change, so it is yours to ask for. Reproduce on this machine: `--size 846x461` (what the window becomes) against
  the same with `PROMETHEUS_UI_SCALE=1.0` (what a 100% screen should show).
- The section handle has the same focus-loss pattern (failure mode 11): not fixed, another area.

## Could not be tested

- A second screen and a real scaling change: one screen here; `WM_DPICHANGED` was sent by hand, so
  `GetDpiForWindow` never changed.
- A real hand: Alt+Tab with a real held button, a real border drag (the round-3 check uses the keyboard).
- Not reached for lack of budget: failure modes 12 to 15 and the "Read, not tested" list.

## Final runs

- `python -B prometheus\native\tests\life_window.py --port 8815 --out <scratch>` on the fixed build (a73fc75):
  `resize` 53/53 in 25 s, `focus` 9/9 in 8 s, exit 0. One run of the pair, loaded machine.
- Build: `native-build.sh` on this worktree, exit 0 after 16 s.
- `python -B prometheus\tests\run.py quick --port 8816`: **not run** (the coordinator's word; the integrator runs it).
  The only app change is `main.cpp`'s focus messages; no Python changed.
