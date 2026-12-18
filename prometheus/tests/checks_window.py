"""The window without a browser: ids, files, and a structural read of the scripts."""
import re

from harness import ROOT, need

WINDOW = ROOT / 'prometheus' / 'window'
LOOKUPS = (r"\$\(\s*'([^']+)'\s*\)", r'\$\(\s*"([^"]+)"\s*\)', r"getElementById\(\s*'([^']+)'\s*\)", r'getElementById\(\s*"([^"]+)"\s*\)',
           r"querySelector(?:All)?\(\s*'#([\w-]+)", r'querySelector(?:All)?\(\s*"#([\w-]+)')


def read(name):
    return (WINDOW / name).read_text(encoding='utf-8')


def local(reference):
    return not re.match(r'^(?:[a-z][a-z0-9+.-]*:|//|#|data:)', reference, re.I)


def ids_exist(ctx):
    """Every element id the scripts look up exists in index.html (or is given by the script itself), and every symbol
    the page draws with <use href="#..."> or icon('...') exists. Catches: a renamed or removed element the script
    still wants (the script then fails at load and the window stays blank)."""
    html = read('index.html')
    have = set(re.findall(r'\bid\s*=\s*"([^"]+)"', html)) | set(re.findall(r"\bid\s*=\s*'([^']+)'", html))
    scripts = sorted(WINDOW.glob('*.js'))
    wanted = {}
    made = set()
    for script in scripts:
        text = script.read_text(encoding='utf-8')
        made |= set(re.findall(r"\.id\s*=\s*'([^']+)'", text)) | set(re.findall(r"setAttribute\(\s*'id'\s*,\s*'([^']+)'", text))
        for pattern in LOOKUPS:
            for found in re.findall(pattern, text):
                wanted.setdefault(found, script.name)
    need(wanted, 'no element lookups found in the scripts: the pattern this check reads for has changed')
    missing = sorted(i for i in wanted if i not in have and i not in made)
    need(not missing, f'ids looked up but not in index.html: {", ".join(f"{i} ({wanted[i]})" for i in missing[:6])}')
    symbols = set(re.findall(r'<use\s+[^>]*href="#([^"]+)"', html))
    absent = sorted(s for s in symbols if s not in have)
    need(not absent, f'<use> points at missing symbols: {", ".join(absent[:6])}')
    script_symbols = set()
    for script in scripts:
        script_symbols |= set(re.findall(r"icon\(\s*'([^']+)'\s*\)", script.read_text(encoding='utf-8')))
    absent = sorted(s for s in script_symbols if s not in have)
    need(not absent, f'icon() draws symbols index.html does not define: {", ".join(absent[:6])}')
    return f'{len(wanted)} looked-up ids and {len(symbols | script_symbols)} icon symbols all present in index.html'


def files_exist(ctx):
    """Every file index.html loads exists and is not empty. Catches: a script or stylesheet renamed, moved or deleted."""
    html = read('index.html')
    refs = re.findall(r'<script[^>]*\ssrc="([^"]+)"', html) + re.findall(r'<link[^>]*\shref="([^"]+)"', html) + re.findall(r'<img[^>]*\ssrc="([^"]+)"', html)
    refs = [r for r in refs if local(r)]
    need(refs, 'index.html loads no local files: the pattern this check reads for has changed')
    missing = [r for r in refs if not (WINDOW / r.split('?')[0]).is_file()]
    need(not missing, f'index.html loads files that do not exist: {", ".join(missing)}')
    empty = [r for r in refs if (WINDOW / r.split('?')[0]).stat().st_size == 0]
    need(not empty, f'index.html loads empty files: {", ".join(empty)}')
    return f'{len(refs)} files loaded by index.html all exist and are not empty'


# ------------------------------------------------------------------ a structural read of JavaScript (no node here)

KEYWORDS_BEFORE_REGEX = {'return', 'typeof', 'instanceof', 'in', 'of', 'new', 'delete', 'void', 'throw', 'case', 'do', 'else', 'yield', 'await'}
REGEX_AFTER = {'', '(', ',', '=', ':', '[', '!', '&', '|', '?', '{', '}', ';', '+', '-', '*', '%', '<', '>', '~', '^'}
PAIRS = {')': '(', ']': '[', '}': '{'}


