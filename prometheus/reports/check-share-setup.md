# Check of the share-setup job (setup.ps1, run, CLAUDE.md, tool.py)

Verdict: holds for the main route (clone, -Zip or a download, start, drive); partly for edge cases. Run on Windows
PowerShell 5.1 and Git Bash, in fresh clones named "clone a", "clone [b] & c" and "clone de" (with the accented e),
with the builder's files copied in. Not run as administrator. Ports 8796 and 8797 only; both free at the end.

## Confirmed, with numbers

- `-Check` and `-Check -Json` (direct, setup.bat, setup.sh): lists found/missing, exit 1 when not ready, every file
  hash identical before and after. No address and no zip: three plain lines, exit 1. A zip with one byte added:
  "Refused ... Nothing was changed", exit 1, no runtime folder.
- `-Zip` with the package zip: "Ready.", 15.6 s (clone a), 16.6 s (download route); `-Check` then exit 0; `.mcp.json`
  command and script both exist; second run changes no file; no new entries in temp, user profile, local or roaming
  app data; the proof's temp folder is removed. Account was not an administrator.
- Download branch (local server, port 8797): says "Downloading ... (120 MB) from <url>", checks hash, unpacks, "Ready."
  A different file under the same name: "Refused ... not the zip this checkout expects", nothing installed. A server
  that died after 30 MB: "The download failed: ... connection ... forcibly closed ... Check the internet
  connection", the .part file removed, no runtime copy (only an empty runtime\download folder remains).
- `./run start 8796` twice: one window; second says "already open". The three CLAUDE.md examples work from
  PowerShell and Git Bash (exit 0). STEP paths with a space, and with `&`, `[ ]` and `( )`, open from PowerShell,
  Git Bash and run.cmd.
- Followed CLAUDE.md as a tester's Claude: check, `-Zip`, start, open endcap.step by full path, `set_pull 0,0,1`
  (10 lumps caught, 577 mm3), `caught`, `picture` (read the jpg: caught lumps red, as expected). It tells Claude to ask
  the person before fetching, and carries the rule that decisions belong to the engineer.
- tool.py: old JSON form works from Git Bash; name=value works for axes (+Z, -X), lists (`0,0.7071,0.7071`,
  `[1, 0, 0]`), numbers, true/false (`labels=false`), and text with spaces, quotes, `&`, `=` and a Windows path
  (stored unchanged in decisions). `--list` and `./run tools` work.
- `-FromSource -WhatIf`: plan matches this PC (Python 3.12, Git, Build Tools found; libraries only with
  PROMETHEUS_VCPKG, else planned into a local app-data folder because the clone path has a space). Without a yes (no
  stdin, or "no" piped) it stops: "Nothing was installed". Licence note is printed only when the Build Tools are
  missing, before the question. No file changed.
- Search of the builder's files for the account name and for absolute paths: none.
- vcpkg commit in setup.ps1 equals the HEAD of the owner's vcpkg; libraries, triplet and versions agree with
  prometheus\native\README.md.

## Faults

1. Folder with `[` `]` in its path, download route: `Invoke-WebRequest -OutFile` treats brackets as wildcards.
   Steps: clone to "clone [b] & c", put a local url in release.json, run `./setup.bat`. Result: "The download
   failed: Unable to find the specified file. Check the internet connection". Fix: download with
   System.Net.WebClient/HttpWebRequest, or to a temp path without brackets. (`-Zip` works in that folder.)
2. `./setup.bat` from Git Bash fails when the clone path has a space and the arguments hold quotes or `&`:
   `./setup.bat -Zip 'C:\...\R&D [v2]\x.zip'` in "clone a" prints "'...\clone' is not recognized". CLAUDE.md says to use
   `./setup.sh` in Git Bash, which works, but CLAUDE.md line "`./setup.bat -Zip ...`" is stated for both shells.
3. `./setup.sh -Zip /c/Users/.../x.zip` (a Git Bash style path, the natural one for Claude there) answers "There is
   no file at /c/...". Only `C:\...` works. setup.sh should run cygpath on it.
4. tool.py error text is wrong for a wrong argument name: `./run set_pull dir=+Z` says `Unknown direction "dir=+Z"`;
   `./run view show_issues=false` says "no piece called show_issues=false"; `./run set_pull direction=+Z why=x`
   says "direction was given twice" (set_pull takes no `why`). It never says the name is not an argument or lists
   the tool's arguments.
5. In PowerShell 5.1 the JSON form is mangled (quotes stripped): `./run set_pull '{"direction":[0,0,-1]}'` fails, yet
   the error message suggests exactly that JSON. Only name=value works there.
6. `./run start` with a window already open re-opens the demo in it (read in 0.02 s, session replaced). CLAUDE.md says
   "run once" but not that it replaces what the person has open.
7. `./run where` and run.cmd messages with `&` in the folder name print "The system cannot find the path
   specified" (unescaped %A% in echo). Cosmetic.
8. A `.mcp.json` that is not valid JSON is overwritten without a copy. setup writes port 8765 by default, so tools
   called before `./run start` go to whatever is on 8765 (here the owner's app) instead of failing.
9. CLAUDE.md: does not say how to look at a picture through `./run` (read the file named in the answer); does not say
   Claude Code will ask the person to approve the project's MCP server after restart. `comment` is named but not in
   the zip yet (known).

## Could only read, not run

winget install lines (ids Python.Python.3.12, Git.Git, Microsoft.VisualStudio.2022.BuildTools; flags valid; `--override`
quoted correctly), the vcpkg fetch-by-commit, bootstrap and install line, and the build.bat call: read line by line;
no && or ?: or ?? found; syntax parses in 5.1. Risks seen: build.bat passes `%VCPKG%/scripts` unquoted, so a
PROMETHEUS_VCPKG with a space breaks (setup avoids this by choosing a space-free folder); UAC for the Build Tools
and a real vcpkg build were not run. After the merge, a source build's `./run start` needs launch.py and
feedback.py in prometheus\package (the builder says so; they are not in this branch). Five folders named
prometheus-selfcheck-* in temp are not from my runs.

## Left behind

Everything I started is stopped (two windows by process id, the local servers). Scratch clones remain in the scratch
folder only.
