"""Engine checks, judged by the strict judge (swarm/judge/strict.py). The engine is called the way the judge's own
scoreboard calls it (`python -m prometheus.engine job out`, one process per case) for the nine and the twelve, and
in this process for the decisions."""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from harness import BOX, RING, ROOT, Z, Fail, box_walls, need, scratch, short

OFFICIAL = ROOT / 'swarm' / 'parts' / 'cases.json'
HARD = ROOT / 'swarm' / 'hard-parts' / 'hard-f' / 'cases.json'
ENGINE_REPORT = ROOT / 'prometheus' / 'reports' / 'engine.md'
# Used only when the table in engine.md cannot be read (the check says so in its line).
BASELINE = {'Official halves': 15348.6, 'Official guess': 0.0, 'Hard halves': 23227.5, 'Hard guess': 1000.0}
CAUGHT_TOLERANCE = 1.0          # mm3 on a total; the report is rounded to 0.1 and the engine is deterministic
CASE_WORKERS = 3                # cases built and judged at once
CASE_SECONDS = 300              # one case may not take longer than the judge's own limit
DEFERRED_WAYS_SECONDS = 120     # ceiling for each build and ways() in ways_deferred: the check proves what the
                                # finished search gives, not that it finishes inside the interactive budget

_strict = None
_engine = None


def strict():
    global _strict
    if _strict is None:
        path = ROOT / 'swarm' / 'judge' / 'strict.py'
        sys.path.insert(0, str(path.parent))
        spec = importlib.util.spec_from_file_location('strict_judge', path)
        _strict = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_strict)
    return _strict


def engine():
    global _engine
    if _engine is None:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from prometheus import engine as module
        _engine = module
    return _engine


def baseline(label):
    """The caught total in prometheus/reports/engine.md for a row like 'Official halves'; (number, where it came from)."""
    try:
        for line in ENGINE_REPORT.read_text(encoding='utf-8').splitlines():
            cells = [c.strip() for c in line.strip().strip('|').split('|')]
            if len(cells) >= 3 and cells[0] == label:
                return float(cells[2].replace(',', '')), 'engine.md'
    except (OSError, ValueError):
        pass
    return BASELINE[label], 'built-in copy of engine.md'


def problems_of(verdict):
    found = list(verdict.get('problems') or [])
    for part in verdict.get('parts', []):
        found += part.get('problems', [])
    return found


# ------------------------------------------------------------------ nine official and twelve hard

def run_cases(cases_file, count, guess, label):
    """Build `count` cases (all when None) as the scoreboard does, judge each with the strict judge, and return the
    number judged and the caught total. Fails on the first case the judge refuses."""
    judge = strict()
    cases = json.loads(Path(cases_file).read_text(encoding='utf-8'))
    cases = cases if count is None else cases[:count]
    need(cases, f'{cases_file} lists no cases')
    work = scratch('prometheus-cases-')

    def one(case):
        """Build one case in its own process, judge it; returns (caught mm3, failure text or None)."""
        out = work / case['name']
        out.mkdir(parents=True)
        job = {'step': str((Path(cases_file).parent / case['step']).resolve()), 'parts': case['parts']}
        (out / 'job.json').write_text(json.dumps(job))
        env = dict(os.environ, PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get('PYTHONPATH', ''))
        env.pop('PROMETHEUS_GUESS', None)
        if guess:
            env['PROMETHEUS_GUESS'] = '1'
        try:
            done = subprocess.run([sys.executable, '-B', '-m', 'prometheus.engine', str(out / 'job.json'), str(out)], cwd=str(ROOT),
                                  env=env, capture_output=True, text=True, timeout=CASE_SECONDS)
        except subprocess.TimeoutExpired:
            return 0.0, f"{case['name']}: no result in {CASE_SECONDS} s"
        if done.returncode:
            tail = (done.stderr or done.stdout).strip().splitlines()[-1:] or ['']
            return 0.0, f"{case['name']}: build failed: {tail[0][:120]}"
        verdict = judge.check(out, job)
        caught = sum(p.get('caught_mm3', 0) for p in verdict.get('parts', []))
        if not verdict.get('ok'):
            return caught, f"{case['name']}: strict judge refused: {short('; '.join(map(str, problems_of(verdict))), 140)}"
        return caught, None

    with ThreadPoolExecutor(max_workers=CASE_WORKERS) as pool:      # the builds are separate processes; the judge is numpy and manifold
        results = list(pool.map(one, cases))
    failures = [text for _, text in results if text]
    caught_total = sum(c for c, _ in results)
    need(not failures, f'{len(failures)} of {len(cases)} cases failed: ' + ' | '.join(failures[:2]))
    return len(cases), round(caught_total, 1)


