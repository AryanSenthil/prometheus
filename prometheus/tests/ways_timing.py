"""Time the deferred ways search the way engine-ways-deferred does it, and say which way a 'partial' came about.

    python -B prometheus/tests/ways_timing.py RUNS BUDGETS [odd|z|both] [--load N --mask HEX]

For each run and pull: the default build, the ways=False build, then engine.ways() at each budget (seconds, comma
separated, e.g. 8,120). One JSON line each: build times, ways() time and status, ways found, scores left null, and
whether the worker was still alive afterwards (alive: the worker said 'partial' itself; dead: it was stopped at the
deadline and its last checkpoint was used). --load N --mask HEX (Windows): pin this process to the CPU mask (the
engine worker inherits it) and keep N busy loops on the same mask while it runs. Plain Python, nothing to install.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def pin(mask):
    import ctypes
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    if not k.SetProcessAffinityMask(k.GetCurrentProcess(), mask):
        sys.exit(f'could not pin to mask {mask:x}')


def main(argv):
    load, mask = 0, None
    if '--load' in argv:
        i = argv.index('--load')
        load = int(argv[i + 1])
        del argv[i:i + 2]
    if '--mask' in argv:
        i = argv.index('--mask')
        mask = int(argv[i + 1], 16)
        del argv[i:i + 2]
    runs, budgets = int(argv[0]), [float(x) for x in argv[1].split(',')]
    which = argv[2] if len(argv) > 2 else 'odd'
    if mask is not None:
        pin(mask)
    loops = [subprocess.Popen([sys.executable, '-B', '-c', 'while True: pass']) for _ in range(load)]
    try:
        run(runs, budgets, which, load, mask)
    finally:
        for p in loops:
            p.kill()


def run(runs, budgets, which, load, mask):
    import numpy as np
    import checks_engine as ce
    eng = ce.engine()
    pulls = {'z': ('box +Z', [0, 0, 1]), 'odd': ('box odd pull', [0.2, -0.5, 0.84])}
    chosen = [pulls['z'], pulls['odd']] if which == 'both' else [pulls[which]]
    b = ce.box()
    print(json.dumps(dict(load=load, mask=None if mask is None else f'{mask:x}')), flush=True)
    cut = lambda built: sum(eng.TIMEOUT in (c.get('note') or '') for c in built['caught'])
    for n in range(runs):
        for label, direction in chosen:
            pull = (np.array(direction, float) / np.linalg.norm(direction)).tolist()
            for budget in budgets:
                t = time.perf_counter(); slow = eng.build(b.tri, pull, []); slow_s = time.perf_counter() - t
                t = time.perf_counter(); fast = eng.build(b.tri, pull, [], ways=False); fast_s = time.perf_counter() - t
                pid = fast.get('_ways', (None,))[0]
                t = time.perf_counter(); later = eng.ways(fast, budget=budget); ways_s = time.perf_counter() - t
                with eng._lock:
                    alive = any(w.proc.pid == pid and w.alive() for w in eng._every)
                print(json.dumps(dict(
                    run=n, pull=label, budget=budget, default_build_s=round(slow_s, 2), fast_build_s=round(fast_s, 2),
                    builds_cut=cut(slow) + cut(fast), lumps=len(fast['caught']), ways_s=round(ways_s, 2),
                    status=later['status'], ways=sum(len(v) for v in later['ways'].values()),
                    null_scores=sum((v or {}).get('value') is None for v in later['scores'].values()),
                    worker_alive_after=alive)), flush=True)


if __name__ == '__main__':
    main(sys.argv[1:])
