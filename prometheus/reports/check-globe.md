# Check of job globe (build round 4, 18 December 2026)

The independent checker of `build/globe` at 04c4e77 (the builder finished). About 30 minutes. I tried to break the
builder's claims and tried what its report says it did not; I did not redo its work. Ports 8863 to 8866. Machine
loaded (about a dozen agents). **No defect found; no fix made.**

The window was the worktree's own `prometheus\native\build\Prometheus.exe`; `native-build.sh` on this worktree said
"ninja: no work to do", so the exe is the tip's sources.

## The builder's claims

| claim | held? | command and result |
|---|---|---|
| the corner turns the view on a left drag, at the window's own rate, up stays up, touches nothing in the view; a click on an axis end still looks along it; a drag that ends on an end does not look | **held** | `python -B prometheus\native\tests\globe_window.py --port 8863 --out <scratch>\rerun1`: PASS main 49/49, space 10/10, exit 0 |
| the faint globe sits on the current part's middle after a middle, right and Shift+left pan, a wheel zoom, a corner turn and a 3D mouse slide (within 3 px) | **held** | same run: every globe fact 0.0 px off |
| C opens nothing (H after it still homes); no `comment` in the report or in the `state` answer | **held** | same run |
| the `comment` tool and `./run feedback` stay | **held** | `python -B prometheus\tests\run.py quick --port 8864 --only comment-saved,window-ids,window-files,window-scripts`: 4/4 passed in 9.6 s (`comment-saved`: C-001 with no window, C-002 and its .jpg with one, refusals, 5,000 characters refused) |
| no new colour, button, pill or panel; only the tooltip's words changed | **held** | `git diff 6cadee6..build/globe -- prometheus/native/src`: no added `hex(`, `rgba(`, draw call or card; the only new on-screen string is "Click an axis to look along it; drag to turn" |

## What the builder did not try (my probes)

A scratch script (`probe.py`, not committed) that reuses `globe_window.py`'s stand-in, session and window run, with
its own steps. Window runs on port 8865, 1600 x 900 unless said, 150 % scaling. 25 of 26 facts held on the first run;
the one miss was my script's (a click on the other part's middle in the model did not switch to it; I did not find out why), and the
second run, switching by the parts bar's row, held 9 of 9.

| probe | result |
|---|---|
| a corner drag from the middle by 500, -300 px, out past the window's top right edge, let go out there | held: turned (from (0.59, -0.63, 0.50) to (-0.16, 0.16, -0.97)), up on the +Z side, `looks` 0 (no look on the release) |
| after it: a click on +X, then a left drag on the model | held: looks along +X (`looks` 1); the model drag turns. Nothing is left stuck |
| a corner drag let go over the pills (window point 260, 24) | held: turned, no look (whether a pill switched was not read: the record has no switches) |
| a 2 px press-move-release on the +Y end (3 window pixels at 150 %) | held: a click; looks along +Y (`looks` 1 -> 2, `turns` unchanged) |
| a click on the corner square's very edge (its top-left, no axis end) | held: nothing (view and `looks` unchanged) |
| S, a click on the part (a cut laid: normal +Z, offset -2.232), then a corner drag | held: the cut unchanged in every field, no click, no mark; the view turned |
| C with that cut on | held: the cut and the view unchanged |
| two parts from `prometheus\demo\assembly.step` (solids 0 and 2, middles 380 mm apart): the globe at the start, All parts on (A), a middle-button pan, a switch to the other part by its row in the parts bar, another pan, All parts off | held: the globe round the current part, 0.0 px from its middle each time (the other part's middle 767 to 2127 px away); after the switch it is round the new part; alpha 0.10 / 0.045, the settled faint values |
| a narrow window, 700 x 500 (467 CSS px): do the pills, now icons, meet the corner? | held: the four icon pills end well left of the home button (picture `narrow.png`); the globe is drawn, on the part |
| leftovers: `Comment card`, `Comment pill`, `C key`, `comment_out`, `comment_prefill`, `no_explorer`, `panels_comment`, `i-comment`, "the card or", `Comment button` | none in the code, docs or tests; the only hits are `prometheus\native\README.md` line 289 and `globe_window.py` line 1, which say they are gone, and the old job briefs in `prometheus\briefs\share-*.md` (history, not instructions to a tester) |

## Findings

None that is a defect of the three changes.

Notes, not defects:

- The pills now keep their words until they would reach the home button (they used to switch to icons at the Comment
  pill). That is the room the removed pill leaves; the builder said so. At 700 x 500 they are icons and clear of the
  corner.
- The settings file (`prometheus-panels.json`, in the build folder) may still hold an old `"name"` from the card; it
  is no longer read and is dropped at the next save. Harmless.

## Could not be tested

- A real hand and a real 3D mouse. Every drag was posted window messages. A drag that leaves the window was posted
  with points outside the client area, which arrive whether or not the window holds the mouse; so this does not prove
  that a real release outside the window reaches it (that rests on ImGui's Win32 backend taking the mouse on a press,
  which I could not open the source of on this machine to read).
- Part switching by the `]` key: the test runner's key step cannot send `]`; the switch was by the parts bar's row.

## Fixes

None.

## For the owner

Nothing new. The builder's two questions stand: a corner drag turns about the middle of the free space, as a drag on
the model does, so after a pan the part swings round that point rather than round itself (Fusion's cube turns about
the model); and the tooltip's new words.
