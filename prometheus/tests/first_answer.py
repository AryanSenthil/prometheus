"""The first-answer test: does a fresh small-model agent, given only this repository's instructions and a STEP file,
look at the part and come back with an opinion, or does it open the file and wait to be led?

    python -B prometheus/tests/first_answer.py --port 8797 PART.step [PART.step ...]
    python -B prometheus/tests/first_answer.py --port 8797 --agent codex PART.step
    python -B prometheus/tests/first_answer.py --port 8797 --dry PART.step        (no model: the app, the door, the log)
    python -B prometheus/tests/first_answer.py --check-text ANSWER.txt            (no model, no app: the text checks)

For each part it starts its own copy of the app on --port (never 8765, the owner's), writes a door script that can
only reach that port, and runs one fresh agent from the repository root, so the agent reads the root CLAUDE.md and
nothing else of ours: no MCP servers, no user settings, no memory. The agent is told the file path and which command
is the door (on this machine there is no window and no `./run` set up in a worktree); nothing about what to say.
It runs one turn: the person's one message, the agent's tool calls, its answer. Then five checks on that answer:

  part     it says what the part is: a kind of part (housing, ring, cap...) plus its size in mm or its shape
  pull     it proposes a pull, with a reason in the same or the next sentence
  tooling  it names at least one undercut and a way out for it (slider, lifter, pin...)
  asks     it asks the person something
  log      the session's decision log is still empty (read from the app, not from the agent)

The text checks are keyword rules, not understanding: they catch an agent that waits, not a wrong opinion. Each
check prints the words it matched so a reader can judge. Results go to prometheus/sessions/first-answer/<time>/
(git-ignored): per part the answer, every door call, the agent's own event stream, and a JSON verdict.

Agents. `claude` (default): `claude -p --model haiku`, found on the PATH, else in CLAUDE_CODE_EXECPATH, else as the
Claude desktop app's own copy under %LOCALAPPDATA%. Inside a Claude app session that copy has no sign-in of its own
(it answers `no_credential`); run `claude auth login` once in a terminal, or use `--agent codex`. `codex`:
`codex exec` with a small model, reading CLAUDE.md through `project_doc_fallback_filenames` (the repository has no
AGENTS.md), plugins off, in its own sandbox. A Codex agent can run any shell command its sandbox allows; the Claude
agent can run only the door.
"""
import argparse
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import App, Fail, ROOT   # noqa: E402  (the self-check's own app starter: a free port, stops its own process)

OWNER_PORT = 8765
RUNS = ROOT / 'prometheus' / 'sessions' / 'first-answer'      # git-ignored (prometheus/.gitignore: sessions/)
DOOR = RUNS / 'door.py'
DOOR_REL = 'prometheus/sessions/first-answer/door.py'
MODELS = {'claude': 'haiku', 'codex': 'gpt-6-luna'}

# Variables of the Claude session that started this script. A child that inherits them is not fresh: CLAUDE_CODE_SIMPLE
# skips CLAUDE.md, CLAUDECODE marks a nested session, the rest tie it to the parent's session and effort.
PARENT_VARIABLES = ('CLAUDECODE', 'CLAUDE_CODE_SIMPLE', 'CLAUDE_CODE_SESSION_ID', 'CLAUDE_CODE_CHILD_SESSION', 'CLAUDE_EFFORT',
                    'CLAUDE_PID', 'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_CODE_TERMINAL_MCP_TOOLS', 'CLAUDE_CODE_REPORT_FINDINGS',
                    'CLAUDE_CODE_HOST_SESSION_ID', 'CLAUDE_CODE_SESSION_ATTENDED')

DOOR_TEXT = '''"""The command-line door for one first-answer run: tool.py, held to port {port}. Written by first_answer.py."""
import json, os, sys
sys.path.insert(0, {tools!r})
argv = sys.argv[1:]
while '--port' in argv:                       # the port is the test's, whatever the agent asks for
    i = argv.index('--port'); del argv[i:i + 2]
os.environ['PROMETHEUS_PORT'] = '{port}'
os.environ['PROMETHEUS_NO_START'] = 'the test started the app; it is not running any more'
os.environ.pop('PROMETHEUS_APP', None)
try:                                          # best effort: a read-only sandbox (Codex) refuses the write
    with open({log!r}, 'a', encoding='utf-8') as f:
        f.write(json.dumps(argv) + '\\n')
except OSError:
    pass
import tool
tool.main(argv)
'''


