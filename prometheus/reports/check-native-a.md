# Check of native-a (Prometheus.exe skeleton)

Verdict: partly. The main thing works and I saw it work. A few claims did not hold and there are small faults.

## What I ran and saw
- Clean build: I renamed the builder's build folder to build-old-builder and ran prometheus\native\build.bat. Exit 0, about 20 s, no warnings, Prometheus.exe built. (The folder build-old-builder is left behind inside prometheus/native/; it is only an old build copy and can be deleted. An attempt to delete it was blocked, so I left it.)
- No --port (alone, and with --quit): exit 2 and "Prometheus needs to be told which port its tool server uses. Start it with --port and a number, for example: Prometheus.exe --port 8781". Holds. The message box for a double-click start was not tried.
- Port 8782, home in my scratch folder, nothing running before: the exe started the helper ("Started the tool server on port 8782"). My own driver opened assembly.step, set all nine pulls from assembly.json, then ran guess. Report: 9 parts, 9 drawn from exact STEP faces, 20 pieces, 12 lumps, no problems.
- view over the bridge: an empty call, look_from [1,0,0], opening 0.5 ("Slider-2 out."), look_from home with opening 0 all answered sensibly. section is refused plainly ("not in the app window yet: section"). hide of an unknown name is refused naming what exists. A show_way call gets a plain refusal with usage text.
- clicked: after the exe's own --click-test, the tool answered "You clicked a flat face (face 19) of SkewBody:1, facing +Z, at [366.9, 14.0, 2.5]" with face_number 19 and marked [19]. Same as the builder said.
- picture: the tool answered "Picture taken and saved as picture-1.jpg" with a size in kb. I did not open that image (my driver only looked at the answer), so I cannot say it shows the whole window. My --shot picture is separate (below).
- taskkill /F on the exe (pid 84036): the exe was gone, no helper python was left, nothing listening on 8782. A normal --quit also left nothing on 8782. Holds. Other python processes on the machine were not mine and were left alone.
- Self-check on port 8787: "quick: 31/31 checks passed in 135.5 s".
- Frame times, --spin 600, 1920x1080, 4x MSAA, vsync on. Drawing time: median 1.03 ms, p95 1.19, worst 1.37, none over 33 ms. Swap to swap: median 16.66 ms, p95 17.07, worst 19.39, none over 33 ms. Matches the builder's numbers. The 8 ms median is met only for drawing time. Swap to swap is held at the 60 Hz screen rate by vsync, so the brief's number is not met as written. The builder said so honestly.
- git status --short: three untracked entries only, prometheus/briefs/native-skeleton.md (the brief itself), prometheus/native/ and prometheus/reports/native-a.md. No tracked file changed. build/ is git-ignored.

## Faults and claims that failed
1. "8765 only in start-prometheus.bat" is false by a little: prometheus/native/README.md line 12 also contains 8765. The files under src/ have none. Steps: grep -rn 8765 prometheus/native --exclude-dir=build.
2. The summary says red caught steel was seen. In my picture (SkewBody:1, opening 0.3, after guess) no red shows anywhere. Lumps are shown only when the issues switch is on (src/scene.cpp, around line 134), so red does not appear by default. Steps: run the exe with --shot as in my command, look at the picture.
3. Colours: the cavity (#3d7be0) does not read as blue and the core does not read as teal; both are very see-through grey-lavender and grey-green boxes over a pale background. An owner would probably not call these the approved blue and teal.
4. In the picture the moved-out slider runs behind the timeline panel and fades into it.
5. Frame time aim (median under 8 ms swap to swap) not met; see above.

## My own picture
C:\Users\<user>\AppData\Local\Temp\claude\s\<id>\scratchpad\mine.png (1920x1080). I looked at it. It shows the dark grey part with edges, the two mold halves as translucent boxes, a purple slider inside and one moved out, and the ImGui layer in a light theme with a clean font: file and part chip top left, timeline slider, a words line and a status line "Connected to the tool server on port 8782   frame 1.0 ms" at the bottom. It is pixel-similar to the builder's skewbody-sliders-moving.png.

## Seams for the three next jobs
The seams are real. setup, draw3d, input, addState, viewKey, bridgeCall, resultArrived and drawPanels are each called from the main code (app.cpp, main.cpp, calls.cpp, scene.cpp, overlay.cpp). Each job has its own file: src/modules/section.cpp, panels.cpp, caught.cpp. README.md describes this accurately.
Files more than one of the three would still have to edit:
- src/state.h: all three need new state.
- src/scene.cpp: caught changes colours and when lumps show (roleHex, issues); panels changes shown and hidden; section needs clip planes on presentations.
- src/calls.cpp: the section state is hardcoded here ("section": {"on": false}, line 46) as well as in the section module's addState, so section must change it; panels and caught both touch the switches (labels, issues, ways) here.
- src/overlay.cpp: panels replaces the thin layer; section and caught also draw ImGui through drawPanels.
- src/viewer.cpp and viewer.h: section needs clip planes and a handle; caught needs view-to-pixel conversion for name tags.
- src/main.cpp: key and mouse routing if a handle or shortcuts are added.
- CMakeLists.txt: the source list is explicit, so any job adding a second file edits it.
- prometheus/native/README.md: each will want to update it.

## Not checked by me
A real 3D mouse, real hand use, resizing and DPI changes, start-prometheus.bat, the server dying mid-session, joining an already running server, the double-click message box, the builder's synthetic drag, wheel and 3D mouse tests (I only ran --spin and --click-test), and what the picture tool's image looks like.
