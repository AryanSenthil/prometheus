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


# ------------------------------------------------------------------ a process and everything it starts

class Job:
    """A program started inside a Windows job object, so that it and every process it starts (the app's engine
    workers, a window's tool server) can be stopped together, and are stopped when this Python ends, however it ends
    (a kill included: the job is made with KILL_ON_JOB_CLOSE). The program is started suspended and let go only once
    it is in the job, so nothing it starts can slip out. Elsewhere than Windows it is a plain Popen."""

    def __init__(self, args, **popen):
        self.handle = None
        if os.name != 'nt':
            self.process = subprocess.Popen(args, **popen)
            return
        import ctypes
        from ctypes import wintypes
        k = self.k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.OpenProcess.restype = k.OpenThread.restype = k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = k.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.CloseHandle.argtypes = k.ResumeThread.argtypes = [wintypes.HANDLE]

        class Basic(ctypes.Structure):
            _fields_ = [('user_time', ctypes.c_int64), ('job_time', ctypes.c_int64), ('flags', wintypes.DWORD),
                        ('min_ws', ctypes.c_size_t), ('max_ws', ctypes.c_size_t), ('processes', wintypes.DWORD),
                        ('affinity', ctypes.c_size_t), ('priority', wintypes.DWORD), ('scheduling', wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [('basic', Basic), ('io', ctypes.c_uint64 * 6), ('process_memory', ctypes.c_size_t),
                        ('job_memory', ctypes.c_size_t), ('peak_process', ctypes.c_size_t), ('peak_job', ctypes.c_size_t)]

        class Thread(ctypes.Structure):
            _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('thread', wintypes.DWORD),
                        ('owner', wintypes.DWORD), ('base', ctypes.c_long), ('delta', ctypes.c_long), ('flags', wintypes.DWORD)]

        k.Thread32First.argtypes = k.Thread32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(Thread)]
        k.ResumeThread.restype = wintypes.DWORD
        self.ctypes = ctypes
        handle = k.CreateJobObjectW(None, None)
        limits = Extended()
        limits.basic.flags = 0x2000                      # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if handle and k.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            self.handle = handle
        elif handle:
            k.CloseHandle(handle)
        flags = popen.pop('creationflags', 0)
        if not self.handle:
            self.process = subprocess.Popen(args, creationflags=flags, **popen)
            return
        self.process = subprocess.Popen(args, creationflags=flags | 0x4, **popen)                  # CREATE_SUSPENDED
        opened = k.OpenProcess(0x0100 | 0x0001, False, self.process.pid)          # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        if not (opened and k.AssignProcessToJobObject(self.handle, opened)):
            k.CloseHandle(self.handle)
            self.handle = None
        if opened:
            k.CloseHandle(opened)
        if not self._wake(Thread):                       # never leave it asleep: start it again the plain way
            self.process.kill()
            self.process.wait()
            self.close()
            self.process = subprocess.Popen(args, creationflags=flags, **popen)

    def _wake(self, Thread):
        """Resume the suspended program's one thread; False when that could not be done."""
        k, ctypes = self.k, self.ctypes
        snapshot = k.CreateToolhelp32Snapshot(0x4, 0)                              # TH32CS_SNAPTHREAD
        if not snapshot or snapshot == ctypes.c_void_p(-1).value:
            return False
        woken, entry = 0, Thread()
        entry.size = ctypes.sizeof(entry)
        ok = k.Thread32First(snapshot, ctypes.byref(entry))
        while ok:
            if entry.owner == self.process.pid:
                thread = k.OpenThread(0x0002, False, entry.thread)                  # THREAD_SUSPEND_RESUME
                if thread:
                    woken += k.ResumeThread(thread) != 0xFFFFFFFF
                    k.CloseHandle(thread)
            ok = k.Thread32Next(snapshot, ctypes.byref(entry))
        k.CloseHandle(snapshot)
        return woken > 0

    def pids(self):
        """The processes in the job now (empty elsewhere than Windows)."""
        if not self.handle:
            return []
        ctypes = self.ctypes

        class Listed(ctypes.Structure):
            _fields_ = [('assigned', ctypes.c_uint32), ('listed', ctypes.c_uint32), ('ids', ctypes.c_size_t * 256)]
        found = Listed()
        self.k.QueryInformationJobObject(self.handle, 3, ctypes.byref(found), ctypes.sizeof(found), None)
        return list(found.ids[:found.listed])

    def stop(self, wait=15):
        """Stop the program and everything it started; True when all of it is gone within `wait` s."""
        if self.handle:
            self.k.TerminateJobObject(self.handle, 1)
        elif self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            self.process.kill()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                return False
        deadline = time.time() + wait
        while self.pids() and time.time() < deadline:
            time.sleep(0.1)
        return not self.pids()

    def close(self):
        """Let go of the job; with KILL_ON_JOB_CLOSE this stops whatever is still in it."""
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None


# ------------------------------------------------------------------ the app on a spare port

class App:
    """Starts `prometheus/app.py --port N --home <fresh temporary folder>` and stops exactly that process. `extra` are
    more app options, such as ['--budget', '2'] for a check that needs a shorter answer time."""

    def __init__(self, port, extra=()):
        self.port = port
        self.extra = [str(a) for a in extra]
        self.home = None
        self.process = None
        self.job = None
        self.log = None

    def start(self, fresh=True):
        if self.process and self.process.poll() is None:
            raise RuntimeError('already running')
        probe = socket.socket()
        probe.settimeout(0.3)
        busy = probe.connect_ex(('127.0.0.1', self.port)) == 0
        probe.close()
        if busy:
            raise Fail(f'port {self.port} already answers; something else is using it (the check never takes over a port)')
        if fresh or not self.home:
            self.home = Path(tempfile.mkdtemp(prefix='prometheus-selfcheck-'))
        self.log = open(self.home / 'app.log', 'ab')
        # in a job: stopping the app stops its engine workers too, and they all stop if run.py is killed
        self.job = Job([sys.executable, '-B', str(ROOT / 'prometheus' / 'app.py'), '--port', str(self.port), '--home', str(self.home)] + self.extra,
                       cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=self.log, stderr=subprocess.STDOUT)
        self.process = self.job.process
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
        if self.job:                    # the app and every engine worker it started, so none holds the home folder
            self.job.stop(wait=20)
            self.job.close()
            self.job = None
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
        for _ in range(20):             # Windows lets go of a stopped process's files a moment after it is gone
            if not self.home or not self.home.exists():
                break
            shutil.rmtree(self.home, ignore_errors=True)
            time.sleep(0.25)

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
