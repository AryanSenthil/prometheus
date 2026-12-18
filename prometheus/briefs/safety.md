# Brief: try to break the app's safety (id `safety`)

Read `prometheus/CONTRACT.md` (the part on the app's addresses and safety), `prometheus/TOOLS.md`, then `prometheus/app.py`, `prometheus/mcp.py`, `prometheus/tool.py` and how the window talks to the app (`prometheus/window/app.js`, the bridge). You write only `prometheus/reports/safety-review.md` (new) and scratch files under `prometheus/scratch/safety/`. You change no code and you fix nothing. Write the report early and keep it true.

## Why

Prometheus is a small app on the owner's own computer: it listens on 127.0.0.1, serves a window to a browser pane, and takes tool calls from an agent. It opens files the engineer names and writes results to a folder. The owner's real, confidential parts will pass through it. This review is authorised by the owner's side to find where that could go wrong before he relies on it. It is defensive: findings and proofs against your own copy only.

## Who could attack it

1. A web page open in any browser on the same computer (another tab, an advert, a page reached by DNS rebinding).
2. Another program on the computer, running as the same user.
3. A hostile file: a STEP file or a saved `session.json` someone sends him.
4. Bad tool arguments from an agent that was misled.

## Where to look

- The `Host` and `Origin` checks: a missing `Origin`, `null`, other ports, `localhost.` with a dot, IPv6, upper case, a rebinding name; `GET` requests that change state; the bridge's long-poll addresses and whether a foreign page can read from them or push to them.
- The content-type rule, and what `GET` can reach without it.
- Every path the app builds: `/result/...`, the window's static files, `open_file`, `picture`, the session folder name made from a file's name, part names from inside a STEP file used as folder or file names (a part named `..\..\x`), `--home`.
- What is read back from disk and trusted: `session.json` fields, cached builds, anything unpickled, and whether a crafted file can make the app or an engine worker run code or write outside its folder.
- Exhaustion: a very large body, a very large or deeply nested file, many background searches, a build that never ends.
- What error messages and tool answers give away (full paths, the user's name).
- The MCP door and the command-line door: can they be pointed at another host or made to send a file's contents anywhere.

## What counts as a finding

Something you made happen against your own copy of the app (port 8776, its own `--home`), with the exact request or file that does it, what it lets the attacker do, how bad it is (high: reads or writes the owner's files, runs code, or lets a web page drive the app; medium: breaks or stalls the app, or leaks a path; low: untidy), and the smallest change that would close it. A worry you could not make happen goes in a separate list, marked as not shown.

Also list the defences you tried and could not get past. That is as useful as the findings.

## Rules

- Attack only your own copy on port 8776. Port 8765 is the owner's running app: never call it, never restart it, never use the `mcp__prometheus__*` tools. Stop only programs you started.
- Nothing leaves this computer: no outside requests, no downloads, no installs. Test files you make stay in your scratch folder and must be harmless (a proof writes a marker file, nothing more).
- Python is `C:/Users/<user>/Documents/prometheus/.venv/Scripts/python.exe`. No git commit, no git push.
