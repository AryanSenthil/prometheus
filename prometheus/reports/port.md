# Job `port`: a port of its own (build round 3, pick 5)

Branch `build/port`, cut from `draft` (d843d57). Brief: `.swarm\b3\briefs\port.md` (not in the repository).
Tester comment C-001: on the tester's PC port 8765 belongs to Logitech's plugin service, so the agent's tools talked
to Logitech's server until the window started.

Status: **plan written, work in progress.** Every line below marked "not yet" has not been run.

## What was found before changing anything

- Setup (`setup.ps1`, `Write-Mcp`) wrote 8765 into `.mcp.json`, or kept whatever port `.mcp.json` already had.
- `prometheus/package/launch.py` started on 8765, or quietly took the next free port when something else held it;
  `./run start` then copied that port into the checkout's `.mcp.json`, which Claude Code had already read.
- `app.py`, `tool.py` and `mcp.py` fall back to 8765.
- In a checkout, `./run start` ran the launch.py of the ready-built copy in `runtime\`, which is the beta v1.2 zip:
  its Python code is the released code and does not change with the checkout. So the fix has to work from the
  checkout's own files, with the runtime copy's Python and window.
- Measured on this PC (Python 3.12.10, a listener of mine on 8787, stopped by process id): with the holder on
  127.0.0.1, `app.py`'s kind of server is refused the port (WinError 10013). With the holder on 0.0.0.0, a server on
  127.0.0.1 **binds anyway**, and so does a plain bind. So "is this port free" cannot be answered by trying to bind;
  it has to come from the system's table of listening ports (IPv4 and IPv6). This fits C-001: the tools reached
  Logitech until the app bound 127.0.0.1 beside it.

## Plan

1. `prometheus/ports.py` (new, standard library only): reads Windows' listening-port tables (IPv4 and IPv6), names the
   program on a port (name, process id, and for a Prometheus tool server, which copy), chooses a port for a copy, and
   writes it down. A small book per user (`%LOCALAPPDATA%\Prometheus\ports.json`) records which copy wrote down
   which port, so a second clone never takes the first one's port. Range and book can be overridden for tests
   (`PROMETHEUS_PORT_RANGE`, `PROMETHEUS_PORT_BOOK`).
2. The port lives in `.prometheus-port` at the root of the copy, beside `.mcp.json`; both git-ignored.
3. Setup chooses once (keeps the recorded port while it is free or this copy's own; moves only when another
   program or another copy has it, and says so), writes `.prometheus-port`, the book and `.mcp.json`.
4. `./run start`, `run.cmd`, `launch.py`, and `app.py`/`tool.py`/`mcp.py` without `--port` read `.prometheus-port`.
   `--port` still wins. When the port is taken at start: say which program holds it and what to do, and stop.
   When the holder is this copy's own tool server: join it.
5. `prometheus/native/start-prometheus.bat` (the owner's own window) keeps 8765. Nothing in `prometheus/engine/` or
   the window's C++ changes.
6. `TESTING.md`, `CLAUDE.md`, `prometheus/mcp.example.json`: where the port lives and what to do when it is taken.

## Results

Not yet.
