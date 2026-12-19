"""What only the merged build has: one branch's output reaching another branch's answers (build round 3, job integrate).

merge-piece-note, on the synthetic housing (prometheus/tests/parts/housing.step):
- the quick mold's lump names are counted by kind in the app's words (quick-engine first named them 'snap ledge 4';
  since the polish they are 'snap ledge' with the number in `n`, as CONTRACT.md section 2 shows);
- a half's note from the exact engine (job graze: a graze, or mesh dust left out) reaches the build answer that every
  door gives, not only mold.json."""
from harness import ROOT, need, short

HOUSING = ROOT / 'prometheus' / 'tests' / 'parts' / 'housing.step'
DUST = 'left out of the mold'


def piece_note(ctx):
    app = ctx['app']
    need(HOUSING.is_file(), f'{HOUSING.name} is missing from prometheus/tests/parts/')
    opened = app.tool('open_file', {'path': str(HOUSING)})
    need('error' not in opened, f'open_file refused {HOUSING.name}: {short(opened.get("say"))}')

    # the quick mold's names, counted by kind
    tried = app.tool('try', {'pull': [0, 0, 1]})
    need('error' not in tried and tried.get('recorded') is False, f'try at +Z: {short(tried.get("say"))}')
    need('snap ledge' in tried['say'] and 'undercuts' not in tried['say'],
         f'try does not name the kinds of lump (snap ledges): {short(tried["say"], 300)}')

    # the cavity's note reaches the build answer
    answer = app.tool('set_pull', {'direction': [0, 0, 1], 'why': 'self-check: a half\'s note in the answer'})
    need('error' not in answer, f'set_pull refused: {short(answer.get("say"))}')
    if answer.get('build_status') == 'checking':
        answer = app.tool('wait_build', {'seconds': 120})
    cavity = next((p for p in answer.get('pieces') or [] if p.get('role') == 'cavity'), None)
    need(cavity is not None, f'the build answer has no cavity piece: {short(answer.get("say"))}')
    need(DUST in (cavity.get('note') or ''), f'the cavity in the answer has no note of the dust left out: {short(cavity)}')
    mold = app.get('/result/mold.json')
    entry = next(p for p in mold['parts'] if p['name'] == mold['current'])
    stored = next(p for p in entry['pieces'] if p['role'] == 'cavity')
    need(stored.get('note') == cavity['note'], f'mold.json and the answer give the cavity different notes: {short(stored.get("note"))}')
    return f'try names the kinds ({short(tried["say"], 90)}); the cavity\'s note reaches set_pull\'s answer: "{short(cavity["note"], 90)}"'
