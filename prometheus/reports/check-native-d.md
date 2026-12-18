# Check of native-d (caught view, colours, tags, cards, show_way)

Checker's ports: 8798 (native window), 8799 (browser reference, my own tab, closed), 8800 (self-check and spin runs).
I built with `prometheus\native\build.bat` (the build was already up to date: ninja "no work to do", exe 00:38:34) and
ran that exe. Scratch files are in `...\scratchpad\chk\`. Nothing of the builder was running on 8787 to 8789.
Everything I started is stopped by process id and my browser tab is closed. No fixes, no commits.

## Verdict: partly

The main thing works and most claims hold, but the window crashes in a normal use, and the diagonal stripes did not
show in any of my runs.

## Faults, most important first

1. **The window crashes (access violation) a couple of seconds after the last pull is set on the nine-part demo.**
   Steps: start `build\Prometheus.exe --port 8800 --home <empty folder>`; `open_file` `prometheus/demo/assembly.step`;
   then for each part in `prometheus/demo/assembly.json` call `switch_part` and `set_pull` with its pull. About 2 s after
   the last `set_pull` (RibPlate:1) the window is gone (exit code -1073741819 = 0xC0000005, the tool server on that port
   goes with it). It happened on 4 of 5 tries with this sequence (once even earlier, around SkewBody:1); the Windows
   error log shows `Prometheus.exe` fault offset `0x17ad2a` each time. That offset maps through the build's PDB to
   `src/modules/caught.cpp:205`, in `shown()`: `auto& sp = extra_[pi].stripes[i];`. The loop runs `i` over
   `p.caught.size()` but only checks `pi < extra_.size()`, never `i < extra_[pi].stripes.size()`. `Scene::install`
   (scene.cpp) puts the new parts in and calls `refresh()` (which calls `shown()`) before it calls `resultArrived()`, so
   `extra_` is still the old result's and its stripe lists are shorter than the new lump lists. Opening the saved
   session of the same nine parts with one `open_file` did not crash (survived minutes), and the box and end cap
   sessions did not crash. The builder's report does not mention it. An engineer building a mold part by part will meet it.
2. **Diagonal stripes on the part's holding faces were not visible in my renders of HookRing:1.** In four different
   windows (live window, three fresh `--shot` runs including at 1600x1000 with and without the `caught.hover` flag) the
   faces inside lumps 2 and 6 are a flat purple (red glass over the blue cavity) with red outlines and the vertical
   "along the pull" lines, and no diagonal hatch; the browser (`pic-ring-*-browser.jpg`) shows a clear red hatch there.
   The builder's own `d-ring-issues-on-native.jpg` does seem to show hatch on lump 2, so I could not tell whether this
   is a state or timing dependence or a later change. `StripePrs::shaderOk` is never set false, so a failed program
   would be silent. Please look at it in the joined build.
3. **Lumps draw over solid steel in front** (the builder says so): LipCup single part, opening 0.4, the red glass makes a
   purple patch where it lies behind the cavity block (`shot-lipcup.png`). The browser does not do that. Noted, not new.
4. **`show_way` answer** has no "Showing issue 2 going out its way 1, until told to stop." sentence (the browser's has it);
   `showing_way` carries the data. A refused `show_way` gets the core's "Ask without show_way for now." line where the
   browser appends the tool's argument list. Minor, and the builder said so.
5. **Crowded tags:** on the end cap seen from the side (`look_from [0.2,-1,0.1]`, opening 0.5) no two pills overlap, but
   other pieces' leader lines and dots run across the text of lifter-1 and lifter-4. The browser's tags do the same
   but its words are shorter ("sideways then against the pull" is long).

## What I checked and saw hold

- **Build**: incremental build clean. **Quick self-check** `run.py quick --port 8800`: 31/31 in 154.7 s.
- **Piece colours** (own check): from the colours the window reported and the mold's STL meshes, any two pieces whose
  bounding boxes come within 0.3 mm and whose points come within 0.6 mm (a looser test than touching): box 16 candidate
  pairs, end cap 44, none share a colour, none red. Cavity pixel colours match the browser's (#3d7be0 side faces,
  sampled), core teal matches. In the box picture the sliders match the browser colour for colour.
- **Caught view**: red glass, a numbered pin per issue (1 to 6 on HookRing), pins and lumps follow the Issues switch:
  Issues off shows no red, no pin (`pic-ring-iss-off-native.jpg`), Issues on shows them. Ways on gives the green arrows
  as in the browser. Red is used only for caught steel in every picture I looked at (box, ring, end cap, LipCup, all parts).
- **Labels** off/on: tags gone/back (`pic-ring-lab-off-native.jpg`). Tags move with the model (end cap from four angles) and
  none sat on the timeline panel or the file chip. The window's own check over a full turn (`--spin`): box 360 frames,
  8 to 9 tags, 0 overlaps, 0 on panels; end cap 360 frames, 12 to 15 tags, 0 overlaps, 0 on panels; nine parts All
  parts 600 frames, 0 and 0. I confirmed non-overlap by eye at four angles (zoomed one crowded case).
- **Hover cards with a real mouse** (cursor moved over the window): on slider-1 of SkewBody, "slider-1 slider, goes sideways,
  249.7 mm, proposed by the engine"; on HookRing lump 2, "Issue 2 caught steel, 630 mm3, demolding score 82 Plain", the two
  hold lines. With Ways off no axis code and no way out is named. Pictures: `pic-hover-slider-native.jpg`,
  `pic-hover-lump-native.jpg`. Tags with Ways off say "sideways", "against the pull", no axis codes; with Ways on they say
  "pull +Z", "+Z", "-Z" as the browser does.
- **show_way with Ways off** through the `view` tool on HookRing:1: `{"issue":2,"way":1,"hold":true}` returned
  `showing_way {issue 2, caught-2, way 1, lifter, hold true}` and the picture shows the green ghost, dashed path and arrow
  (`pic-sw-hold-native.jpg`, browser equivalent beside it); `"off"` gave null; a once-showing `{"issue":2}` ended by
  itself within 3 s; issue 9 and way 3 refused in plain words. Combined with `ways:true` it also worked.
- **Camera and timeline unchanged**: before and after labels off/on, issues off/on, ways on/off, highlight and clear
  (the "picked out" sentence stays after clearing, same as the browser), show_way hold, "off", a once-showing, and 3 s
  later: opening, `look_from` and every piece offset identical in all 11 steps.
- **Frame times** (nine parts, All parts, `--spin 600 --size 1920x1080`; the machine was busy with other builders):
  tags on 1.24, 1.35 ms median (p95 1.5, worst 2.1 and 1.8); one part 1.33; tags off 1.80 ms (noise, the box and demo
  runs with tags are all lower). No frame over 33 ms in any run; box 1.05 ms, end cap 1.31 ms. Under the 4 ms limit.
  I did not rebuild the "before" tree, so the before/after comparison is the builder's.

## Files changed outside `prometheus/native/src/modules/caught*`, the report, pictures and README (`git status --short`, `git diff --stat`)

- `prometheus/native/src/options.h`: one new member, `std::map<std::string,std::string> test` (the `--test KEY=VALUE` store).
- `prometheus/native/src/options.cpp`: parses the repeatable `--test KEY=VALUE` flag into `Options::test` (5 lines).
- `prometheus/native/README.md`: the module's row and a "Caught (job D): notes" section (27 lines changed).

Also changed but inside the job's files: `src/modules/caught.cpp` (1098 lines), `src/modules/caught_state.h` (20 lines);
new `caught_geom.h/.cpp`, `caught_prs.h/.cpp`, `reports/native-d.md` and 27 `native/pictures/d-*` files. No change to
`scene.*`, `app.*`, `state.h`, `overlay.*`, `CMakeLists.txt` or any Python or browser file.
Note for the join: the module depends on `Scene::install` calling `refresh()` before `resultArrived()` (see fault 1); the
panels job's hooks (`State::caught.listHover`, `chipLump`, `chipWay`) were not driven by anything.

## Not checked

Pin click through a real mouse, `listHover`/`chip*` hooks (no panels here), stripes under a section cut, 3D mouse,
other screen scales, the browser's hover cards beside the native ones (I looked at the native cards only), and All
parts with a switch (the view tool has no All parts switch; I used `--all-parts`).
