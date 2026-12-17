"""Start the local app, opening a prepared result or building a STEP."""
import argparse
import json
from pathlib import Path
import subprocess
import urllib.request
import sys
import os
sys.dont_write_bytecode=True
from app import MoldApp, PYTHON
from prepare import ROOT, confined


def open_window(port):
    browser=Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    profile=confined(ROOT/'runtime/browser',False);profile.mkdir(parents=True,exist_ok=True)
    if browser.exists():
        subprocess.Popen([str(browser),'--user-data-dir='+str(profile),'--no-first-run',
                          '--disable-background-networking','--disable-component-update','--disable-sync',
                          '--disable-extensions','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost',
                          f'http://127.0.0.1:{port}'],cwd=ROOT,
                         env=dict(os.environ,TEMP=str(profile),TMP=str(profile)),
                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    else:print('No bundled browser launcher found; open the printed local URL.',flush=True)


def already_running(port):
    """A second double-click opens another window on the running app, not a second server."""
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/state',timeout=2) as reply:return 'revision' in json.load(reply)
    except (OSError,ValueError):return False


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('part_or_result',nargs='?',default='results/six-hook-ring');p.add_argument('--port',type=int,default=8793)
    p.add_argument('--pull',nargs=3,type=float)
    p.add_argument('--no-browser',action='store_true',help='Serve only; print the local URL')
    a=p.parse_args();path=confined(a.part_or_result)
    if path.is_file() and not a.pull:p.error('A STEP requires --pull X Y Z; choose its opening direction explicitly')
    if already_running(a.port):
        print('The app is already running.',flush=True)
        if not a.no_browser:open_window(a.port)
        return
    server=MoldApp(('127.0.0.1',a.port))
    if path.is_dir():
        server.command('/open',dict(dir=path.relative_to(ROOT).as_posix()))
    else:server.command('/build',dict(part=path.relative_to(ROOT).as_posix(),pull=a.pull))
    print(f'Open http://127.0.0.1:{server.server_port} in a browser.',flush=True)
    if not a.no_browser:
        open_window(server.server_port)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__=='__main__':main()