def cases_check(cases_file, row, guess, full):
    count, total = run_cases(cases_file, None if full else 3, guess, row)
    if not full:
        return f'{count} cases pass strict; caught {total} mm3 (totals are compared in full mode)'
    expected, source = baseline(row)
    need(abs(total - expected) <= CAUGHT_TOLERANCE, f'{count} cases pass strict but caught {total} mm3, {source} says {expected} mm3 for "{row}"')
    return f'{count}/{count} strict pass; caught {total} mm3 = {source} {expected}'


def official_halves(ctx):
    return cases_check(OFFICIAL, 'Official halves', False, ctx['full'])


def official_guess(ctx):
    return cases_check(OFFICIAL, 'Official guess', True, ctx['full'])


def hard_halves(ctx):
    return cases_check(HARD, 'Hard halves', False, ctx['full'])


def hard_guess(ctx):
    return cases_check(HARD, 'Hard guess', True, ctx['full'])


# ------------------------------------------------------------------ decisions on the box

class Box:
    """The box example read once: its triangles, faces and the four outer walls found from geometry alone."""
    def __init__(self):
        solid = engine().read(BOX)[0]
        self.tri, self.faces = solid['tri'], solid['faces']
        self.walls = box_walls(self.faces)
        need(len(self.walls) == 4, f'found {len(self.walls)} outer walls on the box, expected 4 (faces {self.walls})')
        self.plain = [dict(id=f'w{n}', kind='slider', faces=[i], dir=self.faces[i]['normal']) for n, i in enumerate(self.walls, 1)]

    def build(self, decisions, **more):
        built = engine().build(self.tri, Z, decisions, **more)
        entry = engine().save(built, scratch('prometheus-build-'), 'box')
        return built, entry

    def judge(self, decisions, pull=Z):
        """Build the decisions, save, and strict-judge the result as the one part of a job that carries them."""
        folder = scratch('prometheus-judge-')
        built = engine().build(self.tri, pull, decisions)
        saved = engine().save(built, folder, 'box')
        (folder / 'mold.json').write_text(json.dumps(dict(format='prometheus-mold-3', engine='prometheus', parts=[saved])))
        job = dict(step=str(BOX), parts=[dict(solid=0, name='box', pull=pull, decisions=decisions)])
        return strict().check(folder, job), saved


_box = None


def box():
    global _box
    if _box is None:
        _box = Box()
    return _box


def caught_mm3(entry):
    return round(sum(c['mm3'] for c in entry['caught']), 1)


def order_of(entry):
    return {p['name']: p.get('step') for p in entry['pieces']}


def wall_sliders(ctx):
    """Four chosen wall sliders, added one at a time; every build is judged. Catches: a slider the judge refuses
    (bite, overlap, unfilled block), a build that fails, a wall that is not formed."""
    b = box()
    done = []
    notes = []
    for n, row in enumerate(b.plain, 1):
        done.append(row)
        verdict, entry = b.judge(list(done))
        need(verdict.get('ok'), f'strict refuses the box with {n} wall slider(s): {short("; ".join(map(str, problems_of(verdict))), 150)}')
        made = [r for r in entry['decisions'] if r.get('made')]
        need(len(made) == n, f'{n} wall sliders asked, {len(made)} made: {short([r.get("note") for r in entry["decisions"] if not r.get("made")])}')
        formed = entry['decisions'][-1].get('formed_mm2', 0)
        need(formed > 0.9 * entry['decisions'][-1].get('asked_mm2', 1), f'wall {n} forms {formed} of {entry["decisions"][-1].get("asked_mm2")} mm2')
        notes.append(f'{formed:.0f}')
    return f'1..4 sliders strict pass each; last caught {caught_mm3(entry)} mm3; formed mm2 {"/".join(notes)}'


