"""Coordinator's own test: pulls nobody designed the parts for. python offpull.py <engine-folder>"""
import json, subprocess, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'base/swarm/judge'))
import judge
engine = Path(sys.argv[1]).resolve()
ex = ROOT / 'base/examples'
parts = {'lid': 'lid-45-degrees.step', 'spout': 'angled-spout.step', 'skew': 'skew-sliders.step', 'ring': 'six-hook-ring.step'}
pulls = [[1, 0, 0], [0, 1, 0], [0, 0, -1], [1, 1, 1], [0.2, -0.5, 0.84], [-0.6, 0.3, 0.74]]
ok = n = 0; caught = 0.0; times = []
for name, f in parts.items():
    for i, p in enumerate(pulls):
        p = (np.array(p, float) / np.linalg.norm(p)).tolist()
        out = ROOT / 'offpull-out' / engine.name / f'{name}-{i}'
        out.mkdir(parents=True, exist_ok=True)
        for old in out.rglob('*'):
            if old.is_file(): old.unlink()
        job = out / 'job.json'
        job.write_text(json.dumps({'step': str(ex / f), 'parts': [{'solid': 0, 'name': name, 'pull': p}]}))
        t = time.perf_counter(); n += 1
        try:
            done = subprocess.run(['cmd', '/c', str(engine / 'build.cmd'), str(job), str(out)], cwd=engine, capture_output=True, text=True, timeout=120)
            s = time.perf_counter() - t
            r = judge.check(out) if done.returncode == 0 else {'ok': False, 'problems': ['build failed'], 'parts': []}
        except subprocess.TimeoutExpired:
            s = 120; r = {'ok': False, 'problems': ['over 120 s'], 'parts': []}
        except Exception as e:
            s = time.perf_counter() - t; r = {'ok': False, 'problems': ['judge error ' + repr(e)[:80]], 'parts': []}
        times.append(s); ok += bool(r['ok'])
        c = sum(q.get('caught_mm3', 0) for q in r['parts']); caught += c if r['ok'] else 0
        pr = r.get('problems', []) + [x for q in r['parts'] for x in q.get('problems', [])]
        print(f"{'PASS' if r['ok'] else 'FAIL'} {name}-{i} {s:6.1f}s caught {c:9.1f} pieces {[q.get('pieces') for q in r['parts']]} {pr[:2]}", flush=True)
print(f"\n{ok}/{n} pass | caught (passing only) {caught:.0f} mm3 | median {sorted(times)[n//2]:.1f} s | slowest {max(times):.1f} s")
