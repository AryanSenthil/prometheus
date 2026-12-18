"""Make the folder to share, from the checkout this file is in: dist\\<name>\\ and dist\\<name, dashes for spaces>.zip,
where the name is the one line of prometheus\\VERSION (for example dist\\Prometheus beta v1.2\\ and
dist\\Prometheus-beta-v1.2.zip).

    .venv\\Scripts\\python.exe -B prometheus\\package\\make.py [--no-build] [--out DIR]

--out DIR writes the folder, the zip and release.json into DIR instead of dist\\ (for test builds).

Run it with the project's Python (3.12, the .venv that has prometheus\\requirements.txt): the Python copied into the
folder is the install that .venv was made from, and the packages are the .venv's own. It builds the exe first with
prometheus\\native\\build.bat (quick when nothing changed) unless --no-build is given. Downloads nothing.

What the folder holds, and why, is in READ ME FIRST.txt (for the tester) and prometheus\\reports\\share-package.md.
The same checkout gives the same folder: the folder is removed and made again each time, files are copied in a fixed
order, and the zip's entries carry a fixed time (the VERSION file's).
"""
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                       # the repository folder
SRC = ROOT / 'prometheus'
DIST = ROOT / 'dist'
NAME = (SRC / 'VERSION').read_text(encoding='utf-8').strip()     # one line, e.g. "Prometheus beta v1.2"
OUT = DIST / NAME
ZIP = DIST / (NAME.replace(' ', '-') + '.zip')
BUILD = SRC / 'native' / 'build'

# ---- what goes in

SERVER_FILES = ['__init__.py', 'app.py', 'mcp.py', 'tool.py', 'ports.py', 'TOOLS.md', 'VERSION']
SERVER_DIRS = ['engine', 'window', 'demo']
SERVER_SKIP = ['__pycache__', '*.pyc', 'app-runs', 'app-choices', 'sessions', '*.log', 'make_*.py', 'build.cmd', 'steps.md', 'cache',
               'out', 'scratch', 'home']        # working folders git ignores; a checkout that was used has them
PACKAGE_FILES = ['launch.py', 'feedback.py']
# the engine borrows the judge's solid tools from the repository's swarm\judge (manifold3d sweeps and thickness)
REPO_FILES = ['swarm/judge/solids.py', 'swarm/judge/strict.py']
# the repository's setup and run doors, at the top of the folder too, so every line of CLAUDE.md works there
# (.bat and .cmd get Windows line endings in the folder: cmd's labels are only reliable with them)
TOP_FILES = ['setup.ps1', 'setup.bat', 'setup.sh', 'run.cmd', 'run']      # prometheus\package\ in the folder: the start files' helpers

# the window's own files beside the exe; everything else in build\ (pdb, ilk, lib, logs, settings) stays out
EXE_KEEP = ['Prometheus.exe', '*.dll']
# Microsoft's C++ runtime, from the Build Tools' Redist folder (the exe and the libraries need the first three)
CRT = ['msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140_1.dll', 'msvcp140_2.dll',
       'msvcp140_atomic_wait.dll']

PY_TOP = ['python.exe', 'python3.dll', 'python312.dll', 'vcruntime140.dll', 'vcruntime140_1.dll']
PY_DLLS_SKIP = ['_tkinter.pyd', 'tcl*.dll', 'tk*.dll', '_test*.pyd', '*.ico', 'py.ico', 'pyc.ico']
PY_LIB_SKIP = ['__pycache__', '*.pyc', 'site-packages', 'test', 'tests', 'idle_test', 'tkinter', 'idlelib',
               'turtledemo', 'turtle.py', 'ensurepip', 'venv', 'lib2to3', 'pydoc_data']
SITE_SKIP = ['__pycache__', '*.pyc', 'pip', 'pip-*', 'setuptools', 'setuptools-*', 'pkg_resources', '_distutils_hack',
             'distutils-precedence.pth', 'wheel', 'wheel-*', '*.whl', 'tests', 'test', 'testing_data',
             # local install records: they list this computer's paths, and nothing needs them to run
             'RECORD', 'INSTALLER', 'REQUESTED', 'direct_url.json', 'DELVEWHEEL', 'WHEEL.bak', '*.exe']

