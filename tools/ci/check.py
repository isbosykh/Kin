"""Quality gate. Usage: py tools/ci/check.py [--quick | --full] [--base REV]

--quick (default): static checks, Python tests, configs, asset integrity, sensitive-change report.
--full: quick plus Unity EditMode/PlayMode (needs a local Unity Editor, see tools/ci/README.md).
Exit 0 only if every check passes. Sensitive changes are warnings and never change the exit code.
Python 3.12, standard library only.
"""
import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.ci import assets, runs, sensitive, static, unity  # noqa: E402

QUICK = [
    ('python syntax', static.syntax),
    ('python unittests', runs.unittests),
    ('json configs', static.json_configs),
    ('asmdef', static.asmdef),
    ('agents and hooks', static.agents_hooks),
    ('asset integrity (GUID, .meta)', assets.integrity),
    ('case-conflicting paths', assets.case_conflicts),
    ('accidental tracked files', static.accidental),
    ('doc links', static.doc_links),
    ('workflows', static.workflows),
    ('tools/ci stdlib only', static.stdlib_only),
    ('context.py', runs.context),
    ('test_guard smoke', runs.guard_smoke),
]
FULL = QUICK + [('unity EditMode+PlayMode', unity.run)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--quick', action='store_true', help='default')
    mode.add_argument('--full', action='store_true')
    ap.add_argument('--base', help='base revision for the sensitive-change report')
    ap.add_argument('--root', type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    checks = FULL if args.full else QUICK
    failed = 0
    for name, fn in checks:
        try:
            errs = fn(args.root)
        except Exception as e:  # a crashing check must be red, never silent
            errs = [f'check crashed: {type(e).__name__}: {e}']
        print(('FAIL ' if errs else 'ok   ') + name, flush=True)
        for e in errs:
            print('  ' + e.replace('\n', '\n  '))
        failed += bool(errs)
    try:
        report = sensitive.report(*sensitive.scan(args.root, args.base))
    except Exception as e:
        report = ['== Sensitive changes ==', f'  skipped: {type(e).__name__}: {e}']
    print('\n'.join(report))
    print(f'Summary: checks={len(checks)} failed={failed}')
    return 1 if failed or not checks else 0


if __name__ == '__main__':
    sys.exit(main())
