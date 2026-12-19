"""Put the feedback folder in one zip beside it, and show the zip. Called by "Send feedback.bat".

    python -B prometheus/package/feedback.py

Sends nothing: the tester sends the zip by their own hand (e-mail, chat, a shared drive).
"""
import datetime
import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FEEDBACK = ROOT / 'feedback'


def main():
    sys.stdout.reconfigure(encoding='utf-8')     # piped (Git Bash, Claude Code) it is cp1252: a path with ł would crash
    files = sorted(p for p in FEEDBACK.rglob('*') if p.is_file() and not p.name.startswith('.')) if FEEDBACK.is_dir() else []   # .last-number is the tool's own counter
    notes = [p for p in files if p.suffix.lower() == '.md']
    if not notes:
        print('There is no comment yet, so there is nothing to send.')
        print('Tell Claude "add a comment", or press C (the Comment button) in the window; each comment is saved in the folder "feedback".')
        return
    target = ROOT / f'Prometheus-feedback-{datetime.date.today().isoformat()}.zip'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, Path('feedback') / p.relative_to(FEEDBACK))
    pictures = sum(1 for p in files if p.suffix.lower() in ('.jpg', '.jpeg', '.png'))
    print(f'{len(notes)} comment{"s" if len(notes) != 1 else ""} and {pictures} picture{"s" if pictures != 1 else ""} '
          f'are in {target.name}. It is here: {target.resolve()}')
    print('Send that file back by e-mail or chat. Nothing was sent by this program.')
    if os.environ.get('PROMETHEUS_NO_EXPLORER') != '1':
        subprocess.Popen(['explorer', f'/select,{target}'])


if __name__ == '__main__':
    main()
