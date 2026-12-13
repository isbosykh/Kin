"""Report changes to tests and check machinery versus a base revision.

Warns only. This is detection, not protection: someone who can edit the checks can also
edit this report. Real protection is CODEOWNERS and branch protection (see README).
"""
import os
import re
from pathlib import Path

from tools.ci.common import git

DEFAULT_BASE = '1f8a88bafbaee8b7cf13434875e5348b1ca1d210'
PROTECTED = ('Assets/Tests/', 'tools/benchmark/tests/', 'tools/ci/tests/', 'tools/test_guard.py')
TESTLIKE = re.compile(r'(^|/)(tests?/|test_[^/]*\.py$)|Tests?\.cs$', re.I)
SCOPES = re.compile(r'acceptance|regression|simulation|perf|invariant', re.I)
IGNORES = re.compile(r'\[\s*(Ignore|Explicit)\b|Assert\.Ignore|@(unittest\.)?skip|\.skip(If|Unless|Test)?\(|'
                     r'\bskipTest\b|pytest\.mark\.skip')
THRESHOLDS = re.compile(r'threshold|tolerance|epsilon|fail[_-]?under|min[_-]?coverage|expected[_-]?(total|count)', re.I)


def resolve_base(root, base=None):
    """First candidate that shares history with HEAD -> (name, merge-base sha) or (None, None)."""
    ref = os.environ.get('GITHUB_BASE_REF')
    for c in (base, os.environ.get('GITHUB_BASE_SHA'), ref and 'origin/' + ref, 'origin/main', DEFAULT_BASE):
        if c:
            rc, out = git(root, 'merge-base', c, 'HEAD')
            if rc == 0 and out.strip():
                return c, out.strip()
    return None, None


def _added_lines(root, mb):
    """{path: ['+added', '-removed', ...]} for tracked changes plus all lines of untracked files."""
    lines = {}
    cur = None
    for line in git(root, 'diff', '--no-renames', '-U0', '--no-color', mb)[1].splitlines():
        if line.startswith('+++ '):
            cur = line[6:] if line.startswith('+++ b/') else None
        elif cur and line[:1] in '+-' and not line.startswith('---'):
            lines.setdefault(cur, []).append(line)
    return lines


def scan(root, base=None):
    """Return (base used, {category: [detail]}). Base None means nothing could be compared."""
    name, mb = resolve_base(root, base)
    if not mb:
        return None, {}
    toks = [t for t in git(root, 'diff', '--no-renames', '--name-status', '-z', mb)[1].split('\0') if t]
    entries = list(zip(toks[0::2], toks[1::2]))
    lines = _added_lines(root, mb)
    for p in git(root, 'ls-files', '-z', '--others', '--exclude-standard')[1].split('\0'):
        if p:
            entries.append(('A', p))
            try:
                text = (Path(root) / p).read_text(encoding='utf-8', errors='replace')
                lines[p] = ['+' + x for x in text.splitlines()]
            except OSError:
                pass
    found = {}

    def add(cat, msg):
        found.setdefault(cat, []).append(msg)

    for st, p in entries:
        prot = p.startswith(PROTECTED)
        tests = prot or bool(TESTLIKE.search(p))
        if st == 'D' and tests:
            add('Deleted tests', p)
        if prot and st != 'D':
            add('Protected tests changed', f'{st} {p}')
        if SCOPES.search(p) and not p.startswith(('.cursor/', 'docs/')):
            add('Acceptance/regression/simulation/perf paths', f'{st} {p}')
        if p.endswith('.asmdef') and 'test' in p.lower():
            add('Test assemblies (asmdef)', f'{st} {p}')
        if p.startswith(('tools/ci/', '.github/workflows/')):
            add('CI / check machinery', f'{st} {p}')
        scoped = tests or bool(SCOPES.search(p)) or p.startswith(('tools/ci/', '.github/workflows/'))
        for line in lines.get(p, []) if tests else []:
            if line[0] == '+' and IGNORES.search(line):
                add('Ignore/Explicit/skip added', f'{p}: {line[1:].strip()}')
        for line in lines.get(p, []) if scoped and not p.endswith('.md') else []:
            if THRESHOLDS.search(line):
                add('Thresholds', f'{p}: {line.strip()}')
    return name, found


def report(name, found):
    """Printable section; empty-handed runs still say so."""
    out = ['== Sensitive changes (detection only, not protection) ==']
    if name is None:
        return out + ['  skipped: no base revision resolved (use --base REV)']
    out.append(f'  base: {name}')
    for cat, items in found.items():
        out.append(f'  {cat}:')
        out += [f'    {i}' for i in items]
    if not found:
        out.append('  none')
    if found and os.environ.get('GITHUB_ACTIONS'):
        out.append(f'::warning::Sensitive changes: {", ".join(found)}. Review tests and check machinery by hand.')
    return out