def scan(text):
    """Walk the script: strings, template literals (with ${ } holes), comments, regex literals, and the nesting of
    ( [ {. Returns a list of problems; empty when the structure is sound. A reader, not a parser: it does not know
    the grammar, so a typo inside a statement passes."""
    problems = []
    stack = []                     # (char, line); '`' is a template, '${' a hole in one
    i, n, line = 0, len(text), 1
    previous = ''                  # the last significant token: a keyword, a punctuation char, or 'n' for a value
    while i < n:
        c = text[i]
        if c == '\n':
            line += 1
            i += 1
            continue
        if stack and stack[-1][0] == '`':
            if c == '\\':
                i += 2
            elif c == '`':
                stack.pop()
                previous = 'n'
                i += 1
            elif c == '$' and text[i + 1:i + 2] == '{':
                stack.append(('${', line))
                previous = '{'
                i += 2
            else:
                i += 1
            continue
        if c in ' \t\r':
            i += 1
            continue
        if c == '/' and text[i + 1:i + 2] == '/':
            while i < n and text[i] != '\n':
                i += 1
            continue
        if c == '/' and text[i + 1:i + 2] == '*':
            end = text.find('*/', i + 2)
            if end < 0:
                return problems + [f'line {line}: a comment is never closed']
            line += text.count('\n', i, end)
            i = end + 2
            continue
        if c in '\'"':
            j = i + 1
            while j < n and text[j] != c:
                if text[j] == '\\':
                    j += 1
                if j < n and text[j] == '\n':
                    return problems + [f'line {line}: a string runs past the end of its line']
                j += 1
            if j >= n:
                return problems + [f'line {line}: a string is never closed']
            i, previous = j + 1, 'n'
            continue
        if c == '`':
            stack.append(('`', line))
            i += 1
            continue
        if c == '/' and (previous in REGEX_AFTER or previous in KEYWORDS_BEFORE_REGEX):
            j, in_class = i + 1, False
            while j < n and text[j] != '\n':
                if text[j] == '\\':
                    j += 2
                    continue
                if text[j] == '[':
                    in_class = True
                elif text[j] == ']':
                    in_class = False
                elif text[j] == '/' and not in_class:
                    break
                j += 1
            if j >= n or text[j] != '/':
                return problems + [f'line {line}: a regular expression is never closed']
            j += 1
            while j < n and text[j].isalpha():
                j += 1
            i, previous = j, 'n'
            continue
        if c in '([{':
            stack.append((c, line))
            previous = c
            i += 1
            continue
        if c in ')]}':
            if c == '}' and stack and stack[-1][0] == '${':
                stack.pop()
                i += 1
                continue                      # back in the template text
            if not stack or stack[-1][0] != PAIRS[c]:
                found = stack[-1] if stack else None
                what = 'nothing' if not found else f'a {found[0]} opened on line {found[1]}'
                return problems + [f'line {line}: "{c}" closes {what}']
            stack.pop()
            previous = 'n' if c != '}' else '}'
            i += 1
            continue
        if c.isalnum() or c in '_$':
            j = i
            while j < n and (text[j].isalnum() or text[j] in '_$'):
                j += 1
            word = text[i:j]
            previous = word if word in KEYWORDS_BEFORE_REGEX else 'n'
            i = j
            continue
        previous = c
        i += 1
    if stack:
        problems.append(f'line {stack[-1][1]}: "{stack[-1][0]}" is never closed')
    return problems


def scripts_parse(ctx):
    """Every script's structure is sound. There is no JavaScript engine on this machine to use, so this is a reader
    that checks strings, comments, regex literals, template literals and that ( [ { balance. It catches a file cut
    short, a merge-conflict marker, an unclosed brace or string; it does not catch a misspelt word or a wrong argument."""
    scripts = sorted(WINDOW.glob('*.js'))
    need(scripts, 'no .js files in prometheus/window')
    bad = []
    for script in scripts:
        text = script.read_text(encoding='utf-8')
        need(text.strip(), f'{script.name} is empty')
        for marker in ('<<<<<<<', '>>>>>>>', '\n=======\n'):
            if marker in text:
                bad.append(f'{script.name}: contains a merge marker {marker.strip()}')
        for problem in scan(text):
            bad.append(f'{script.name} {problem}')
    need(not bad, '; '.join(bad[:3]))
    return f'{len(scripts)} scripts balanced ({", ".join(s.name for s in scripts)}); a reader, not a parser'
