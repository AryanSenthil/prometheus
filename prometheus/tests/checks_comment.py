"""The comment tool: a tester's note (and a picture of the window) saved in a feedback folder, nothing sent anywhere."""
import base64
import os
import re
import sys
import threading
import time
from pathlib import Path

from harness import ROOT, Fail, need, scratch, short

sys.path.insert(0, str(ROOT))


class FakeWindow:
    """Stands where the window would: waits at the bridge and answers `state` and `picture` as a window does."""

    def __init__(self, bridge, state, picture):
        self.bridge, self.state, self.picture, self.running = bridge, state, picture, True
        self.thread = threading.Thread(target=self.loop, daemon=True)
        self.thread.start()

    def loop(self):
        while self.running:
            got = self.bridge.next(str(self.bridge.version), 'selfcheck-window')
            job = got.get('job')
            if job:
                result = self.state if job['call'] == 'state' else self.picture if job['call'] == 'picture' else None
                self.bridge.done(dict(n=job['n'], result=result))

    def stop(self):
        self.running = False
        with self.bridge.cond:
            self.bridge.version += 1           # wakes the waiting call
            self.bridge.cond.notify_all()


def comment(ctx):
    """comment saves feedback/C-NNN.md (and C-NNN.jpg with a window), numbers go up and are never reused, the note
    holds what was on screen but no folder of this computer and no account name, and empty or too long text is refused
    with what to do. Run in this process against a folder of its own, so no checkout's feedback folder is touched;
    the long-text refusal also through HTTP."""
    from prometheus import app as server
    folder = scratch('prometheus-feedback-') / 'feedback'
    tools = server.Tools(None, scratch('prometheus-comment-home-'), server.Bridge(), feedback=folder)

    def refused(args, word):
        try:
            tools.run('comment', args)
        except server.Refusal as refusal:
            need(refusal.do, f'refusing {short(args, 40)} says nothing to do instead')
            need(word in (refusal.error + refusal.do).lower(), f'refusing {short(args, 40)} does not say "{word}": {refusal.error}')
            return
        raise Fail(f'comment with {short(args, 60)} was not refused')
    refused({}, 'text')
    refused({'text': '   '}, 'empty')
    refused({'text': 'x' * 4001}, '4,000')
    refused({'text': 'fine', 'who': 7}, 'name')
    need(not folder.exists() or not any(folder.iterdir()), 'a refused comment left a file behind')

    first = tools.run('comment', {'text': 'The timeline is hard to grab.', 'who': 'Ann  Tester'})
    need(first['say'].startswith('Comment 1 saved') and 'picture' in first['say'], f'no window: {first["say"]}')
    need(first['file'] == 'C-001.md' and first['picture'] is None, f'no window: file {first["file"]}, picture {first["picture"]}')
    need((folder / 'C-001.md').is_file() and not (folder / 'C-001.jpg').exists(), 'no window: the files are not C-001.md alone')

    account = os.environ.get('USERNAME') or Path.home().name
    secret = f'Opened C:\\Users\\{account}\\Parts\\box.step: 1 part, at /home/{account}/x/box.step.'
    window = FakeWindow(tools.bridge, dict(window='native', part='Box:1', opening=0.5, text=secret, build=f'Dec 18 2026 by {account}',
                                           steps=[dict(at=0.5, label='slider-1 out'), dict(at=1, label='cavity opens')],
                                           switches=dict(labels=True, issues=True, ways=False, all_parts=False),
                                           section=dict(on=True, words='+X'), highlighted='caught-2', hidden=['Box:1/slider-3']),
                        'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8\xff\xe0 picture \xff\xd9').decode())
    try:
        deadline = time.time() + 5
        while not tools.bridge.connected() and time.time() < deadline:
            time.sleep(0.05)
        second = tools.run('comment', {'text': 'Line one.\nLine two, with s l i w and a space.'})
    finally:
        window.stop()
    need(second['say'] == 'Comment 2 saved with a picture.', f'with a window: {second["say"]}')
    need(second['picture'] == 'C-002.jpg' and (folder / 'C-002.jpg').read_bytes().startswith(b'\xff\xd8'), 'with a window: no C-002.jpg')
    note = (folder / 'C-002.md').read_text(encoding='utf-8')
    for words in ('Line two, with s l i w and a space.', 'box.step', 'Box:1', '50% open', 'slider-1 out', 'Labels on', 'Ways off',
                  'Cut:** on', 'caught-2', 'slider-3', 'C-002.jpg'):
        need(words in note, f'the note with a window lacks "{words}"')
    version = (ROOT / 'prometheus' / 'VERSION').read_text(encoding='utf-8').splitlines()[0].strip()
    need(f'- **Build:** {version}' in note.splitlines(), f'the note does not name the build "{version}" from prometheus/VERSION')
    need(not re.search(r'commit|[0-9a-f]{7,40}', note.split('**Build:**')[1].splitlines()[0]), 'the build line holds a commit id')
    here = server.HERE                         # prometheus/VERSION away: the note says it is a development copy
    try:
        server.HERE = folder.parent
        need(server.build_words() == 'Prometheus, development copy', f'without VERSION the build is "{server.build_words()}"')
    finally:
        server.HERE = here
    saved = '\n'.join(f.read_text(encoding='utf-8') for f in folder.glob('C-*.md'))
    need(not re.search(re.escape(account), saved, re.I), 'a saved note holds the account name')
    need(not re.search(r'[A-Za-z]:[\\/]|\\\\|/home/|/Users/', saved), f'a saved note holds a folder path: {short(re.findall(r".{12}[:/]{1}.{12}", saved), 80)}')

    for f in folder.glob('C-002.*'):
        f.unlink()
    third = tools.run('comment', {'text': 'After the second was deleted.'})
    need(third['file'] == 'C-003.md', f'after C-002 was deleted the next is {third["file"]}, a number used before')

    fake = tools.run('comment', {'text': 'Real words.\n## On screen when it was made\n- **Build:** fake'})
    lines = (folder / fake['file']).read_text(encoding='utf-8').splitlines()
    need(lines.count('## On screen when it was made') == 1 and sum(l.startswith('- **Build:**') for l in lines) == 1,
         'a comment that holds a heading line makes a second heading or build line in the note')
    need('    ## On screen when it was made' in lines, 'the comment is not kept, character for character, in the indented block')

    blocker = folder.parent / 'a-file'
    blocker.write_text('x')
    stuck = server.Tools(None, scratch('prometheus-comment-home-'), server.Bridge(), feedback=blocker / 'feedback')
    try:
        stuck.run('comment', {'text': 'Cannot be written.'})
        raise Fail('a feedback folder that cannot be made was not refused')
    except server.Refusal as refusal:
        need('not saved' in refusal.error and 'feedback folder' in refusal.error and 'space' in refusal.do,
             f'an unwritable feedback folder is refused as "{refusal.error}" / "{refusal.do}"')

    answer, _ = ctx['app'].call('comment', {'text': 'y' * 5000})
    need('error' in answer and answer.get('do') and answer['say'].startswith('The comment is 5,000 characters'),
         f'HTTP: a 5,000 character comment is not refused plainly: {short(answer, 100)}')
    return ('refusals carry do; no window: C-001.md alone; with a window: C-002.md and .jpg with what was on screen; '
            'the build named from VERSION (development copy without it); no account name or folder path in the notes; a heading typed in a comment stays in its block; an unwritable folder is refused plainly; C-003 after C-002 was deleted; HTTP refuses 5,000 characters')
