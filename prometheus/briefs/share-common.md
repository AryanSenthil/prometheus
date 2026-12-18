# Sharing the app: rules both jobs follow

The owner wants to give Prometheus to other people and get their comments back. The people who receive it have a
Windows PC with Claude Code and little else: often no compiler and no Python. The build is called
"Prometheus beta v1.2"; the name lives in `prometheus/VERSION`. Two jobs build what
that needs, each in its own folder:

- **package**: a folder that runs by double-click on a PC with nothing installed, and a zip of it.
- **comment**: a Comment button in the app and a `comment` tool, which save a note and a picture to send back.
- **setup** (added later): `setup.ps1` and `CLAUDE.md`, so a tester's Claude checks what is there, sets up what is
  missing and opens the STEP file it is told about. See `share-setup.md`.

Read first: `TESTING.md`, `prometheus/native/NEXT.md`, `prometheus/native/README.md`, `prometheus/TOOLS.md`.

## What the two jobs agree on

- **The shared folder** has the repository's own shape, so the exe finds the tool server as it does today:

      Prometheus\
        Start Prometheus.bat   Open the box.bat   Open the end cap.bat   Send feedback.bat
        READ ME FIRST.txt      CLAUDE.md          LICENSES.txt       licenses\
        prometheus\            the tool server, engine, window files, demo parts and sessions
        prometheus\native\build\Prometheus.exe and its DLLs
        python\                a Python that needs no install, with the packages
        sessions\              made on first run
        feedback\              made by the first comment

- **Comments are saved in `feedback\`, beside the `prometheus` folder** (in a checkout: `feedback/` in the repository
  folder; the package job adds it to `.gitignore`). One comment is `C-001.md` and, with a picture, `C-001.jpg`.
- Nothing either job builds sends anything anywhere. The tester sends the feedback folder by their own hand.

## Rules

- Stay in your own folder (the worktree you were given). Change no other folder.
- Install nothing and download nothing. Everything needed is already on this computer.
- Nothing leaves this computer.
- **Never write this computer's account name, or an absolute path of this computer, into any file you add or change
  in the repository or put in the shared folder.** Write paths from the repository folder (`prometheus\native\...`).
  The repository is public.
- Never use port 8765 (the owner's running app) and never the `mcp__prometheus__*` tools. Never run
  `prometheus\native\start-prometheus.bat`. Running `prometheus/app.py` without `--port` uses 8765, so always pass
  `--port`. Your ports are in your job brief.
- Stop only programs you started, by process id. Check at the end that your ports are free.
- No git commit and no push. Do not weaken or edit the self-check or the judge to make something pass.
- Port the approved look; do not redesign. Plain words in everything a person reads.
- Nothing unproved is written as working. Write your report early and keep it true:
  `prometheus/reports/share-<job>.md`, with what works (the command and what came back), what does not, what you
  did not check, and every file you changed outside your own area and why.
- Use the project's Python for everything Python (`.venv\Scripts\python.exe`, in a folder above the worktree), and
  `prometheus\native\build.bat` to build the exe (it finds the libraries by itself).
