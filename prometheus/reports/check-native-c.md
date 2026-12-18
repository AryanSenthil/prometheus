# Check of native job C (panels), by an independent checker

Verdict: holds, with small faults. The native window is a faithful port of the approved browser window and every
"Done means" item I could test holds. I did not fix anything and did not edit the builder's files. Ports used: 8795 (app),
8796 (browser reference), 8797 (self-check and size windows). Nothing was run on 8765. Everything I started is
stopped, and my browser tab is closed.

## Build

- Incremental `prometheus\native\build.bat`: up to date. I also built the same tree from scratch into my own scratch folder
  (not the builder's build folder): 0 warnings, 0 errors.
- Quick self-check on 8797: first run 30/31, only `engine-ways-deferred` failed ("ways() status is partial", a timing
  check, while the machine was loaded by two other builders). Run alone twice: passed both times. Not a fault of the job.

## Done means, one by one

1. Pictures of the nine-part demo, the owner's box and the end cap beside the browser window, same session (same tool
   calls on both ports): taken by me. They read as the same approved window, not as stock ImGui (see "same or different").
2. Switches by key (L, I, W, A) and by the view tool (`labels`, `issues`, `ways`): each flipped and flipped back, and the
   timeline position and camera were identical before, after and back every time. Holds.
   `view {"all_parts": true}` is refused ("The call to view has all_parts, which it does not take"). Same on the browser's
   server on 8796, so it is the tool server's gap, as the builder said. All parts works by key (A) and pill.
3. A new result leaves the timeline: opening 0.4 and the camera were unchanged after `set_pull` and after `guess`. Holds.
   (Switching to another part by tool resets the camera to home but keeps the opening 0.4; that is core behaviour.)
4. Drags: a press on the model and a drag across the issue list turned the model and kept turning over the panel
   (600 px drag ended over the list: 171 degrees against 28 degrees for 120 px). A drag that starts on a panel left the
   camera unchanged for: parts bar header, parts rows, issue list header and rows, the pills, the home button, the
   transport, the empty bar, the fit button, the part switcher. A drag from the model released over a pill, an eye, an issue
   row, play, a marker or an axis end did not trigger any of them. A drag from a pill, an eye or a row released on the model
   changed nothing. Holds. Wheel over the parts list does not zoom; over the model it zooms. Holds.
   (Caution when repeating this: my first runs showed "camera moved" in many cases. Every one of those was my test harness:
   another builder's input stole the cursor or focus at that moment. With a check that the cursor and focus were mine before
   and during each drag, all panel drags left the camera alone, so I count it as holding.)
5. Timeline: a drag from the playhead gave 0.639 at x=262 and 0.194 at x=230; the picture shows the playhead under the
   cursor. Arrow keys: Right 0.5, Right 1.0, Left 0.5, End 1.0, Home 0. Space plays and a second Space pauses (0.516 after
   1.5 s, stays). `[` and `]` and the part switcher chevrons change the part. Holds.
6. Sizes: 1280x720 and 2560x1440, at the screen's 150% and with `PROMETHEUS_UI_SCALE=1` (the builder's way to see 100%; I
   could not use a real 100% screen either). Longest state (HookRing, Ways on, a lump picked out, chip showing): no
   overlap, nothing off screen. Holds. Below the required sizes it does break (see faults).
7. Frame times, `--spin 600 --size 1920x1080 --all-parts`, nine-part demo, three runs: frame work median 1.55, 1.42, 1.85 ms;
   worst 2.43, 5.12, 2.73 ms; frames over 33 ms: 0 in all three (swap to swap worst 18.5 to 20.4 ms). Under the 4 ms
   median limit. I did not rebuild the "before" skeleton, so the "before" numbers are the builder's. Idle: 0.00 s CPU in 5 s.
8. Clean build and quick self-check: see above.

