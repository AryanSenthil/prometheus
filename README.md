# Prometheus beta v1.2

Give it a plastic part as a STEP file and say which way it pulls. In about a second Prometheus builds the two mold
halves, shows them opening, and marks in red any steel that is caught, with a score for how hard it is to free and the
ways out it has proved. You decide the pull, the sliders, the lifters, the pins and their order; it shows what each
decision does. You talk to Claude, Claude drives the app, and the mouse is for looking and pointing.

![The nine-part demo open in Prometheus beta v1.2](docs/prometheus-beta-v1.2.jpg)

## Try it: paste one line into Claude Code

On a 64-bit Windows 10 or 11 PC with Claude Code, open Claude Code in any folder and paste this:

```text
Clone https://github.com/AryanSenthil/prometheus into this folder (update it if it is already here), read the CLAUDE.md inside it and follow it: check the setup and, if the app is missing, run setup. I agree to the one 120 MB download it needs. Then start the Prometheus window, tell me in two sentences what I am looking at, and ask me for the path of my STEP file and which way the part pulls.
```

What Claude then does:

1. Clones this repository and reads [CLAUDE.md](CLAUDE.md), the instructions written for it.
2. Checks what the PC has. The check changes nothing.
3. Fetches the ready-built app: one zip of about 120 MB from this repository's releases, checked against its
   SHA-256 and unpacked inside the folder. No compiler, no Python, no administrator rights.
4. Starts the window with a nine-part demo, then asks for your own STEP file and its pull.

Claude never chooses a pull, a slider, a lifter or a pin for you. It says what is caught and what would free it, and
asks. Your parts stay on your computer; nothing is uploaded.

After the first time, open Claude Code in the `prometheus` folder it made, and just say what to open.

## Leave a comment

This is a beta, and comments are the point of it.

- Press **C** in the window, or say **"add a comment"** to Claude. Your words are saved as you gave them, with a
  picture of the window as it was.
- Say **"send feedback"**. Claude puts the comments in one small zip and tells you where it is; you send it yourself.

What to try, and the list the comments go into, are in [TESTING.md](TESTING.md).

## Without Claude Code, or by hand

- **Just look at it:** download `Prometheus-beta-v1.2.zip` from the
  [beta-v1.2 release](https://github.com/AryanSenthil/prometheus/releases/tag/beta-v1.2), unzip it and double-click
  `Start Prometheus.bat`. Windows warns once that it does not know the publisher, because the app is not signed.
  Without an agent you can turn the demo, play the timeline, cut sections and read the issues, but not open your own
  part: opening a file and setting a pull are done by an agent.
- **In a clone, by hand:** `./setup.bat` in PowerShell (`./setup.sh` in Git Bash), then `./run start`.
- **Build it yourself:** `./setup.bat -FromSource -WhatIf` shows what that would install (a compiler and libraries,
  about 10 GB and an hour) before anything happens.

## What was wrong with the first version

The first version is still in this repository's top folder (`start.py`, `engine/`, `viewer/`), kept for the record.
The beta does not use it. The five lines below are from its own README. Under each is what the rebuild does about
it. The boxes are for ticking once it has been seen to hold on real parts.

- [ ] **The engine is about 4,000 lines of patches on patches, and hard to change.**
  Written again from nothing in `prometheus/engine/`: 3,174 lines in 10 files. Whether it is easy to change is still
  to be judged by changing it.
- [ ] **It is slow: seconds on a simple lid, 2 minutes on a ring with six hooks, and some parts never finish.**
  Measured on this build: the lid in 0.5 s; the six-hook ring's halves and caught steel in 0.2 s, its proved ways
  out after 1.1 s. Every test part in this repository finishes. Large real parts have not been tried.
- [ ] **It checks that the mold opens by sampling points, so a small catch can slip through.**
  No sampling. Every piece is swept as a solid along its whole path, against the part and the other steel, before it
  is shown (`swarm/judge/solids.py`). Very thin grazes, near the limit it works to, are the known weak spot.
- [ ] **Clicking a face sometimes says it catches when a piece already frees it.**
  What is caught is worked out again from the solids after every decision, so steel a piece has freed leaves the
  list. The case that used to fail has not been tried by hand.
- [ ] **It needs SolidCraft installed just to cut solids.**
  Nothing to install. The libraries that cut (OpenCASCADE and Manifold) ship inside the app.

## Where things are

| | |
|---|---|
| [CLAUDE.md](CLAUDE.md) | what a tester's Claude reads: check, set up, start, open a STEP file, leave the decisions to the engineer |
| [TESTING.md](TESTING.md) | what to try, and the numbered comments |
| [prometheus/native/NEXT.md](prometheus/native/NEXT.md) | what works, what does not, what was not checked, what to build next |
| `prometheus/engine/`, `prometheus/app.py` | the engine and the tool server (Python); agents reach it through MCP or `./run` |
| `prometheus/native/` | `Prometheus.exe`, the window (C++, OpenCASCADE, Dear ImGui) |
| `prometheus/package/` | builds the zip that runs with nothing installed |
| `prometheus/tests/` | one command that says whether what the owner relies on still holds |
| `swarm/` | the judge and the hard test parts the engine is held to |
