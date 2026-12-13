"""Static repository checks. Each takes the repo root and returns a list of error strings."""
import ast
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

from tools.ci.common import files, read

JSON_EXT = ('.json', '.asmdef', '.asmref', '.inputactions')
BAD_TOP = {'library', 'temp', 'logs', 'obj', 'usersettings', 'artifacts'}
BAD_PART = {'__pycache__', '.vs'}
BAD_EXT = ('.sqlite', '.sqlite3', '.db', '.pyc', '.csproj', '.sln', '.slnx')
LINK = re.compile(r'!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)')
FENCE = re.compile(r'^(```|~~~).*?^\1', re.S | re.M)
FRONT = re.compile(r'\A---\r?\n(.*?)\r?\n---\r?\n', re.S)
UNPINNED = re.compile(r'^\s*-?\s*uses:\s*(?!\./)(\S+)')
BYPASS = re.compile(r'continue-on-error|pull_request_target|\|\|\s*(true|exit\s+0|:)(\s|$)')


def syntax(root):
    errs = []
    for p in files(root):
        if p.endswith('.py'):
            try:
                ast.parse((Path(root) / p).read_bytes(), p)
            except (SyntaxError, ValueError) as e:
                errs.append(f'{p}: syntax error: {e}')
    return errs


def json_configs(root):
    errs = []
    for p in files(root):
        if p.endswith(JSON_EXT) and '/fixtures/' not in '/' + p:
            try:
                json.loads(read(root, p))
            except ValueError as e:
                errs.append(f'{p}: invalid JSON: {e}')
    return errs


def asmdef(root):
    errs, seen = [], {}
    for p in files(root):
        if not p.endswith('.asmdef'):
            continue
        try:
            d = json.loads(read(root, p))
        except ValueError as e:
            errs.append(f'{p}: invalid JSON: {e}')
            continue
        name = d.get('name') if isinstance(d, dict) else None
        refs = d.get('references', []) if isinstance(d, dict) else None
        if not isinstance(name, str) or not name:
            errs.append(f'{p}: asmdef needs a non-empty "name"')
            continue
        if not isinstance(refs, list) or not all(isinstance(r, str) for r in refs):
            errs.append(f'{p}: "references" must be a list of strings')
        if name in seen:
            errs.append(f'{p}: duplicate asmdef name {name!r} (also {seen[name]})')
        seen.setdefault(name, p)
    return errs


def agents_hooks(root):
    errs, listed = [], files(root)
    agents = [p for p in listed if re.fullmatch(r'\.cursor/agents/[^/]+\.md', p)]
    if not agents:
        errs.append('.cursor/agents: no agent definitions')
    for p in agents:
        m = FRONT.match(read(root, p))
        meta = {}
        for line in (m[1].splitlines() if m else []):
            k, _, v = line.partition(':')
            meta[k.strip()] = v.strip()
        if not m:
            errs.append(f'{p}: missing front matter')
        elif meta.get('name') != Path(p).stem or not meta.get('description'):
            errs.append(f'{p}: front matter needs name == file name and a description')
    hooks = '.cursor/hooks.json'
    try:
        data = json.loads(read(root, hooks))
        table = data['hooks']
        assert isinstance(table, dict) and table
        for event, items in table.items():
            for item in items:
                cmd = item['command']
                if not isinstance(cmd, str) or not (Path(root) / cmd.split()[0]).is_file():
                    errs.append(f'{hooks}: {event}: command target not found: {cmd!r}')
    except (OSError, ValueError, KeyError, TypeError, AssertionError, IndexError) as e:
        errs.append(f'{hooks}: invalid hooks config ({type(e).__name__}: {e})')
    return errs


def doc_links(root):
    errs = []
    for p in files(root):
        if not (p.endswith('.md') and (p.startswith('docs/') or p == 'AGENTS.md')):
            continue
        text = re.sub(r'`[^`\n]*`', '', FENCE.sub('', read(root, p)))
        for target in LINK.findall(text):
            if target.startswith('#') or re.match(r'[a-zA-Z][a-zA-Z0-9+.-]*:', target):
                continue
            path = unquote(re.split(r'[#?]', target)[0])
            if path and not (Path(root) / p).parent.joinpath(path).exists():
                errs.append(f'{p}: broken link {target}')
    return errs


def accidental(root):
    errs = []
    for p in files(root, tracked_only=True):
        parts = [x.lower() for x in p.split('/')]
        if parts[0] in BAD_TOP or BAD_PART & set(parts) or p.lower().endswith(BAD_EXT):
            errs.append(f'{p}: generated/local file is tracked')
    return errs


def workflows(root):
    errs = []
    listed = [p for p in files(root) if re.fullmatch(r'\.github/workflows/[^/]+\.ya?ml', p)]
    if '.github/workflows/ci.yml' not in listed:
        errs.append('.github/workflows/ci.yml: missing')
    for p in listed:
        for n, raw in enumerate(read(root, p).splitlines(), 1):
            line = re.split(r'(?:^|\s)#', raw)[0]
            if BYPASS.search(line):
                errs.append(f'{p}:{n}: forbidden (check bypass / unsafe trigger): {line.strip()}')
            m = UNPINNED.match(line)
            if m and not re.search(r'@[0-9a-f]{40}$', m[1]):
                errs.append(f'{p}:{n}: action not pinned to a commit SHA: {m[1]}')
    return errs


def stdlib_only(root):
    errs = []
    mine = [p for p in files(root) if p.startswith('tools/ci/') and p.endswith('.py')]
    local = {'tools'} | {Path(p).stem for p in mine}
    for p in mine:
        try:
            tree = ast.parse((Path(root) / p).read_bytes(), p)
        except (SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level:
                names = [node.module]
            else:
                continue
            for name in names:
                top = name.split('.')[0]
                if top not in sys.stdlib_module_names and top not in local:
                    errs.append(f'{p}: non-stdlib import {name}')
    return errs