PTH = 'Lib\nDLLs\nLib\\site-packages\n..\n..\\prometheus\nimport site\n'  # .. for prometheus.*, ..\\prometheus for mcp.py's own 'from tool import' (no script folder on the path with a ._pth)

# ---- the start files (written with Windows line endings; %~dp0 is the folder the file is in, spaces and all)

def bat(lines):
    return '\r\n'.join(['@echo off', 'setlocal', 'cd /d "%~dp0"'] + lines) + '\r\n'


# on a failure a double-click keeps the black window open to be read; a script that calls the file sets
# PROMETHEUS_NO_PAUSE=1 and gets the exit code instead
FINISH = ['set CODE=%errorlevel%', 'if not "%CODE%"=="0" if not defined PROMETHEUS_NO_PAUSE pause', 'exit /b %CODE%']

START = {
    # each start file also writes .mcp.json (this folder's paths, the port in use) for Claude Code opened here
    'Start Prometheus.bat': ['rem Starts Prometheus with the nine-part demo open. Optional: a port, then "none" to open nothing: "Start Prometheus.bat" 8781 none',
                             '"%~dp0python\\python.exe" -B "%~dp0prometheus\\package\\launch.py" demo %1 %2',
                             *FINISH],
    'Open the box.bat': ['rem Starts Prometheus with the box open: a slider chosen for every wall, in an order.',
                         '"%~dp0python\\python.exe" -B "%~dp0prometheus\\package\\launch.py" box %1 %2',
                         *FINISH],
    'Open the end cap.bat': ['rem Starts Prometheus with the end cap open: a center pin and a collapsing core.',
                             '"%~dp0python\\python.exe" -B "%~dp0prometheus\\package\\launch.py" endcap %1 %2',
                             *FINISH],
    'Send feedback.bat': ['rem Puts the feedback folder in one zip beside this file and shows it, ready to send.',
                          '"%~dp0python\\python.exe" -B "%~dp0prometheus\\package\\feedback.py"',
                          'if not defined PROMETHEUS_NO_PAUSE pause'],
}

# ---- licences: (name, what it is, licence, where its text is on this computer: (source, file name in licenses\))

VCPKG_LIBS = [('OpenCASCADE', 'opencascade', 'the 3D kernel and viewer of the window', 'LGPL-2.1 with the OCCT exception'),
              ('Dear ImGui', 'imgui', 'the window\'s panels', 'MIT'),
              ('nlohmann-json', 'nlohmann-json', 'JSON in the window', 'MIT'),
              ('cpp-httplib', 'cpp-httplib', 'the window talks to the tool server', 'MIT'),
              ('stb', 'stb', 'pictures (PNG, JPEG) from the window', 'MIT or public domain'),
              ('FreeType', 'freetype', 'fonts', 'FreeType License (FTL) or GPL-2.0'),
              ('libpng', 'libpng', 'PNG files', 'libpng License'),
              ('zlib', 'zlib', 'compression', 'zlib License'),
              ('bzip2', 'bzip2', 'compression', 'bzip2 License'),
              ('Brotli', 'brotli', 'compression', 'MIT')]