def cavity_step(ctx):
    """A cavity step that works, and one refused with the last proved order kept. Catches: a step that is not
    applied, a refused step that still changes the order or leaves the engine unable to build, a step that breaks strict."""
    b = box()
    ok = b.plain + [dict(id='o1', kind='order', piece='cavity', step=1)]
    verdict, entry = b.judge(ok)
    need(verdict.get('ok'), f'strict refuses cavity at step 1: {short("; ".join(map(str, problems_of(verdict))), 150)}')
    need(order_of(entry).get('cavity') == 1, f'cavity step asked 1, the piece says {order_of(entry).get("cavity")}')
    need(entry['decisions'][-1].get('made'), 'the cavity step 1 decision is not marked made')
    # walls at step 2: cavity 3 proves, then cavity 1 is refused and 3 must stay
    numbered = [dict(d, step=2) for d in b.plain]
    first = numbered + [dict(id='o1', kind='order', piece='cavity', step=3)]
    refused = first + [dict(id='o2', kind='order', piece='cavity', step=1)]
    verdict, entry = b.judge(first)
    need(verdict.get('ok') and order_of(entry).get('cavity') == 3, f'walls at 2 and cavity at 3 should prove; cavity step is {order_of(entry).get("cavity")}')
    verdict, entry = b.judge(refused)
    last = entry['decisions'][-1]
    need(last.get('made') is False and last.get('note'), f'cavity at 1 before walls at 2 should be refused with a reason, got made={last.get("made")}')
    need(order_of(entry).get('cavity') == 3, f'after the refusal the cavity step is {order_of(entry).get("cavity")}, the last proved order was 3')
    need(verdict.get('ok'), f'strict refuses the mold left after the refusal: {short("; ".join(map(str, problems_of(verdict))), 150)}')
    return f'cavity 1 strict pass; cavity 1 refused ("{short(last["note"], 70)}"), order stays at 3'


def names_hold(ctx):
    """Names given on decisions hold, the rest take the lowest free number, a wrong or taken name is refused, and the
    names do not shift when a decision is left out. Catches: renaming on rebuild, a duplicate name, a name accepted
    for the wrong kind."""
    b = box()
    named = [dict(b.plain[0], name='slider-3'), dict(b.plain[1], name='slider-1'), b.plain[2], b.plain[3]]
    _, entry = b.build(named)
    got = {r['id']: r['piece'] for r in entry['decisions']}
    need(got == {'w1': 'slider-3', 'w2': 'slider-1', 'w3': 'slider-2', 'w4': 'slider-4'}, f'names given 3,1 then automatic: {got}')
    _, entry = b.build([named[0], named[2], named[3]])                      # the second decision is left out
    got = {r['id']: r['piece'] for r in entry['decisions']}
    need(got['w1'] == 'slider-3', f'a given name moved when another decision was left out: {got}')
    need(sorted(got.values()) == ['slider-1', 'slider-2', 'slider-3'], f'automatic names after leaving one out: {got}')
    _, entry = b.build([dict(b.plain[0], name='slider-2'), dict(b.plain[1], name='slider-2')])
    made = [r['made'] for r in entry['decisions']]
    need(made == [True, False], f'a name taken twice should be refused the second time, made={made}')
    _, entry = b.build([dict(b.plain[0], name='lifter-1')])
    need(entry['decisions'][-1]['made'] is False, 'a slider named "lifter-1" was accepted')
    _, entry = b.build([dict(b.plain[0], name='slider-01')])
    need(entry['decisions'][-1]['made'] is False, 'the name "slider-01" (leading zero) was accepted')
    return 'given names hold across a left-out decision; duplicate, wrong-kind and malformed names refused'


def way_decision(lump, way, n):
    return dict(id=f'h{n}', kind=way['kind'], at=lump['at'], dir=way['dir'], **({'step_mm': way['step_mm']} if way.get('step_mm') else {}))


