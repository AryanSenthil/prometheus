"""Door 2: one tool call from the command line. Forwards to the app, and starts the app if it is not running.

    python -B prometheus/tool.py <tool> ['<json arguments>'] [--port 8765]
    python -B prometheus/tool.py --list

Prints the app's JSON answer. A picture's image data is left out of the print; the file path is in the answer.
The port can also be set with the environment variable PROMETHEUS_PORT.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent


def port_from(argv):
    if '--port' in argv:
        i = argv.index('--port')
        port = argv[i + 1]
        del argv[i:i + 2]
        return int(port)
    return int(os.environ.get('PROMETHEUS_PORT', '8765'))


def ask(port, path, body=None, timeout=330):
    """GET (body None) or POST JSON to the app. Returns the decoded answer."""
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data,
                                     headers={'Content-Type': 'application/json'} if data is not None else {})
    with urllib.request.urlopen(request, timeout=timeout) as answer:
        return json.loads(answer.read())


def ensure_app(port):
    """Make sure the app answers on the port. Start it, detached, if nothing does."""
    try:
        ask(port, '/tools', timeout=1.5)
        return
    except (urllib.error.URLError, OSError, ValueError):
        pass
    log = HERE / 'sessions' / f'app-{port}.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    flags = 0
    if os.name == 'nt':
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    with open(log, 'ab') as out:
        command = [sys.executable, '-B', str(HERE / 'app.py'), '--port', str(port)]
        try:      # leave the caller's job, so the app outlives the door that started it
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, close_fds=True,
                             creationflags=flags | (0x01000000 if os.name == 'nt' else 0))
        except OSError:
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, close_fds=True, creationflags=flags)
    deadline = time.time() + 20
    while time.time() < deadline:
        time.sleep(0.2)
        try:
            ask(port, '/tools', timeout=1.5)
            return
        except (urllib.error.URLError, OSError, ValueError):
            pass
    raise SystemExit(f'The app did not start on port {port}; see {log}.')


def main(argv):
    port = port_from(argv)
    if not argv:
        raise SystemExit(__doc__)
    ensure_app(port)
    if argv[0] == '--list':
        for t in ask(port, '/tools')['tools']:
            print(f"{t['name']:12} {t['description']}")
        return
    try:
        args = json.loads(argv[1]) if len(argv) > 1 else {}
    except ValueError:
        raise SystemExit('The arguments must be JSON, for example \'{"direction": [0, 0, 1]}\'.')
    answer = ask(port, f'/tool/{argv[0]}', args)
    if 'image' in answer:
        answer['image'] = f"<{len(answer['image'])} characters of JPEG data>"
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(answer, indent=1, ensure_ascii=False))
    if 'error' in answer:
        sys.exit(1)


if __name__ == '__main__':
    main(sys.argv[1:])
