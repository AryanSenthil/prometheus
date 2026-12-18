# Check of the safety review (job: safety)

Method: own copy of the app on port 8776, fresh --home under the temp folder, nothing was listening first. Ran the reviewer's proof scripts unchanged. Port 8765 never called. Timings noisy (shared machine).

## Confirmed
- F1 (session.json "file" as UNC path): open_file on hostile/unc-file.json opened assembly.step through \\localhost\C$\... and echoed that path. not-step.json reached the engine for C:\Windows\win.ini (no header check; only the reader's error stopped it). Remote-host NTLM leak not tested (nothing leaves this computer).
- F2 (undo loop): after opening undo-loop.json, `undo d3` timed out at 10 s, then `decisions` timed out too; the app process burned about 4.7 CPU-s per 5 s. Confirmed.
- F3 (bridge hijack): bridge_hijack.py gave clicked 3/3 before and 0/3 during. Condition not stated by the report: the script writes the headers `Sec-Fetch-Site: same-site` by hand. I did not use a real browser, so that a real <img> from another localhost port sends exactly that is from the spec, not from my test.
- F4 (UNC in request path): unc_resolve.py returned \\localhost\C$\Windows\win.ini with case corrected (Windows opened it); live GET of /%5c%5clocalhost%5cC$%5cWINDOWS%5cWIN.INI gave 404, nothing read. Outbound connection to a remote host not tested.
- F5 (small STEP, huge mesh): the report's exact files gave only 7 s and 0.7 GB, because the reviewer's engine/cache already held their meshes (cache hit). Condition not stated: a first read of a file not already cached. With a fresh 2,135-byte sphere of R=1500 mm: 86 s read, 5.4 GB peak. So it is real, but the report's numbers apply only to uncached files. Whether other tools wait on the lock during the read I did not time.
- F6 bad-solid: open_file gave IndexError and `decisions` still answered on the half-made session. Confirmed. The set_pull "records anyway" claim I could not reproduce in the form tried (my direction string was rejected before it got that far).

## Refuted
- None outright. Only the 6000 mm / 27.7 GB run and the set_pull-records-anyway detail were not reproduced.

## Severity
- None of F1 to F6 is "high" under the owner's rule: no file contents other than STEP geometry are returned, no code runs, and a web page cannot read answers or drive tools, only block the window (F3).
- F1 medium is fair (reads any path open_file could already read; the new reach is the network path). F2, F5 medium fair (denial of service of the app, F5 also of the machine). F3 is on the low side of medium: it blocks, it does not drive. F4 is closer to low: nothing is read, only an outbound-auth risk on Windows.

## Not checked
- Browser behaviour (real <img> headers, the XSS worry), remote hosts, the 6000 mm run (would use about 27 GB), Content-Length -1, Host-after-colon, error-path text, defences listed as held.

Cleanup: both of my app copies stopped. My R=1500 test left one cache file in the reviewer's prometheus/engine/cache (git-ignored); I did not delete it. Temp files are in AppData/Local/Temp/chk8776.