# the libraries inside the cadquery-ocp-novtk wheel: (name, vcpkg port that records its homepage, licence, its text)
OCP_LIBS = [('OpenCASCADE (TK*.dll)', 'opencascade', 'LGPL-2.1 with the OCCT exception', 'licenses\\opencascade.txt'),
            ('FreeImage', 'freeimage', 'FreeImage Public License or GPL-2.0/3.0', None),
            ('OpenEXR (Iex, IlmThread, OpenEXRCore)', 'openexr', 'BSD-3-Clause', None),
            ('Imath', 'imath', 'BSD-3-Clause', None),
            ('OpenJPEG', 'openjpeg', 'BSD-2-Clause', None),
            ('OpenJPH', 'openjph', 'BSD-2-Clause', None),
            ('libjpeg (jpeg8)', 'ijg-libjpeg', 'IJG License', None),
            ('LibTIFF', 'tiff', 'libtiff License', None),
            ('libwebp, libsharpyuv', 'libwebp', 'BSD-3-Clause', None),
            ('LibRaw (raw)', 'libraw', 'LGPL-2.1 or CDDL-1.0', None),
            ('Little CMS (lcms2)', 'lcms', 'MIT', None),
            ('LERC', 'lerc', 'Apache-2.0', None),
            ('libdeflate', 'libdeflate', 'MIT', None),
            ('xz (liblzma)', 'liblzma', '0BSD / public domain', None),
            ('Zstandard (zstd)', 'zstd', 'BSD-3-Clause', None),
            ('FreeType', 'freetype', 'FreeType License (FTL) or GPL-2.0', 'licenses\\freetype.txt'),
            ('libpng', 'libpng', 'libpng License', 'licenses\\libpng.txt'),
            ('zlib', 'zlib', 'zlib License', 'licenses\\zlib.txt')]

# where a package's METADATA does not say its licence in a word
LICENCE_BY_NAME = {'scipy': 'BSD-3-Clause, and the bundled libraries listed in its text', 'manifold3d': 'Apache-2.0'}


def say(*words):
    print(*words, flush=True)


def fail(words):
    raise SystemExit('make.py: ' + words)


def skip(name, patterns):
    return any(fnmatch.fnmatch(name, p) or fnmatch.fnmatch(name.lower(), p.lower()) for p in patterns)


def copy_tree(src, dst, patterns):
    """Copy src to dst, leaving out names that match patterns, in a fixed (sorted) order."""
    dst.mkdir(parents=True, exist_ok=True)
    for entry in sorted(src.iterdir(), key=lambda p: p.name):
        if skip(entry.name, patterns):
            continue
        if entry.is_dir():
            copy_tree(entry, dst / entry.name, patterns)
        elif entry.is_file():
            shutil.copy2(entry, dst / entry.name)


def account_names():
    """The names that would give away who built this: the account name, and the home folder's name."""
    names = {os.environ.get('USERNAME', ''), Path.home().name}
    return sorted(n for n in names if n and n.lower() not in ('public', 'default', 'administrator', 'user', 'users'))


def blank_name(data, name):
    """Overwrite the name with as many x as it has letters, in ASCII and UTF-16, any case. Long names everywhere;
    a name of three letters or fewer only where it follows a users folder (anywhere else it may be real code)."""
    count = 0
    out = bytearray(data)
    low = bytes(out).lower()
    for enc in ('ascii', 'utf-16-le'):
        n = name.lower().encode(enc, 'ignore')
        if not n:
            continue
        x = 'x'.encode(enc) * len(name)
        if len(name) > 3:
            rx = re.compile(re.escape(n))
        else:
            sep = '[\\\\/]'.encode(enc) if enc == 'ascii' else b'(?:\\\\\\x00|/\\x00)'
            rx = re.compile(re.escape('users'.encode(enc)) + sep + b'(' + re.escape(n) + b')')
        for m in rx.finditer(low):
            a, b = (m.start(1), m.end(1)) if m.groups() else (m.start(), m.end())
            out[a:b] = x
            count += 1
    return bytes(out), count


def scan(folder, names):
    """Every file, text and binary: how often each name appears (any case, ASCII and UTF-16)."""
    hits = {}
    for path in sorted(folder.rglob('*')):
        if not path.is_file():
            continue
        low = path.read_bytes().lower()
        n = sum(low.count(name.lower().encode(enc, 'ignore')) for name in names for enc in ('ascii', 'utf-16-le')
                if name.lower().encode(enc, 'ignore'))
        n += sum(str(path.relative_to(folder)).lower().count(name.lower()) for name in names)
        if n:
            hits[str(path.relative_to(folder))] = n
    return hits


