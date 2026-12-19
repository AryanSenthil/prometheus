"""Round 4 checks of setup, run and the package (job t-setup). Plain standard library; none needs the app."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

from harness import ROOT, need, scratch


def release_agrees(ctx):
    """The version name a tester sees agrees everywhere (prometheus/VERSION, release.json, the zip and piece names,
    README's and CLAUDE.md's titles, setup.sh's own line), and the pieces in prometheus/package/download join to the
    bytes and SHA-256 that release.json names (what setup checks)."""
    name = (ROOT / 'prometheus' / 'VERSION').read_text(encoding='utf-8').strip()
    release = json.loads((ROOT / 'prometheus' / 'package' / 'release.json').read_text(encoding='utf-8'))
    need(release['name'] == name, f'release.json says {release["name"]!r}, VERSION says {name!r}')
    need(release['zip'] == name.replace(' ', '-') + '.zip', f'release.json names the zip {release["zip"]!r}')
    for title_file in ('README.md', 'CLAUDE.md'):
        first = (ROOT / title_file).read_text(encoding='utf-8').splitlines()[0]
        need(name in first, f'{title_file} begins {first!r}, not with {name!r}')
    setup_sh = (ROOT / 'setup.sh').read_text(encoding='utf-8')
    said = re.findall(r'Prometheus beta v[0-9.]+', setup_sh)
    need(said and all(s == name for s in said), f'setup.sh says {said}, VERSION says {name!r}')
    pieces = release.get('pieces') or []
    need(pieces and all(p.startswith(release['zip'] + '.') for p in pieces), f'release.json pieces {pieces}')
    digest, size = hashlib.sha256(), 0
    for p in pieces:
        path = ROOT / 'prometheus' / 'package' / 'download' / p
        need(path.is_file(), f'piece {p} is missing from prometheus/package/download')
        data = path.read_bytes()
        digest.update(data)
        size += len(data)
    need(size == release['bytes'], f'the pieces hold {size} bytes, release.json says {release["bytes"]}')
    need(digest.hexdigest() == release['sha256'].lower(), 'the joined pieces do not have the SHA-256 in release.json')
    return f'{name} in VERSION, release.json, README, CLAUDE.md, setup.sh; {len(pieces)} pieces, {size:,} bytes, SHA-256 right'


def feedback_non_ascii(ctx):
    """./run feedback in a folder whose path has a letter outside cp1252 (C:\\Users\\Michał\\...), with its output piped
    and no PYTHONIOENCODING, as in Claude Code's Bash tool: it makes the zip and prints its path exactly (UTF-8), and
    with no comment it says so. Before the fix it crashed with UnicodeEncodeError after making the zip."""
    folder = scratch('r4-feedback-') / 'Kopie \u0142 \u00fc'
    (folder / 'prometheus' / 'package').mkdir(parents=True)
    shutil.copy2(ROOT / 'prometheus' / 'package' / 'feedback.py', folder / 'prometheus' / 'package' / 'feedback.py')
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONIOENCODING', 'PYTHONUTF8')}
    env['PROMETHEUS_NO_EXPLORER'] = '1'

    def run():
        r = subprocess.run([sys.executable, '-B', str(folder / 'prometheus' / 'package' / 'feedback.py')], env=env,
                           capture_output=True, timeout=60)
        return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')

    code, out, err = run()
    need(code == 0 and 'There is no comment yet' in out, f'with no comment: exit {code}, {(out + err)[-200:]!r}')
    (folder / 'feedback').mkdir()
    (folder / 'feedback' / 'C-001.md').write_text('a comment\n', encoding='utf-8')
    code, out, err = run()
    zips = list(folder.glob('Prometheus-feedback-*.zip'))
    need(len(zips) == 1, f'{len(zips)} feedback zips made')
    need(code == 0, f'exit {code} with one comment: {err.strip().splitlines()[-1] if err.strip() else out[-200:]!r}')
    need(str(zips[0].resolve()) in out, f'the printed path is not the zip\'s: {out[-200:]!r}')
    return "no comment: said so; one comment: zip made, its path printed exactly from a folder named with a Polish l-stroke and a u-umlaut"
