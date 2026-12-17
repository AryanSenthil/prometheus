"""timed.py: run one step under a time stop and a memory stop (Windows, standard library only).

    timed.py [--seconds 120] [--mem-gb 4] [--log FILE] -- PROGRAM [ARGS...]

Tells a light step from a heavy one. A step that is stopped is prepared as a job for the second computer.
Last lines on stdout (at most 3): `<status> | <s> s | <peak> GB | exit <code> | <mechanism>`, then for a stop the
sentence "Stopped at the limit: split this step into smaller steps, or prepare it as a job." and the log path when there is one.
Exit: the child's own code when it finished, 124 over time, 125 over memory, 2 usage.
Mechanism: a Windows Job Object (kill on close, job memory limit, peak job memory); if the child cannot be put in
a job, polling and killing the process tree ("polling").
"""
import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes

MAX_SECONDS = 600.0
MAX_GB = 16.0
GB = 1024 ** 3
STOP_SENTENCE = "Stopped at the limit: split this step into smaller steps, or prepare it as a job."
USAGE = "usage: timed.py [--seconds 120] [--mem-gb 4] [--log FILE] -- PROGRAM [ARGS...]"

JobObjectExtendedLimitInformation = 9
JOB_OBJECT_LIMIT_JOB_MEMORY = 0x200
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
PROCESS_ALL_ACCESS = 0x1F0FFF
TH32CS_SNAPPROCESS = 2


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class BASIC_LIMIT(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD)]


class EXT_LIMIT(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", BASIC_LIMIT), ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_char * 260)]


class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


def _k32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
    k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
                                            wintypes.LPVOID]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k.Process32First.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
    k.Process32Next.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32)]
    k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    return k


class Job:
    """A Job Object with a memory limit slightly above the stop point (a backstop for the polling)."""

    def __init__(self, k, limit_bytes):
        self.k = k
        self.h = k.CreateJobObjectW(None, None)
        if not self.h:
            raise OSError("CreateJobObject failed")
        info = EXT_LIMIT()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_JOB_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        info.JobMemoryLimit = int(limit_bytes * 1.05) + (64 << 20)
        if not k.SetInformationJobObject(self.h, JobObjectExtendedLimitInformation, ctypes.byref(info),
                                         ctypes.sizeof(info)):
            raise OSError("SetInformationJobObject failed")

    def add(self, proc):
        hp = self.k.OpenProcess(PROCESS_ALL_ACCESS, False, proc._handle and proc.pid)
        if not hp:
            raise OSError("OpenProcess failed")
        try:
            if not self.k.AssignProcessToJobObject(self.h, hp):
                raise OSError("AssignProcessToJobObject failed")
        finally:
            self.k.CloseHandle(hp)

    def peak(self):
        info = EXT_LIMIT()
        if not self.k.QueryInformationJobObject(self.h, JobObjectExtendedLimitInformation, ctypes.byref(info),
                                                ctypes.sizeof(info), None):
            return 0
        return int(info.PeakJobMemoryUsed)

    def kill(self):
        self.k.TerminateJobObject(self.h, 1)

    def close(self):
        self.k.CloseHandle(self.h)


class Poller:
    """Fallback: sum the private memory of the child and its descendants; kill the tree with taskkill."""

    def __init__(self, k, pid):
        self.k, self.pid, self.max = k, pid, 0

    def _tree(self):
        snap = self.k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        pairs = {}
        e = PROCESSENTRY32()
        e.dwSize = ctypes.sizeof(e)
        ok = self.k.Process32First(snap, ctypes.byref(e))
        while ok:
            pairs[e.th32ProcessID] = e.th32ParentProcessID
            ok = self.k.Process32Next(snap, ctypes.byref(e))
        self.k.CloseHandle(snap)
        tree, grew = {self.pid}, True
        while grew:
            grew = False
            for p, par in pairs.items():
                if par in tree and p not in tree:
                    tree.add(p)
                    grew = True
        return tree

    def peak(self):
        total = 0
        for pid in self._tree():
            h = self.k.OpenProcess(0x1000 | 0x0400, False, pid)  # QUERY_LIMITED | QUERY
            if not h:
                continue
            c = PMC()
            c.cb = ctypes.sizeof(c)
            if self.k.K32GetProcessMemoryInfo(h, ctypes.byref(c), c.cb):
                total += c.PagefileUsage
            self.k.CloseHandle(h)
        self.max = max(self.max, total)
        return self.max

    def kill(self):
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(self.pid)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)

    def close(self):
        pass