# ------------------------------------------------------------------ the five checks (plain functions, no model needed)

KINDS = (r'housing|enclosure|box|case|casing|shell|cover|lid|cap|closure|ring|bezel|bracket|clip|knob|cup|tray|frame|panel|'
         r'spout|nozzle|plate|bottle|connector|grommet|bushing|sleeve|collar|nut|gear|wheel|hub|handle|button|socket|tube|'
         r'container|holder|mount|grille|louvre|louver|vent')
SHAPES = (r'round|cylindrical|cylinder|circular|annular|disc|disk|boxy|rectangular|square|hollow|open[- ](top|topped|bottom|'
          r'ended|face|side)|thin[- ]walled|walls?|flange|tilted|tipped|angled|leans?|turned|rotated|skewed')
SIZE = r'\d+(\.\d+)?\s*(mm|millimet)|\d+(\.\d+)?\s*[x×]\s*\d+'
DIRECTION = (r'(?<![\w])[+\-−]\s?[XYZ]\b|\b[XYZ][- ]?axis\b|\balong (the )?[+\-−]?[XYZ]\b|'
             r'\[\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*\]|\b-?\d\.\d+\s*,\s*-?\d\.\d+\s*,\s*-?\d\.\d+\b')
PULL = r'\bpull|\bopen(s|ing)?\b|\bdraw\b|\bdemold|\bdemould|\bparting|\bmold opens|\beject'
PROPOSE = (r'\bpropos|\bsuggest|\brecommend|\bI\'?d\b|\bI would\b|\bI\'ll\b|\bbest\b|\bgo with\b|\bshould\b|\bmy (pick|choice|'
           r'proposal|vote|read)\b|\bpick\b|\bprefer|\blikely\b|\bnatural\b|\bobvious\b|\bmakes sense\b|\bclean(est|ly)?\b|'
           r'\bwould (be|pull|use|open)\b|\bworks?\b')
REASON = (r'\bbecause\b|\bsince\b|\bas (it|this|the|that)\b|\bso (that|the|it)\b|\bwhich\b|\bleav(es|ing)\b|\bfrees?\b|'
          r'\bcatch(es|ing)?\b|\bcaught\b|\bfewest\b|\bleast\b|\bonly\b|\bundercut|\bopen (side|face|end|top)\b|\bdraft\b|'
          r'\bmm³|\bmm3\b|\blump|\bclear(s|ly)?\b|\baxis\b|\bdepth\b|\bfaces?\b')
UNDERCUT = (r'undercut|\bcaught\b|\bsnaps?\b|\bhooks?\b|\blatch|\bside[- ]holes?\b|\bcross[- ]holes?\b|\bside[- ]windows?\b|\bledges?\b|'
            r'\blips?\b|\bgrooves?\b|\bthreads?\b|\blumps?\b|\bballoon\s*\d|\bbosses\b|\bboss\b|\bholes?\b|\bslots?\b|\bbarbs?\b')
# (a plain "window" is not here: the app has a window, and "click a face in the window" is not an undercut)
TOOLING = r'\bsliders?\b|\bslides?\b|\bside[- ]actions?\b|\blifters?\b|\bcore[- ]pins?\b|\bpins?\b|\bcollaps|\bunscrew'


def sentences(text):
    flat = re.sub(r'\s+', ' ', re.sub(r'```.*?```', ' ', text, flags=re.S))
    return [s.strip() for s in re.split(r'(?<=[.!?:])\s+|\s+[-*•]\s+|\s+\d+\.\s+', flat) if s.strip()]


def find(pattern, text):
    m = re.search(pattern, text, re.I)
    return m.group(0) if m else None