# ---- finding things on this computer (every one says plainly what is missing)

def find_python():
    if sys.version_info[:2] != (3, 12):
        fail(f'run this with the project\'s Python 3.12 (.venv\\Scripts\\python.exe); this is {sys.version.split()[0]}.')
    base = Path(sys.base_prefix)
    site = Path(sysconfig.get_paths()['purelib'])
    if not (base / 'python.exe').is_file() or not (base / 'Lib' / 'os.py').is_file():
        fail(f'the Python install the .venv was made from is not complete (no python.exe or Lib beside it).')
    if site.parent.parent == base:
        fail('run this with the project\'s .venv Python, not the base install, so the packages are the project\'s.')
    for line in (SRC / 'requirements.txt').read_text(encoding='utf-8').splitlines():
        line = line.split('#')[0].strip()
        if not line:
            continue
        want = re.split(r'[=<>!~ ]', line)[0].lower().replace('-', '_')
        if not any(d.name.split('-')[0].lower() == want for d in site.glob('*.dist-info')):
            fail(f'the .venv does not have {line} (prometheus\\requirements.txt).')
    return base, site


def find_crt():
    roots = [os.environ.get('VCToolsRedistDir', '')]
    for pf in (os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)'), os.environ.get('ProgramFiles', r'C:\Program Files')):
        roots += sorted((Path(pf) / 'Microsoft Visual Studio').glob('20*/*/VC/Redist/MSVC/*'), reverse=True)
    for r in roots:
        if r and (Path(r) / 'x64' / 'Microsoft.VC143.CRT' / 'msvcp140.dll').is_file():
            return Path(r) / 'x64' / 'Microsoft.VC143.CRT'
    return None


def find_vcpkg():
    given = os.environ.get('PROMETHEUS_VCPKG')
    places = [Path(given)] if given else []
    for up in [ROOT] + list(ROOT.parents)[:4]:
        places += [up / '.swarm' / 'vcpkg', up / 'vcpkg']
    for p in places:
        if (p / 'installed' / 'x64-windows-release' / 'share').is_dir():
            return p / 'installed' / 'x64-windows-release' / 'share'
    return None


# ---- the parts of the folder

def build_exe():
    say('Building the exe (prometheus\\native\\build.bat) ...')
    r = subprocess.run(['cmd', '/c', str(SRC / 'native' / 'build.bat')], capture_output=True, text=True, errors='replace')
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-2000:])
        fail('the exe did not build; the words above say why.')


def add_app(crt, names, notes):
    dst = OUT / 'prometheus' / 'native' / 'build'
    dst.mkdir(parents=True)
    if not (BUILD / 'Prometheus.exe').is_file():
        fail('there is no prometheus\\native\\build\\Prometheus.exe; build it first (or leave out --no-build).')
    blanked = {}
    for f in sorted(BUILD.iterdir(), key=lambda p: p.name):
        if f.is_file() and skip(f.name, EXE_KEEP):
            data = f.read_bytes()
            for name in names:
                data, n = blank_name(data, name)
                if n:
                    blanked[f.name] = blanked.get(f.name, 0) + n
            (dst / f.name).write_bytes(data)
            shutil.copystat(f, dst / f.name)
    if crt:
        for name in CRT:
            if (crt / name).is_file():
                shutil.copy2(crt / name, dst / name)
        notes.append(f'Microsoft C++ runtime copied beside the exe: {", ".join(n for n in CRT if (crt / n).is_file())}.')
    else:
        notes.append('NOT COPIED: the Microsoft C++ runtime DLLs (no VC\\Redist\\MSVC\\...\\x64\\Microsoft.VC143.CRT found). '
                     'A PC without the Visual C++ 2015-2022 runtime will not start the window.')
    exe_hits = blanked.pop('Prometheus.exe', 0)
    notes.append(f'Account name overwritten with x in {len(blanked)} library DLLs ({sum(blanked.values())} places)'
                 + (f' and in the exe ({exe_hits} places; the link option should have kept it out)' if exe_hits else '') + '.')


