"""Checks that run Python subprocesses: unittests, context.py, test_guard smoke."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from tools.ci.common import run_py, tail

TEST_DIRS = ('tools/benchmark/tests', 'tools/ci/tests')


def unittests(root, dirs=TEST_DIRS):
    errs = []
    for d in dirs:
        if not (Path(root) / d).is_dir():
            errs.append(f'{d}: test directory missing')
            continue
        rc, out = run_py(root, '-m', 'unittest', 'discover', '-s', d, '-v')
        m = re.search(r'^Ran (\d+) tests?', out, re.M)
        ran = int(m[1]) if m else 0
        s = re.search(r'^(?:OK|FAILED) \(.*?skipped=(\d+)', out, re.M)
        skipped = int(s[1]) if s else 0
        if rc or not ran or skipped >= ran:
            errs.append(f'{d}: unittest failed (exit {rc}, ran {ran}, skipped {skipped}; '
                        f'all-skipped is not green)\n{tail(out)}')
    return errs


def context(root):
    rc, out = run_py(root, 'tools/context.py', 'bootstrap')
    if rc or '.md L' not in out:
        return [f'tools/context.py bootstrap failed (exit {rc})\n{tail(out, 5)}']
    return []


def guard_smoke(root):
    """test_guard must pass an untouched baseline and fail an edited one (temp repo)."""
    guard = Path(root, 'tools/test_guard.py').resolve()
    if not guard.is_file():
        return ['tools/test_guard.py: missing']
    with tempfile.TemporaryDirectory() as tmp:
        repo, snap = Path(tmp).resolve() / 'repo', Path(tmp).resolve() / 'snap.json'
        (repo / 't').mkdir(parents=True)
        (repo / 't/a.txt').write_text('1')
        if subprocess.run(['git', 'init', '-q'], cwd=repo, capture_output=True).returncode:
            return ['test_guard smoke: git init failed']

        def guard_run(*args):
            return run_py(repo, str(guard), *args)

        rc, out = guard_run('freeze', str(snap), 't')
        m = re.search(r'SHA256 ([0-9a-f]{64})', out)
        if rc or not m:
            return [f'test_guard freeze failed (exit {rc})\n{tail(out, 5)}']
        check = ('check', str(snap), '--sha256', m[1])
        if guard_run(*check)[0] != 0:
            return ['test_guard rejected an unchanged baseline']
        (repo / 't/a.txt').write_text('2')
        if guard_run(*check)[0] == 0:
            return ['test_guard accepted an edited baseline']
    return []