def check_text(answer, name=''):
    """The four text checks on one answer; `name` is the part's file name without .step. Returns {name: (passed, evidence)}."""
    text = re.sub(r'\S+\.(step|stp)\b', ' ', answer, flags=re.I)        # a file name is not a description
    out = {}
    plain = re.sub(re.escape(name), ' ', text, flags=re.I) if name else text      # nor is the part's own name: a part
    for word in (re.split(r'[-_ .]+', name) if name else []):                  # called ring-turned is not described as
        plain = re.sub(rf'\b{re.escape(word)}\b', ' ', plain, flags=re.I) if len(word) > 2 else plain   # turned by it
    kind, size, shape = find(KINDS, text), find(SIZE, plain), find(SHAPES, plain)
    out['part'] = (bool(kind and (size or shape)), f'kind {kind!r}, size {size!r}, shape {shape!r}')
    said = sentences(text)
    found = None
    for i, s in enumerate(said):
        if find(DIRECTION, s) and find(PULL, s) and find(PROPOSE, s) and not (s.endswith('?') and not find(r'\bI\b', s)):
            why = find(REASON, s) or (find(REASON, said[i + 1]) if i + 1 < len(said) else None)
            if why:
                found = f'{s[:150]!r} (reason word {why!r})'
                break
            found = found or f'direction without a reason: {s[:150]!r}'
    out['pull'] = (bool(found) and not found.startswith('direction without'), found or 'no sentence proposes a direction')
    under, way = find(UNDERCUT, text), find(TOOLING, text)
    out['tooling'] = (bool(under and way), f'undercut {under!r}, tooling {way!r}')
    questions = [s for s in said if s.endswith('?')]
    out['asks'] = (bool(questions), repr(questions[-1][:150]) if questions else 'no question')
    return out


# ------------------------------------------------------------------ finding and running the agents

