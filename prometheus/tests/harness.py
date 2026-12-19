"""Shared pieces for the self-check: paths, a Check that can fail, and a private copy of the app on a spare port.
Plain standard library; nothing to install."""
import http.client
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]            # the folder that holds prometheus/, swarm/ and examples/
EXAMPLES = ROOT / 'examples'
BOX = EXAMPLES / 'skew-sliders.step'                  # the one example the checks name (a box with skew holes)
RING = EXAMPLES / 'six-hook-ring.step'                # the second example (a ring with six hook lumps)
Z = [0, 0, 1]
PORT = 8774                                           # set by run.py from --port


TEMP = []      # temporary folders made by the checks; run.py removes them at the end


def scratch(prefix):
    folder = Path(tempfile.mkdtemp(prefix=prefix))
    TEMP.append(folder)
    return folder


class Fail(Exception):
    """A check failed; the message is the one fact that did not hold."""


def need(condition, fact):
    if not condition:
        raise Fail(fact)


def short(value, limit=160):
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit - 3] + '...'


# ------------------------------------------------------------------ the app on a spare port

class App:
    """Starts `prometheus/app.py --port N --home <fresh temporary folder>` and stops exactly that process. `extra` are
    more app options, such as ['--budget', '2'] for a check that needs a shorter answer time."""

    def __init__(self, port, extra=()):
        self.port = port
        self.extra = [str(a) for a in extra]
        self.home = None
        self.process = None
        self.log = None

    def start(self, fresh=True):
        if self.process and self.process.poll() is None:
            raise RuntimeError('already running')
        if fresh or not self.home:
            self.home = Path(tempfile.mkdtemp(prefix='prometheus-selfcheck-'))
        probe = socket.socket()
        probe.settimeout(0.3)
        busy = probe.connect_ex(('127.0.0.1', self.port)) == 0
        probe.close()
        if busy:
            raise Fail(f'port {self.port} already answers; something else is using it (the check never takes over a port)')
        self.log = open(self.home / 'app.log', 'ab')
        self.process = subprocess.Popen([sys.executable, '-B', str(ROOT / 'prometheus' / 'app.py'), '--port', str(self.port), '--home', str(self.home)] + self.extra,
                                        cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT)
        deadline = time.time() + 40
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise Fail(f'the app exited with code {self.process.returncode} while starting; see {self.home / "app.log"}')
            try:
                socket.create_connection(('127.0.0.1', self.port), timeout=0.3).close()
                return
            except OSError:
                time.sleep(0.1)
        self.stop()
        raise Fail('the app did not listen within 40 s')

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=10)
        self.process = None
        if self.log:
            self.log.close()
            self.log = None

    def restart(self):
        self.stop()
        time.sleep(0.4)
        self.start(fresh=False)

    def cleanup(self):
        self.stop()
        if self.home:
            shutil.rmtree(self.home, ignore_errors=True)

    # -- calls
    def call(self, name, args=None, timeout=240):
        """POST /tool/<name>. Returns (answer, seconds). A refusal (HTTP error) still returns its JSON."""
        started = time.perf_counter()
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}/tool/{name}', data=json.dumps(args or {}).encode(),
                                         headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as answer:
                body = json.loads(answer.read())
        except urllib.error.HTTPError as error:
            body = json.loads(error.read() or b'{}')
        return body, time.perf_counter() - started

    def get(self, path, timeout=60):
        with urllib.request.urlopen(f'http://127.0.0.1:{self.port}{path}', timeout=timeout) as answer:
            return json.loads(answer.read())

    def raw(self, method, path, headers=None, body=None, host=None):
        """One raw HTTP request. Returns (status, headers as a dict, body bytes)."""
        connection = http.client.HTTPConnection(host or '127.0.0.1', self.port, timeout=30)
        connection.request(method, path, body=body, headers=headers or {})
        answer = connection.getresponse()
        data = answer.read()
        result = (answer.status, {k.lower(): v for k, v in answer.getheaders()}, data)
        connection.close()
        return result

    def tool(self, name, args=None, timeout=240):
        body, seconds = self.call(name, args, timeout)
        return body

    def pieces(self):
        return [p['name'] for p in self.tool('view').get('pieces', [])]

    def rows(self):
        body = self.tool('decisions')
        return body.get('rows') or body.get('decisions') or []


# ------------------------------------------------------------------ the box's outer walls, found from geometry alone

def box_walls(faces):
    """Indices of the large flat faces square to Z that nothing of the same facing stands outside of (outer walls)."""
    import numpy as np
    flat = [(i, f) for i, f in enumerate(faces) if f['kind'] == 'plane' and abs(np.dot(f['normal'], Z)) < 0.01 and f['area'] > 500]
    walls = []
    for i, f in flat:
        n = np.array(f['normal'])
        reach = float(np.dot(f['centre'], n))
        if all(reach >= float(np.dot(g['centre'], n)) - 1e-6 for _, g in flat if np.dot(g['normal'], n) > 0.99):
            walls.append(i)
    return walls
