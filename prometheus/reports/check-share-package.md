# Check of the share package (Prometheus beta v1.2)

Verdict: partly holds. Everything in the brief worked when run; one real fault (a second window is started on a port
this folder's own window already holds), plus small notes.

## Confirmed, each by doing it
1. Layout: the zip (119,777,725 bytes, 2,397 entries) has exactly one top folder `Prometheus beta v1.2\`; all ten
   named files are at the named places. release.json (name, zip, bytes, sha256) matches the real zip: size and SHA-256
   identical. The zip tests clean. Longest entry is 125 characters, so a Desktop or Documents unzip stays well under the
   260-character limit. It unpacks to about 380 MB. Unzipped with tar into a path with `[x] & y` in it, and into a path
   with `u-umlaut` and `e-acute`: both work, both start and run.
2. PATH cut to System32 and Windows, no PYTHON* variables, `Start Prometheus.bat 8792` from the bracket/ampersand
   path: exit 0, demo open (9 parts, 15 decisions replayed), no question asked, 16.5 s wall (the app says "Ready in
   13 seconds"; READ ME says "about half a minute", which is safe). Picture looked at: parts list, HookRing with 6 caught
   issues, cavity and core labels, timeline; looks right. `view` answered, `caught` said 6 lumps, 3,780 mm3, 6 of 6
   with a proved way out. `open_file` on demo\usecases\box\skew-sliders.step then `set_pull` [0,0,1]: built in 0.29 s,
   2 lumps, 492.6 mm3, `caught` scored 90. A section (view section [1,0,0], opening 0.7) drew correctly. The same start
   from the umlaut path also worked (10 s).
3. Processes: the only Prometheus.exe and python.exe running for my ports were the copies inside the unzipped folder
   (exe, app.py python, engine worker python, all with the bundled python.exe). Bundled python: sys.prefix and
   sys.base_prefix are its own folder; sys.path is only its Lib, DLLs, site-packages, the folder, prometheus, python
   (a python312._pth); no user or system Python folders. `pip` (present only in the owner's .venv) is not importable.
   The python processes load no DLL from outside System32 and the folder. Prometheus.exe loaded 35 of the folder's DLLs
   and otherwise only System32 and the graphics driver.
4. `.mcp.json`: command and args are absolute and exist, the port is the one in use (also when it has non-English
   letters: written as JSON \u escapes, which is valid). Started exactly as written and sent `initialize` and
   `tools/list` over stdio from another folder with the short PATH: protocol 2024-11-05, 17 tools: set_step,
   open_file, switch_part, set_pull, caught, free_lump, add_slider, add_core_pin, faces, add_pin, guess, keep, undo,
   decisions, view, clicked, picture. No `comment` (expected).
5. `Start Prometheus.bat 8793 none` called with current folder C:\Windows: 7.4 s, exit 0, window up, "No file is open",
   the .bat returned, .mcp.json now says 8793. `Open the box.bat` with no port while a window was recorded as running:
   "already open on port 8793; opening the box in it", still the same number of Prometheus.exe (2 = my two ports).
   `Open the end cap.bat` the same way: opened in the running window.
6. Port 8792 held by a plain listener that answers HTTP 200 "hello": message "Port 8792 is taken by another program,
   so Prometheus uses port 8793." then started on 8793. Plain and clear.
7. `Send feedback.bat`: with no comment, "There is no comment yet, so there is nothing to send." and the way to add one.
   With a made-up feedback\C-001.md and .jpg: one zip `Prometheus-feedback-<date>.zip` containing feedback/C-001.md and
   feedback/C-001.jpg, message says what is in it and that nothing was sent; opens Explorer on it (suppressible with
   PROMETHEUS_NO_EXPLORER=1). Without PROMETHEUS_NO_PAUSE it pauses, as designed.
8. Account-name scan of the fresh unzip (2,397 files, bytes as ASCII and as UTF-16, case-insensitive, plus every file
   and folder name, plus the zip's own entry names): 0 hits. No .pdb, no pyc or __pycache__, no pip, no reports,
   briefs or tests, no sessions of the owner, no settings file, no .git, no .venv, no logs shipped. `.swarm` and
   `Documents\prometheus` still appear (see notes): in the DLLs as the build path with the name replaced by
   `xxxxx`, and in two steps.md files.
9. DLLs: 31 patched files and 1 identical file against the originals; all sizes equal; no differing byte outside an
   occurrence of the name (0 files with other differences). The originals also have extra build files (pdb, ilk, lib)
   which correctly do not ship; the six Microsoft runtime DLLs ship from elsewhere. All the loaded DLLs load; the app ran,
   built parts, cut a section and took pictures. msvcp140_1, msvcp140_2 and msvcp140_atomic_wait were not loaded in my
   runs (not needed by what I did).
11. Left behind: every process I started was stopped by id; ports 8792 and 8793 are free. Nothing was written outside
   the unzipped folder and my own scratch folder (I looked at Temp, AppData, LocalAppData and the profile for anything
   new: nothing from the app). Inside the folder the run creates: `.mcp.json`, `sessions\` (running.json, session
   folders with pictures), `prometheus\engine\cache\*.npz`, and three `.log` files in `prometheus\native\build\`.

## Faults
A. A second window is started, with a wrong message, when asked for the port this folder's own window already holds
   but the folder's record points elsewhere. Steps: start window 1 with `Start Prometheus.bat 8792`; start window 2
   with `Start Prometheus.bat 8793 none` (sessions\running.json now says 8793); stop window 2; run
   `Start Prometheus.bat 8792 none`. Result: "Port 8792 is taken by another program, so Prometheus uses port 8793",
   and a second Prometheus.exe (two windows, .mcp.json now 8793). It is this folder's own window on 8792, not another
   program. Cause: launch.py only knows the last window it started (running.json) and treats any Prometheus on the
   asked port as "other" in pick_port. Only reached by a tester who passes ports or runs two windows; with the usual
   no-port double-click it reuses the window correctly. Also `.mcp.json` follows the last start, so with two windows
   it points at the newer one.
B. Minor: running a start file for a different port while a window is up starts a second window by design
   (as asked); the brief's "still one Prometheus.exe" holds only for the no-port start (tested) or the same port as
   the recorded window.

## Notes on the text (read as a tester)
- READ ME FIRST.txt: true of the folder for what I could run (start, half a minute claim is safe, Unblock/SmartScreen
  steps, Send feedback.bat, folder `feedback`, KNOWN ROUGH SPOTS). Not checked by me: mouse and key claims (L I W A,
  S, Space, drags), which need a person. Claimed but absent from this exe, as expected: the Comment button and the
  `comment` tool, and with them "say add a comment" does nothing yet (README and CLAUDE.md both promise it, and
  Send feedback.bat then says "nothing to send"). Fix when the other job lands.
- "If it does not start, send the files prometheus\native\build\*.log": those logs hold the tester's own full
  paths (their account name); tell testers or accept it.
- CLAUDE.md: the instruction `cmd /c "Start Prometheus.bat" "" none` passes an empty port, which launch.py handles
  (argv[1] empty means the usual port); I did not run it because with no port it would probe 8765, the owner's port.
  Also with no port the usual port is 8765, so on a tester machine with another Prometheus the next free port is used
  (message plain).
- CLAUDE.md says the tool list lets Claude call `comment`; the door lists 17 tools, none is `comment`.
- LICENSES.txt: every `licenses\...` file it names exists (30 files). Libraries named with licence and file:
  OpenCASCADE (LGPL-2.1 plus the OCCT exception text, both in the file), ImGui, nlohmann-json, httplib, stb, FreeType,
  libpng, zlib, bzip2, Brotli, Python, numpy, scipy, manifold3d, cadquery-ocp (Apache). Gaps it admits itself:
  texts "not on this computer" for the Microsoft runtime, FreeImage, OpenEXR/Imath, OpenJPEG, libjpeg, LibTIFF, libwebp,
  LibRaw, lcms2, LERC, libdeflate, xz, zstd (licences named, texts not shipped). Several of those (LGPL LibRaw,
  FreeImage GPL/FIPL, OCCT LGPL) ask for the licence text or a source pointer when redistributed; the file has no
  source-offer line for the LGPL libraries (it never says where the OCCT or LibRaw source can be had). Worth a line.
- `swarm\judge\solids.py` and `strict.py` ship; they are imported by prometheus\engine at run time, so needed.
- prometheus\demo\usecases\box\steps.md and endcap\steps.md name the owner's build folder (`.swarm/b2/...`,
  `C:/Users/<user>/Documents/prometheus/...`). No account name, but not paths a tester can use.

## Could not check
- The mouse and key behaviour in the window (drag, wheel, S, Space), a person's first-run SmartScreen/Unblock
  prompts, a PC with a different graphics card or without the VC runtime already present (the six runtime DLLs ship),
  Windows 10, a machine with real PATH conflicts, and the `Prometheus-beta-v1.2.zip` opened with Explorer's own
  extractor (I used tar). The empty-port form `"" none` was not run (it would touch the owner's port range).