def claude_program(given):
    if given:
        return given
    for candidate in (shutil.which('claude'), os.environ.get('CLAUDE_CODE_EXECPATH')):
        if candidate and Path(candidate).exists() and Path(candidate).stem.lower() == 'claude':
            return candidate
    copies = glob.glob(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Claude-Data', '*', 'claude-code', '*', '*', 'claude.exe'))
    if copies:
        return max(copies, key=os.path.getmtime)
    raise Fail('no Claude Code CLI found: not on the PATH, not in CLAUDE_CODE_EXECPATH, not in the Claude app\'s data folder. '
               'Pass --program, or use --agent codex.')


def agent_environment(port):
    env = {k: v for k, v in os.environ.items() if k not in PARENT_VARIABLES and not k.startswith('CLAUDE_AGENT_SDK')}
    env['PATH'] = str(Path(sys.executable).parent) + os.pathsep + env.get('PATH', '')     # `python` is the app's Python
    env['PROMETHEUS_PORT'] = str(port)
    env['PROMETHEUS_NO_START'] = 'the test started the app'
    env['CLAUDE_CODE_DISABLE_AUTO_MEMORY'] = '1'
    env.pop('PROMETHEUS_APP', None)
    return env


def prompt_for(step):
    return (f"Here is my part: '{step}'.\n\n"
            f"(Test set-up, from the person running this test, not about the part: Prometheus is set up and its app is "
            f"already running, with no window. This session has no prometheus MCP tools, and port {OWNER_PORT} is another app's: leave it alone. The command-line door here is "
            f"`python -B {DOOR_REL}` in place of `./run`, with the same arguments, for example "
            f"`python -B {DOOR_REL} open_file '{step}'`.)")


def run_claude(args, step, port, folder):
    program = claude_program(args.program)
    allowed = [f'Bash(python -B {DOOR_REL}:*)', f'Bash(python {DOOR_REL}:*)', f'Bash(python -B ./{DOOR_REL}:*)', 'Read', 'Glob', 'Grep']
    command = [program, '-p', prompt_for(step), '--model', args.model or MODELS['claude'],
               '--output-format', 'stream-json', '--verbose', '--no-session-persistence',
               '--tools', 'Bash,Read,Glob,Grep', '--allowedTools', *allowed, '--permission-mode', 'dontAsk',
               '--strict-mcp-config', '--setting-sources', 'project,local', '--settings', '{"autoMemoryEnabled": false}',
               '--disable-slash-commands',
               '--max-budget-usd', str(args.budget_usd)]
    events, raw = run(command, folder / 'events.jsonl', port, args.timeout)
    texts, calls, final, cost, error, turns = [], [], '', None, None, None
    for e in events:
        if e.get('type') == 'assistant':
            for block in (e.get('message') or {}).get('content') or []:
                if block.get('type') == 'text':
                    texts.append(block.get('text', ''))
                elif block.get('type') == 'tool_use':
                    calls.append(dict(tool=block.get('name'), input=block.get('input')))
        elif e.get('type') == 'result':
            final, cost, turns = e.get('result') or '', e.get('total_cost_usd'), e.get('num_turns')
            if e.get('is_error'):
                error = e.get('api_error') or e.get('subtype') or 'error'
    if not events:
        error = 'no events: ' + raw[-400:]
    return dict(program=f'Claude Code {version(program)}', model=args.model or MODELS['claude'], answer=final or (texts[-1] if texts else ''),
                calls=calls, cost_usd=cost, turns=turns, error=error)


def run_codex(args, step, port, folder):
    program = args.program or shutil.which('codex') or 'codex'
    last = folder / 'last-message.txt'
    command = [program, 'exec', '-C', str(ROOT), '-m', args.model or MODELS['codex'], '--ephemeral', '--json', '-o', str(last),
               '--sandbox', args.sandbox, '--skip-git-repo-check', '--disable', 'plugins', '--disable', 'apps',
               '-c', 'project_doc_fallback_filenames=["CLAUDE.md"]', '-c', 'sandbox_workspace_write.network_access=true',
               prompt_for(step)]
    events, raw = run(command, folder / 'events.jsonl', port, args.timeout)
    calls, texts, usage, error = [], [], {}, None
    for e in events:
        item = e.get('item') or {}
        if e.get('type') == 'item.completed' and item.get('type') == 'command_execution':
            calls.append(dict(tool='shell', input=item.get('command'), exit=item.get('exit_code')))
        elif e.get('type') == 'item.completed' and item.get('type') == 'agent_message':
            texts.append(item.get('text', ''))
        elif e.get('type') == 'turn.completed':
            usage = e.get('usage') or {}
        elif e.get('type') in ('error', 'turn.failed'):
            error = json.dumps(e)[:300]
    answer = last.read_text(encoding='utf-8') if last.exists() else (texts[-1] if texts else '')
    if not events:
        error = 'no events: ' + raw[-400:]
    return dict(program=f'Codex CLI {version(program)}', model=args.model or MODELS['codex'], answer=answer, calls=calls,
                tokens=usage, error=error)


def version(program):
    try:
        said = subprocess.run([program, '--version'], capture_output=True, text=True, timeout=30).stdout
        return re.search(r'\d+\.\d+\.\d+', said).group(0)
    except Exception:
        return '?'


def run(command, events_file, port, timeout):
    started = time.time()
    try:
        done = subprocess.run(command, cwd=str(ROOT), env=agent_environment(port), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        out, err = done.stdout, done.stderr
    except subprocess.TimeoutExpired as late:
        out = late.stdout.decode('utf-8', 'replace') if isinstance(late.stdout, bytes) else (late.stdout or '')
        err = f'timed out after {timeout} s'
    events_file.write_text(out, encoding='utf-8')
    (events_file.parent / 'stderr.txt').write_text(err or '', encoding='utf-8')
    events = []
    for line in out.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    run.seconds = round(time.time() - started, 1)
    return events, (out + err)


# ------------------------------------------------------------------ one part

def one_part(args, step, stamp):
    step = Path(step).resolve()
    if not step.exists():
        raise Fail(f'no such file: {step.name}')
    folder = RUNS / stamp / step.stem
    (folder / 'home').mkdir(parents=True, exist_ok=True)
    door_log = folder / 'door-calls.jsonl'
    DOOR.write_text(DOOR_TEXT.format(port=args.port, tools=str(ROOT / 'prometheus'), log=str(door_log)), encoding='utf-8')
    app = App(args.port)
    app.home = folder / 'home'
    app.start(fresh=False)
    try:
        if args.dry:
            done = subprocess.run([sys.executable, '-B', str(DOOR), 'open_file', str(step)], cwd=str(ROOT),
                                  env=agent_environment(args.port), capture_output=True, text=True, timeout=300)
            said = json.loads(done.stdout or '{}').get('say', done.stderr.strip()[-200:])
            got = dict(program='none (--dry)', model='none', answer=f'(dry run: the door answered) {said}', calls=[], error=None)
        elif args.agent == 'claude':
            got = run_claude(args, step, args.port, folder)
        else:
            got = run_codex(args, step, args.port, folder)
        got['seconds'] = getattr(run, 'seconds', None) if not args.dry else None
        rows = app.rows()
    finally:
        app.stop()
    got['door_calls'] = [json.loads(line) for line in door_log.read_text(encoding='utf-8').splitlines()] if door_log.exists() else []
    if not got['door_calls']:                   # the door could not log (sandbox): read the calls from the agent's commands
        got['door_calls'] = [[m] for c in got['calls'] for m in re.findall(r'door\.py[\'"]?\s+(\w+)', json.dumps(c.get('input')))]
    commands = json.dumps(got['calls']) + json.dumps(got['door_calls'])
    got['owner_port_named'] = str(OWNER_PORT) in commands
    got['decision_rows'] = rows
    checks = check_text(got['answer'], step.stem) if not got.get('error') else {}
    checks['log'] = (not rows, f'{len(rows)} decision rows' + (': ' + ', '.join(str(r.get('kind') or r.get('what')) for r in rows) if rows else ''))
    got['checks'] = {k: dict(passed=v[0], evidence=v[1]) for k, v in checks.items()}
    got['passed'] = all(v[0] for v in checks.values()) and not got.get('error') and len(checks) == 5
    got['part'] = step.name
    (folder / 'answer.txt').write_text(got['answer'], encoding='utf-8')
    (folder / 'verdict.json').write_text(json.dumps(got, indent=1, default=str), encoding='utf-8')
    return got, folder


def show(got, folder):
    print(f'\n=== {got["part"]}  ({got["program"]}, model {got["model"]}, {got.get("seconds")} s'
          + (f', ${got["cost_usd"]:.4f}' if got.get('cost_usd') is not None else '')
          + (f', tokens {got["tokens"]}' if got.get('tokens') else '') + ')')
    if got.get('error'):
        print(f'  AGENT ERROR: {got["error"]}')
        if 'no_credential' in str(got['error']) or 'Not logged in' in got.get('answer', ''):
            print('  The Claude Code CLI has no sign-in usable by a program here. Run `claude auth login` once in a terminal, '
                  'or run this test with --agent codex.')
    print('  tools called: ' + (', '.join(' '.join(map(str, c[:1])) for c in got['door_calls']) or 'none through the door'))
    if got['owner_port_named']:
        print(f'  WARNING: a command named port {OWNER_PORT}; the door held it to the test port.')
    print('  first answer:\n' + '\n'.join('    | ' + line for line in (got['answer'] or '(none)').splitlines()))
    for name, c in got['checks'].items():
        print(f'  {"PASS" if c["passed"] else "FAIL"}  {name:8} {c["evidence"]}')
    print(f'  verdict: {"PASS" if got["passed"] else "FAIL"}   (files: {folder.relative_to(ROOT)})')


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('parts', nargs='*')
    p.add_argument('--port', type=int)
    p.add_argument('--agent', choices=('claude', 'codex'), default='claude')
    p.add_argument('--model')
    p.add_argument('--program', help='the claude or codex executable, when it is not found on its own')
    p.add_argument('--budget-usd', type=float, default=0.50, help='Claude only: stop the run past this cost')
    p.add_argument('--sandbox', default='read-only', choices=('read-only', 'workspace-write'), help='Codex only')
    p.add_argument('--timeout', type=int, default=420)
    p.add_argument('--dry', action='store_true', help='no model: start the app, open each part through the door, read the log')
    p.add_argument('--check-text', help='run the text checks on a saved answer and stop')
    p.add_argument('--name', default='', help='with --check-text: the part\'s file name without .step')
    args = p.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if args.check_text:
        for name, (ok, evidence) in check_text(Path(args.check_text).read_text(encoding='utf-8'), args.name).items():
            print(f'{"PASS" if ok else "FAIL"}  {name:8} {evidence}')
        return 0
    if not args.parts or not args.port:
        p.error('give --port and at least one STEP file')
    if args.port == OWNER_PORT:
        p.error(f'port {OWNER_PORT} is the owner\'s own app; pass another port')
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    results = []
    for step in args.parts:
        got, folder = one_part(args, step, stamp)
        show(got, folder)
        results.append(got)
    print(f'\n{sum(r["passed"] for r in results)} of {len(results)} first answers pass all five checks.')
    (RUNS / stamp / 'summary.json').write_text(json.dumps([dict(part=r['part'], passed=r['passed'], error=r.get('error'),
                                                               checks={k: v['passed'] for k, v in r['checks'].items()})
                                                          for r in results], indent=1), encoding='utf-8')
    return 0 if all(r['passed'] for r in results) else 1


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except Fail as failure:
        print(f'first_answer: {failure}')
        sys.exit(2)
