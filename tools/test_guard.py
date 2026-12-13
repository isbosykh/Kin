"""Detect edits to a QA baseline. Run from repository root with Python 3.9+."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

def digest(data):
    return hashlib.sha256(data).hexdigest()

def collect(root, paths):
    result = {}
    for raw in paths:
        path = root / raw
        if not path.resolve().is_relative_to(root) or path.resolve() == root:
            raise SystemExit('Expected path within repository: ' + raw)
        if path.is_symlink() or path.absolute() != path.resolve():
            raise SystemExit('Use canonical paths without symlinks: ' + raw)
        if not path.exists():
            continue
        files = path.rglob('*') if path.is_dir() else [path]
        for item in files:
            if item.is_symlink():
                raise SystemExit('Symlink in scope: ' + str(item))
            if item.is_file():
                result[item.relative_to(root).as_posix()] = digest(item.read_bytes())
    return result

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['freeze','check'])
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('paths',nargs='*')
    parser.add_argument('--sha256')
    args = parser.parse_args()
    root = Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip()).resolve()
    if Path.cwd().resolve() != root or args.snapshot.resolve().is_relative_to(root):
        parser.error('Run at repository root with snapshot outside the working tree')
    if args.mode == 'freeze':
        if not args.paths or any(Path(p).is_absolute() or not Path(p).exists() for p in args.paths):
            parser.error('Supply existing repository-relative paths')
        files = collect(root,args.paths)
        if not files:
            parser.error('Empty scope')
        data = json.dumps(dict(paths=args.paths,files=files),sort_keys=True).encode()
        with args.snapshot.open('xb') as f:
            f.write(data)
        print('SHA256',digest(data),'files',len(files))
        return
    if args.paths or not args.sha256:
        parser.error('check requires --sha256 HASH and no paths')
    data = args.snapshot.read_bytes()
    if digest(data) != args.sha256:
        raise SystemExit('Snapshot hash mismatch')
    saved = json.loads(data)
    before = saved['files']
    after = collect(root,saved['paths'])
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    if changed:
        for k in changed:
            print('ADDED' if k not in before else 'REMOVED' if k not in after else 'CHANGED', k)
        raise SystemExit(1)
    print('OK',len(after),'files unchanged')

if __name__ == '__main__':
    main()