def _limit(text, top, name):
    try:
        v = float(text)
    except ValueError:
        v = 0.0
    if not v > 0 or v != v:
        raise ValueError(f"{name} must be a positive number")
    if v > top:
        raise ValueError(f"{name} above {top:g} is refused: this tool tells a light step from a heavy one")
    return v


def parse(argv):
    if "--" not in argv:
        raise ValueError("no '--' before the program")
    i = argv.index("--")
    opts, prog = argv[:i], argv[i + 1:]
    # a program given as a relative path (also with forward slashes) is started by its full path:
    # CreateProcess does not find "folder/python.exe" from the working folder
    if prog and not os.path.isabs(prog[0]) and os.path.isfile(prog[0]):
        prog = [os.path.abspath(prog[0])] + prog[1:]
    if not prog:
        raise ValueError("no program after '--'")
    seconds, gb, log = 120.0, 4.0, None
    j = 0
    while j < len(opts):
        o = opts[j]
        if o not in ("--seconds", "--mem-gb", "--log") or j + 1 >= len(opts):
            raise ValueError(f"unknown or incomplete option {o}")
        v = opts[j + 1]
        if o == "--seconds":
            seconds = _limit(v, MAX_SECONDS, "--seconds")
        elif o == "--mem-gb":
            gb = _limit(v, MAX_GB, "--mem-gb")
        else:
            log = v
        j += 2
    return seconds, gb, log, prog


def run(seconds, gb, log, prog):
    k = _k32()
    limit = gb * GB
    out = open(log, "wb") if log else None
    t0 = time.time()
    try:
        proc = subprocess.Popen(prog, stdout=out, stderr=subprocess.STDOUT if out else None, cwd=os.getcwd())
    except OSError as e:
        if out:
            out.close()
        print(f"failed | 0.0 s | 0.00 GB | exit 127 | could not start: {e}")
        return 127
    mech = "job-object"
    try:
        mon = Job(k, limit)
        mon.add(proc)
    except OSError:
        mech = "polling"
        mon = Poller(k, proc.pid)
    stop = None
    while True:
        if proc.poll() is not None:
            break
        peak = mon.peak()
        if peak > limit:
            stop = "over-memory"
        elif time.time() - t0 > seconds:
            stop = "over-time"
        if stop:
            mon.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            break
        time.sleep(0.05)
    peak = max(mon.peak(), 0)
    if stop is None and peak > limit:
        stop = "over-memory"  # the job backstop stopped it before the next poll
    mon.kill()  # nothing the child started may outlive it
    mon.close()
    if out:
        out.close()
    secs = time.time() - t0
    code = proc.returncode
    if stop:
        status, rc = stop, (124 if stop == "over-time" else 125)
    else:
        status, rc = ("ok" if code == 0 else "failed"), code
    print(f"{status} | {secs:.1f} s | {peak / GB:.2f} GB | exit {code} | {mech}")
    if stop:
        print(STOP_SENTENCE)
        if log:
            print(f"log: {log}")
    sys.stdout.flush()
    return rc


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        seconds, gb, log, prog = parse(argv)
    except ValueError as e:
        print(f"refused: {e}\n{USAGE}")
        return 2
    return run(seconds, gb, log, prog)


if __name__ == "__main__":
    sys.exit(main())