Also checked: Esc order (first closes the opened row, second shows all) holds. Eye hides cavity ("Hidden: cavity" chip, Show all
button) and shows it again. Issue row click picks out `caught-2` and shows "Issue 2 picked out" with the facts opened.
Clicking the Z axis end gave look_from [0, 0, 1]; the home button went back to the home view. Hovering a row lights the body
and the row's tip is the browser's own text (the browser also says "caught-3, caught, 630 mm3" there, so that is ported).
The remembered settings file `build\prometheus-panels.json` holds labels, issues, ways, all_parts, bar_open, words; my
switch tests left it at the defaults.

## Same or different from the browser window

Same: top bar and parts bar (header, count, red badges, chevrons, role icons, eyes, selected row tint), the four pills with their
tooltips, the hidden chip, the corner axes with rings for negative ends and the home button, the faint globe, the issue list
(count, lowest score, meter, score, band word, opened facts text), the zoom, fit and 3D mouse cluster, the transport, the
Fusion-style timeline (icons, step brackets with numbers, caught chips after a gap, rail, playhead, hover card), the part
switcher that is hidden for a one-part file. The words line is not shown, and the browser does not show it either
(reports/look.md: caption chip removed), so that is correct, not a gap. Nothing looks like stock ImGui.

Visible differences, all small:
- No Section button at the bottom right (job B's slot, empty on purpose).
- No name tags, no numbered red markers on the model, no way chips (job D's).
- The model is framed smaller than in the browser, most clearly on the end cap and box (the model fills about 60% of
  what the browser's fills), and with the globe drawn round it; the 3D framing is the core's.
- A timeline marker's hover card appears together with the dark tooltip "Drag to open the mold. Alt+drag stops anywhere."
  and the two overlap; in the browser the card shows alone.
- The caught lumps on the model look pinker in the native view than the browser's red (the model's colour, not the panels').
- Ways tooltip shows the key as "( W )" with spaces.

## Faults found

1. (Minor, below the required sizes) At about 894x503 and 694x403 the layout collides: the issue list lands over the model, at
   the smaller size the parts bar overlaps the issue list and the nav cluster and the pill row runs into the corner axes
   (the last pill is cut off), and the numbered chips in the timeline run under the part switcher. Reproduce: start a window with
   `--size 900x520`, HookRing with a lump picked out. Not required by the brief (1280x720 is the smallest).
2. (Minor) Two tips at once on the timeline: hover a timeline marker for a second; the marker card and the dark
   "Drag to open the mold" tooltip overlap.
3. (Minor, harness-dependent, one case) In one early run of mine a drag that started on the fit button seemed to turn the
   model; I could not reproduce it with a clean harness, so I do not count it.

## Claims of the builder I could not or did not check

- A real hand and a real 3D mouse (all my input was posted messages plus cursor placement, as the builder's was).
- A real 100% screen. The words chip when turned on (`"words": true`). Hovering way chips. A real "before" frame time.
- A drag on the axis end in the corner: a press on an axis end followed by a drag away looked from that axis once (camera
  went to look from +Z) in an unclean run; not repeated cleanly. A click works.

## Files changed (git status --short, git diff --stat)

Outside `prometheus/native/src/modules/panels*`, the report, the pictures (`prometheus/native/pictures/c-*.jpg`, 29 new files)
and the README, nothing changed.
- `prometheus/native/README.md`: a new section "Panels (job C)", 24 lines added, nothing else.
- `prometheus/reports/native-c.md`: the builder's report (new).
- Inside `src/modules/`: `panels.cpp` (+1631 lines), `panels_state.h` (+16), and two new files `panels_draw.h`, `panels_icons.cpp`.
No core file (`app.*`, `scene.*`, `state.h`, `CMakeLists.txt`, `app.py`) was touched. For the join: the module turns
`GL_FRAMEBUFFER_SRGB` off while ImGui draws and back on (benefits the other jobs' drawing too), calls `InvalidateRect` to
ask for frames, owns `state.covered`, and leaves a slot at `state.panels.sectionX/Y/W/H` for job B's Section button.
