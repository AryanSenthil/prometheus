"""Round 4, job t-selfcheck: the self-check itself. What run.py and harness.py start must be gone when they are done,
however they end, and the runner's own answers (--list, --only, exit codes, a taken port) must hold.

Every process is found from the process tree (a Windows process snapshot), never from the harness's own bookkeeping,
so a check fails when the harness forgets a process. Every process a check starts is stopped by its id."""
import ctypes
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from harness import EXAMPLES, ROOT, App, Fail, need, short

RUN = ROOT / 'prometheus' / 'tests' / 'run.py'
BIG = EXAMPLES / 'housing-big.step'
GONE_WITHIN_S = 15        # what stops must be gone by then (it takes well under a second when it works)


# ------------------------------------------------------------------ the process tree, read from Windows

class _Entry(ctypes.Structure):
    _fields_ = [('size', ctypes.c_uint32), ('usage', ctypes.c_uint32), ('pid', ctypes.c_uint32), ('heap', ctypes.c_size_t),
                ('module', ctypes.c_uint32), ('threads', ctypes.c_uint32), ('parent', ctypes.c_uint32),
                ('priority', ctypes.c_long), ('flags', ctypes.c_uint32), ('exe', ctypes.c_wchar * 260)]


def processes():
    """{pid: (parent pid, exe name)} of every process now (empty elsewhere than Windows)."""
    if os.name != 'nt':
        return {}
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Entry)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    snapshot = k.CreateToolhelp32Snapshot(0x2, 0)                  # TH32CS_SNAPPROCESS
    found, entry = {}, _Entry()
    entry.size = ctypes.sizeof(entry)
    ok = k.Process32FirstW(snapshot, ctypes.byref(entry))
    while ok:
        found[entry.pid] = (entry.parent, entry.exe)
        ok = k.Process32NextW(snapshot, ctypes.byref(entry))
    k.CloseHandle(snapshot)
    return found


def tree(pid):
    """{pid: exe} of the process and all its descendants alive now (console hosts left out)."""
    table = processes()
    found = {pid} if pid in table else set()
    grew = True
    while grew:
        grew = False
        for child, (parent, _) in table.items():
            if parent in found and child not in found:
                found.add(child)
                grew = True
    return {p: table[p][1] for p in found if table[p][1].lower() != 'conhost.exe'}


def alive(pids):
    """Those of `pids` still running (a pid reused by another program meanwhile would count too; within seconds that
    does not happen in practice)."""
    table = processes()
    return {p: table[p][1] for p in pids if p in table}


def stop_pids(pids):
    """Stop processes this check started, by id."""
    for pid in pids:
        subprocess.run(['taskkill', '/F', '/PID', str(pid)], capture_output=True)


def answers(port):
    probe = socket.socket()
    probe.settimeout(0.5)
    try:
        return probe.connect_ex(('127.0.0.1', port)) == 0
    finally:
        probe.close()


def wait_until(test, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if test():
            return True
        time.sleep(0.2)
    return test()


# ------------------------------------------------------------------ the checks

def stop_mid_build(ctx):
    """An app stopped while its engine worker is busy is gone with all its processes, and its home folder with it.
    Old harness: Popen.terminate() stopped the venv launcher and app.py, the engine workers ran on (until their build
    or ways search next wrote to the dead pipe), kept app.log open and wrote a traceback into it, so the home folder
    stayed in %TEMP% after every run (rmtree with ignore_errors said nothing)."""
    need(os.name == 'nt', 'this check reads the Windows process tree')
    need(BIG.is_file(), f'{BIG.name} is missing from examples/')
    shared = ctx['app']
    shared.cleanup()                     # run.py starts the shared app again for the next check that needs it
    app = App(shared.port, extra=['--budget', '2'])
    started = set()
    try:
        app.start()
        opened = app.tool('open_file', {'path': str(BIG)})
        need('error' not in opened, f'open_file refused {BIG.name}: {short(opened.get("say"))}')
        pulled = app.tool('set_pull', {'direction': [0, 0, 1], 'why': 'self-check: stop mid-build'})
        need(pulled.get('build_status') == 'checking', f'set_pull did not leave the build running: {short(pulled.get("say"))}')
        family = tree(app.process.pid)
        started = set(family)
        workers = [p for p, exe in family.items() if p != app.process.pid]
        need(len(family) >= 3, f'the app tree has {len(family)} processes mid-build; expected the app and an engine worker: {family}')
        home = app.home
        app.cleanup()
        wait_until(lambda: not alive(started), GONE_WITHIN_S)
        left = alive(started)
        need(not left, f'{len(left)} of the {len(family)} processes of a stopped app still run {GONE_WITHIN_S} s later: {left}')
        if home.exists():
            raise Fail(f'the stopped app\'s home folder is still there: {sorted(p.name for p in home.iterdir())}')
        return (f'an app stopped mid-build ({len(family)} processes: the app and {len(workers)} under it, engine workers '
                f'included) is gone with all of them, and its home folder is removed')
    finally:
        app.cleanup()
        stop_pids(alive(started))