def ways_deferred(ctx):
    """ways=False gives the same lumps as the default (and no ways); ways() then gives every way the default build
    gave, and each way taken as a decision frees what it says and passes strict. Catches: a fast build that differs
    from the default, an empty ways(), a way that frees less than it says or breaks strict when taken.
    Every build and ways() here gets DEFERRED_WAYS_SECONDS, not the engine's interactive budget: on a loaded machine the
    odd pull's search and scores take longer than 8 s and ways() then says 'partial' by design (reports/ways.md).
    The line gives each pull's ways() time and says when it went over the interactive budget."""
    import inspect
    import numpy as np
    interactive = inspect.signature(engine().ways).parameters['budget'].default
    b = box()
    results = []
    tried = 0
    for label, direction in (('box +Z', Z), ('box odd pull', [0.2, -0.5, 0.84])):
        pull = (np.array(direction, float) / np.linalg.norm(direction)).tolist()
        began = time.perf_counter()
        slow = engine().build(b.tri, pull, [], budget=DEFERRED_WAYS_SECONDS)
        fast = engine().build(b.tri, pull, [], ways=False, budget=DEFERRED_WAYS_SECONDS)
        builds = time.perf_counter() - began
        for name, built in (('default', slow), ('ways=False', fast)):
            cut = [c['name'] for c in built['caught'] if engine().TIMEOUT in (c.get('note') or '')]
            need(not cut, f'{label}: the {name} build was cut by the clock after {builds:.1f} s '
                          f'(ceiling {DEFERRED_WAYS_SECONDS} s) at {cut[:2]}')
        key = lambda built: [(c['name'], round(c['mm3'], 3), [round(x, 3) for x in c['at']]) for c in built['caught']]
        need(key(slow) == key(fast), f'{label}: ways=False gives different lumps: {key(fast)} against {key(slow)}')
        need(not any(c.get('ways') for c in fast['caught']), f'{label}: a ways=False build already carries ways')
        began = time.perf_counter()
        later = engine().ways(fast, budget=DEFERRED_WAYS_SECONDS)
        elapsed = time.perf_counter() - began
        need(later['status'] == 'complete',
             f'{label}: ways() status is {later["status"]} after {elapsed:.1f} s (ceiling {DEFERRED_WAYS_SECONDS} s)')
        sig = lambda w: (w['kind'], tuple(round(v, 3) for v in w['dir']))
        offered = 0
        for c in slow['caught']:
            have = {sig(w) for w in later['ways'].get(c['name'], [])}
            missing = [sig(w) for w in c.get('ways') or [] if sig(w) not in have]
            need(not missing, f'{label}: ways() lacks {missing[:1]} that the default build offers for {c["name"]}')
            offered += len(c.get('ways') or [])
        over = f', over the {interactive:g} s interactive budget' if elapsed > interactive else ''
        result = (f'{label} {len(slow["caught"])} lumps, {offered} default offers all in ways(), '
                  f'complete in {elapsed:.1f} s{over}')
        # replay: every way on +Z, the first way of the first three lumps on the odd pull (judging an odd pull is slow)
        if label != 'box +Z' and not ctx['full']:
            results.append(f'{result} (replay in full mode only)')
            continue
        for c in fast['caught'][: (None if label == 'box +Z' and ctx['full'] else 1 if label == 'box +Z' else 3)]:
            ways = later['ways'].get(c['name']) or []
            need(ways, f'{label}: ways() offers no way for {c["name"]}')
            for way in (ways if label == 'box +Z' else ways[:1]):
                verdict, entry = b.judge([way_decision(c, way, 1)], pull)
                row = entry['decisions'][-1]
                need(row.get('made'), f'{label} {c["name"]}: a {way["kind"]} along {[round(v, 2) for v in way["dir"]]} is not made: {short(row.get("note"))}')
                need(row.get('freed_mm3', 0) >= way['frees_mm3'] - 0.5,
                     f'{label} {c["name"]}: way says it frees {way["frees_mm3"]:.1f} mm3, the build freed {row.get("freed_mm3")}')
                need(verdict.get('ok'), f'{label} {c["name"]}: strict refuses the mold with that way: {short("; ".join(map(str, problems_of(verdict))), 140)}')
                tried += 1
        results.append(result)
    return f'{"; ".join(results)}; same lumps; {tried} ways replayed, freed as claimed, strict pass'