def add_server():
    dst = OUT / 'prometheus'
    for name in SERVER_FILES:
        shutil.copy2(SRC / name, dst / name)
    for name in SERVER_DIRS:
        copy_tree(SRC / name, dst / name, SERVER_SKIP)
    for name in REPO_FILES:
        (OUT / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, OUT / name)
    (dst / 'package').mkdir()
    for name in PACKAGE_FILES:
        shutil.copy2(HERE / name, dst / 'package' / name)


def add_python(base, site):
    dst = OUT / 'python'
    dst.mkdir()
    for name in PY_TOP:
        shutil.copy2(base / name, dst / name)
    copy_tree(base / 'DLLs', dst / 'DLLs', PY_DLLS_SKIP)
    copy_tree(base / 'Lib', dst / 'Lib', PY_LIB_SKIP)
    copy_tree(site, dst / 'Lib' / 'site-packages', SITE_SKIP)
    # with this file Python looks only at these folders: no registry, no PYTHON* variables, no user folder
    (dst / 'python312._pth').write_text(PTH, encoding='ascii', newline='\r\n')


def add_texts():
    for name in TOP_FILES:
        data = (ROOT / name).read_bytes()
        if name.endswith(('.bat', '.cmd')):
            data = data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        (OUT / name).write_bytes(data)
    for name, lines in START.items():
        (OUT / name).write_bytes(bat(lines).encode('ascii'))
    # the repository's own CLAUDE.md when it has one (written to read right in a checkout and here); else this folder's
    claude = ROOT / 'CLAUDE.md' if (ROOT / 'CLAUDE.md').is_file() else HERE / 'CLAUDE.md'
    for src, dst in ((HERE / 'READ ME FIRST.txt', 'READ ME FIRST.txt'), (claude, 'CLAUDE.md')):
        text = src.read_text(encoding='utf-8').replace('{NAME}', NAME)
        (OUT / dst).write_bytes(text.replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-8'))


def add_licences(base, site, vcpkg, crt):
    """LICENSES.txt and licenses\\: each library, its licence by name, its text where this computer has it, and where
    its source can be had where an address is recorded on this computer (vcpkg's port files, a package's metadata)."""
    lic = OUT / 'licenses'
    lic.mkdir()
    ports = vcpkg.parents[2] / 'ports' if vcpkg else None

    def take(src, as_name):
        if src and Path(src).is_file():
            shutil.copy2(src, lic / as_name)
            return f'licenses\\{as_name}'
        return None

    def homepage(port):
        f = ports / port / 'vcpkg.json' if ports else None
        if f and f.is_file():
            m = re.search(r'"homepage":\s*"([^"]+)"', f.read_text(encoding='utf-8', errors='replace'))
            return m.group(1) if m else None
        return None

    def version(share):
        spdx = share / 'vcpkg.spdx.json' if share else None
        if spdx and spdx.is_file():
            m = re.search(r'"versionInfo":\s*"([^"#]+)', spdx.read_text(encoding='utf-8', errors='replace'))
            return m.group(1) if m else ''
        return ''

    window, server, missing = [], [], []

    def line(rows, title, what, licence, text, source):
        rows.append(f'- {title}: {what}. Licence: {licence}. Text: {text}. Source: '
                    f'{source or "no address recorded on the computer this was made on"}.')

    for title, port, what, licence in VCPKG_LIBS:
        share = vcpkg / port if vcpkg else None
        text = take(share / 'copyright' if share else None, f'{port}.txt')
        line(window, f'{title} {version(share)}'.strip(), what, licence, text or 'see the list at the end',
             homepage(port))
        if not text:
            missing.append(f'- {title} ({licence})')
    window.append('- Microsoft Visual C++ runtime (msvcp140*, vcruntime140*): the exe and its libraries need it. Licence: '
                  'Microsoft Visual Studio redistributable files. Text: see the list at the end. Source: not open source.')
    missing.append('- Microsoft Visual C++ runtime, in prometheus\\native\\build\\ and inside the wheels (Microsoft '
                   'redistributable licence)')

    server.append(f'- Python {sys.version.split()[0]}: runs the tool server. Licence: Python Software Foundation License; '
                  'the text also lists the libraries the Windows build bundles (OpenSSL, libffi, SQLite, bzip2, xz, zlib, '
                  f'expat, mpdecimal). Text: {take(base / "LICENSE.txt", "python.txt")}. Source: '
                  'the address is in that text.')
    for dist in sorted(site.glob('*.dist-info')):
        if skip(dist.name, ['pip-*', 'setuptools-*', 'wheel-*']):
            continue
        meta = (dist / 'METADATA').read_text(encoding='utf-8', errors='replace')
        name = re.search(r'^Name:\s*(.+)$', meta, re.M).group(1).strip()
        ver = re.search(r'^Version:\s*(.+)$', meta, re.M).group(1).strip()
        m = re.search(r'^License-Expression:\s*(.+)$', meta, re.M) or re.search(r'^License:\s*(.+)$', meta, re.M)
        licence = LICENCE_BY_NAME.get(name.lower()) or (m.group(1).strip() if m else 'see its text')
        texts = sorted(p for p in dist.rglob('*') if p.is_file() and re.match(r'(LICEN[CS]E|COPYING|AUTHORS)', p.name, re.I))
        where = [take(t, f'{name}{"-" + str(i + 1) if i else ""}.txt') for i, t in enumerate(texts)]
        urls = dict((k.strip().lower(), v.strip()) for k, v in re.findall(r'^Project-URL:\s*([^,]+),\s*(.+)$', meta, re.M))
        hp = re.search(r'^Home-page:\s*(.+)$', meta, re.M)
        source = urls.get('source') or urls.get('homepage') or (hp.group(1).strip() if hp else None)
        if not where and licence == 'Apache-2.0':
            where = ['the Apache-2.0 text, as in licenses\\manifold3d-2.txt']
        line(server, f'{name} {ver}', 'the engine', licence, ', '.join(where) or 'see the list at the end', source)

    wheel = []
    for title, port, licence, text in OCP_LIBS:
        if text and not vcpkg:
            text = None
        line(wheel, title, 'inside the cadquery-ocp-novtk package (cadquery_ocp_novtk.libs)', licence,
             text or 'see the list at the end', homepage(port) if port else None)
        if not text:
            missing.append(f'- {title} ({licence})')
    wheel.append('- OpenBLAS (inside numpy.libs and scipy.libs): numbers for numpy and scipy. Licence: BSD-3-Clause. '
                 'Text: in the numpy and scipy licence texts above. Source: with numpy\'s and scipy\'s source.')

    head = f'{NAME}: licences of everything in this folder'
    out = [head, '=' * len(head), '',
           'Each line: the library, what it does here, its licence, where its licence text is, and where its source',
           'can be had (the addresses recorded on the computer this was made on). OpenCASCADE is under the LGPL 2.1:',
           'its source is at the address on its line, and its libraries are the separate TK*.dll files, which may be',
           'replaced by your own build of the same version.', '']
    for title, rows in (('In the window (prometheus\\native\\build\\)', window),
                        ('In the tool server\'s Python (python\\)', server),
                        ('Inside the cadquery-ocp-novtk package', wheel),
                        ('Licence text not on the computer this was made on (licence by name only)', missing)):
        out += [title, '-' * len(title)] + rows + ['']
    (OUT / 'LICENSES.txt').write_bytes(('\r\n'.join(out)).encode('utf-8'))


def make_zip():
    target = ZIP
    if target.exists():
        target.unlink()
    when = datetime.datetime.fromtimestamp((SRC / 'VERSION').stat().st_mtime).timetuple()[:6]
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(OUT.rglob('*'), key=lambda p: str(p.relative_to(DIST)).replace('\\', '/')):
            arc = str(path.relative_to(DIST)).replace('\\', '/')
            if path.is_dir():
                continue
            info = zipfile.ZipInfo(arc, when)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(path, 'rb') as f:
                z.writestr(info, f.read(), compresslevel=6)
    return target


def size_mb(path):
    if path.is_file():
        return path.stat().st_size / 1e6
    return sum(p.stat().st_size for p in path.rglob('*') if p.is_file()) / 1e6


def main(argv):
    global DIST, OUT, ZIP
    if '--out' in argv:
        DIST = Path(argv[argv.index('--out') + 1]).resolve()
        OUT, ZIP = DIST / NAME, DIST / ZIP.name
    base, site = find_python()
    crt, vcpkg = find_crt(), find_vcpkg()
    if '--no-build' not in argv:
        build_exe()
    names = account_names()
    DIST.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    notes = []
    say('Copying the window ...')
    add_app(crt, names, notes)
    say('Copying the tool server ...')
    add_server()
    say('Copying Python and the packages ...')
    add_python(base, site)
    say('Writing the start files, READ ME FIRST.txt and LICENSES.txt ...')
    add_texts()
    add_licences(base, site, vcpkg, crt)
    if not vcpkg:
        notes.append('The vcpkg folder was not found, so the window\'s library licence texts are named but not copied.')
    # Python's own binaries: the name can turn up by chance (unicodedata.pyd holds the Unicode character names, and
    # one of them contains it). Overwrite it there too, the same way, and say where.
    for path in sorted((OUT / 'python').rglob('*')):
        if path.suffix.lower() in ('.dll', '.pyd', '.exe') and path.is_file():
            data = path.read_bytes()
            total = 0
            for name in names:
                data, n = blank_name(data, name)
                total += n
            if total:
                path.write_bytes(data)
                notes.append(f'Account name overwritten with x in python\\{path.relative_to(OUT / "python")} ({total} places).')
    hits = scan(OUT, names)
    if hits:
        for f, n in hits.items():
            say(f'  account name found: {f} ({n})')
        fail(f'the account name is still in {len(hits)} files of {OUT}; nothing was zipped.')
    say('Zipping ...')
    target = make_zip()
    files = sum(1 for p in OUT.rglob('*') if p.is_file())
    for n in notes:
        say(n)
    say(f'Account name scan of the folder: 0 places in {files} files.')
    say(f'Folder: {OUT}, {size_mb(OUT):.0f} MB in {files} files.')
    data = target.read_bytes()
    release = dict(name=NAME, zip=target.name, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    (DIST / 'release.json').write_text(json.dumps(release, indent=2) + '\n', encoding='utf-8')
    # the checkout's own record of the zip, which setup checks: bytes and sha256 follow each build, url is kept
    known = SRC / 'package' / 'release.json'
    if known.is_file():
        record = json.loads(known.read_text(encoding='utf-8'))
        record.update(name=NAME, zip=target.name, bytes=len(data), sha256=release['sha256'])
        # The zip also goes into the checkout itself, cut into pieces small enough for GitHub (40 MB each), so a
        # clone carries the ready-built app and setup has nothing to download: package\download\<zip>.001, .002, ...
        pieces = SRC / 'package' / 'download'
        pieces.mkdir(exist_ok=True)
        for old in pieces.glob('*.zip.[0-9][0-9][0-9]'):
            old.unlink()
        size, names = 40 * 1024 * 1024, []
        for start in range(0, len(data), size):
            piece = pieces / f'{target.name}.{len(names) + 1:03d}'
            piece.write_bytes(data[start:start + size])
            names.append(piece.name)
        record['pieces'] = names
        known.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
        say(f'Pieces: {len(names)} in {pieces}, for the checkout.')
    say(f'Zip:    {target}, {size_mb(target):.0f} MB, sha256 {release["sha256"]} ({DIST / 'release.json'}).')


if __name__ == '__main__':
    main(sys.argv[1:])
