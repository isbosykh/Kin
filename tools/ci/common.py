"""Shared helpers for CI checks. Stdlib only."""
import os
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {'.git', 'Library', 'Temp', 'Logs', 'Obj', 'UserSettings', 'Artifacts', '__pycache__'}


def git(root, *args):
    """Run git in root; return (exit code, stdout)."""
    try:
        r = subprocess.run(['git', '-c', 'core.quotepath=off', *args], cwd=root, capture_output=True)
    except OSError as e:
        return 127, str(e)
    return r.returncode, r.stdout.decode('utf-8', 'replace')


def files(root, tracked_only=False):
    """Repo-relative POSIX paths: git index (+ untracked, not ignored), or a walk outside git."""
    root = Path(root)
    if (root / '.git').exists():
        args = ['--cached'] if tracked_only else ['--cached', '--others', '--exclude-standard']
        rc, out = git(root, 'ls-files', '-z', *args)
        if rc == 0:
            names = {p for p in out.split('\0') if p}
            return sorted(p for p in names if tracked_only or (root / p).is_file())
    found = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        found += [(Path(base) / n).relative_to(root).as_posix() for n in names]
    return sorted(found)


def read(root, path):
    return (Path(root) / path).read_text(encoding='utf-8-sig')


def run_py(root, *args, timeout=900):
    """Run `python -B args` in root. Returns (exit code, combined output); -1 on timeout."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    try:
        r = subprocess.run([sys.executable, '-B', *args], cwd=root, capture_output=True,
                           text=True, encoding='utf-8', errors='replace', env=env, timeout=timeout)
    except subprocess.TimeoutExpired:
        return -1, f'timeout after {timeout}s'
    return r.returncode, r.stderr + r.stdout


def tail(text, n=15):
    return '\n'.join(text.strip().splitlines()[-n:])
