"""Asset integrity (read-only): .meta pairing, GUID uniqueness, case conflicts."""
import re
from pathlib import Path

from tools.ci.common import files, read

GUID = re.compile(r'^guid:\s*([0-9a-fA-F]{32})\s*$', re.M)


def _ignored(path):
    """Unity skips hidden (.x), x~ and .tmp entries; it writes *.gen.props (analyzer settings) without .meta."""
    parts = path.split('/')
    return any(x.startswith('.') or x.endswith('~') for x in parts) or path.endswith(('.tmp', '.gen.props'))


def integrity(root):
    errs, guids = [], {}
    listed = {p for p in files(root) if p.startswith('Assets/') and not _ignored(p)}
    need = set()
    for p in listed:
        if p.endswith('.meta'):
            continue
        parts = p.split('/')
        need.update('/'.join(parts[:i]) for i in range(2, len(parts) + 1))
    for n in sorted(need):
        if n + '.meta' not in listed:
            errs.append(f'{n}: missing .meta')
    for m in sorted(p for p in listed if p.endswith('.meta')):
        if not (Path(root) / m[:-5]).exists():
            errs.append(f'{m}: orphan .meta (no asset)')
        found = GUID.search(read(root, m))
        if found:
            guids.setdefault(found[1].lower(), []).append(m)
        else:
            errs.append(f'{m}: no valid guid')
    errs += [f'duplicate GUID {g}: {", ".join(ms)}' for g, ms in sorted(guids.items()) if len(ms) > 1]
    return errs


def case_conflicts(root):
    seen = {}
    for p in files(root):
        parts = p.split('/')
        for i in range(1, len(parts) + 1):
            q = '/'.join(parts[:i])
            seen.setdefault(q.lower(), set()).add(q)
    return [f'case-conflicting paths: {sorted(v)}' for v in seen.values() if len(v) > 1]
