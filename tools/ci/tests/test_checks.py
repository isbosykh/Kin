"""Negative fixtures (must be red) and positives (must be green) for tools/ci checks."""
import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

from helpers import ROOT, TreeCase

from tools.ci import assets, check, runs, sensitive, static, unity

G1, G2 = 'a' * 32, 'b' * 32
GOOD_AGENT = '---\nname: dev\ndescription: d\n---\nbody\n'
GOOD_HOOKS = json.dumps({'version': 1, 'hooks': {'stop': [{'command': '.cursor/hooks/c.cmd'}]}})
PIN = 'actions/checkout@' + '1' * 40
GOOD_CI = f'on: push\njobs:\n  j:\n    steps:\n      - uses: {PIN} # v4\n      - run: python x.py\n'


class StaticNegative(TreeCase):
    def test_a1_python_syntax_error(self):
        self.write('good.py', 'x = 1\n')
        self.assertEqual(static.syntax(self.root), [])
        self.write('tools/bad.py', 'def broken(:\n')
        self.assertTrue(any('tools/bad.py' in e for e in static.syntax(self.root)))

    def test_a3_invalid_json(self):
        self.write('.cursor/hooks.json', '{"hooks": ')
        self.write('tools/x/config.json', '[1,]')
        self.write('Assets/a.asmdef', 'not json')
        self.write('tests/fixtures/bad.json', '{')  # fixtures are exempt
        errs = static.json_configs(self.root)
        self.assertEqual(len(errs), 3, errs)

    def test_a20_asmdef_duplicate_and_missing_name(self):
        self.write('A/One.asmdef', '{"name": "Game.X"}')
        self.assertEqual(static.asmdef(self.root), [])
        self.write('B/Two.asmdef', '{"name": "Game.X"}')
        self.write('C/Three.asmdef', '{"references": []}')
        errs = static.asmdef(self.root)
        self.assertTrue(any('duplicate' in e for e in errs) and any('"name"' in e for e in errs), errs)

    def test_a19_agents_and_hooks(self):
        self.write('.cursor/agents/dev.md', GOOD_AGENT)
        self.write('.cursor/hooks.json', GOOD_HOOKS)
        self.write('.cursor/hooks/c.cmd', '@echo off')
        self.assertEqual(static.agents_hooks(self.root), [])
        self.write('.cursor/agents/other.md', GOOD_AGENT)  # name != file name
        self.write('.cursor/agents/nofront.md', 'text')
        (self.root / '.cursor/hooks/c.cmd').unlink()
        errs = static.agents_hooks(self.root)
        self.assertEqual(len(errs), 3, errs)

    def test_a12_doc_links(self):
        self.write('docs/a.md', 'see [b](b.md), [web](https://x.y), [top](#s), `[c](nope.md)`\n'
                                '```\n[d](nope2.md)\n```\n')
        self.write('docs/b.md', '[anchor](a.md#s)')
        self.assertEqual(static.doc_links(self.root), [])
        self.write('docs/c.md', '[gone](missing.md#x)')
        self.assertEqual(len(static.doc_links(self.root)), 1)

    def test_a11_tracked_generated_files(self):
        self.repo({'Library/a.txt': '', 'x/db.sqlite3': '', 'Main.csproj': '', 'ok.txt': ''})
        errs = static.accidental(self.root)
        self.assertEqual(len(errs), 3, errs)

    def test_a14_workflow_bypass(self):
        self.write('.github/workflows/ci.yml', GOOD_CI)
        self.assertEqual(static.workflows(self.root), [])
        for bad in ('continue-on-error: true', 'run: make || true', 'on: pull_request_target',
                    'uses: actions/checkout@v4'):
            with self.subTest(bad=bad):
                self.write('.github/workflows/ci.yml', GOOD_CI + f'      - {bad}\n')
                self.assertTrue(static.workflows(self.root), bad)
        self.write('.github/workflows/ci.yml', GOOD_CI + '      # continue-on-error: true\n')
        self.assertEqual(static.workflows(self.root), [])

    def test_a22_non_stdlib_import(self):
        self.write('tools/ci/ok.py', 'import os\nfrom tools.ci import other\n')
        self.write('tools/ci/other.py', 'import json\n')
        self.assertEqual(static.stdlib_only(self.root), [])
        self.write('tools/ci/bad.py', 'import requests\n')
        self.assertEqual(len(static.stdlib_only(self.root)), 1)


class AssetsNegative(TreeCase):
    def test_clean_tree(self):
        self.asset('a.txt', G1)
        self.asset('b.txt', G2)
        self.assertEqual(assets.integrity(self.root), [])

    def test_a4_duplicate_guid(self):
        self.asset('a.txt', G1)
        self.asset('b.txt', G1)
        errs = assets.integrity(self.root)
        self.assertTrue(any('duplicate GUID' in e for e in errs), errs)

    def test_a5_missing_meta_file_and_folder(self):
        self.write('Assets/a.txt', 'x')
        self.write('Assets/dir/b.txt', 'x')
        self.write('Assets/dir/b.txt.meta', f'guid: {G1}\n')
        errs = assets.integrity(self.root)
        self.assertEqual(sorted(e.split(':')[0] for e in errs), ['Assets/a.txt', 'Assets/dir'], errs)

    def test_a6_orphan_meta(self):
        self.write('Assets/ghost.txt.meta', f'guid: {G1}\n')
        errs = assets.integrity(self.root)
        self.assertTrue(any('orphan' in e for e in errs), errs)

    def test_a7_case_conflict(self):
        with mock.patch('tools.ci.assets.files', return_value=['Assets/Foo.cs', 'Assets/foo.cs', 'x/y.txt']):
            self.assertEqual(len(assets.case_conflicts(self.root)), 1)
        with mock.patch('tools.ci.assets.files', return_value=['Assets/Foo/a.cs', 'Assets/foo/b.cs']):
            self.assertEqual(len(assets.case_conflicts(self.root)), 1)
        with mock.patch('tools.ci.assets.files', return_value=['Assets/Foo.cs', 'Assets/Bar.cs']):
            self.assertEqual(assets.case_conflicts(self.root), [])

    def test_a21_read_only(self):
        self.asset('a.txt', G1)
        self.write('Assets/orphan.meta', 'x')

        def state():
            return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.rglob('*') if p.is_file()}
        before = state()
        self.assertTrue(assets.integrity(self.root))
        self.assertEqual(state(), before)


class RunsChecks(TreeCase):
    def test_a2_failing_and_empty_unittest(self):
        self.write('t_ok/test_a.py', 'import unittest\nclass T(unittest.TestCase):\n def test(self): pass\n')
        self.write('t_bad/test_a.py', 'import unittest\nclass T(unittest.TestCase):\n def test(self): self.fail()\n')
        self.write('t_none/readme.txt', '')
        self.assertEqual(runs.unittests(self.root, ('t_ok',)), [])
        self.assertEqual(len(runs.unittests(self.root, ('t_bad',))), 1)
        self.assertEqual(len(runs.unittests(self.root, ('t_none',))), 1)  # zero tests is not green
        self.assertEqual(len(runs.unittests(self.root, ('t_missing',))), 1)

    def test_a2_all_skipped_is_red(self):
        head = 'import unittest\nclass T(unittest.TestCase):\n'
        self.write('t_skip/test_a.py', head + ' @unittest.skip("x")\n def test(self): pass\n')
        self.write('t_part/test_a.py', head + ' @unittest.skip("x")\n def test_a(self): pass\n'
                                              ' def test_b(self): pass\n')
        self.write('t_skipfail/test_a.py', head + ' @unittest.skip("x")\n def test_a(self): pass\n'
                                                  ' def test_b(self): self.fail()\n')
        errs = runs.unittests(self.root, ('t_skip',))
        self.assertTrue(errs and 'skipped 1' in errs[0], errs)
        self.assertEqual(runs.unittests(self.root, ('t_part',)), [])  # some skipped, one ran: green
        self.assertEqual(len(runs.unittests(self.root, ('t_skipfail',))), 1)

    def test_a17_broken_guard_is_detected(self):
        self.write('tools/test_guard.py', "print('SHA256', 'a' * 64)\n")  # accepts everything
        self.assertTrue(runs.guard_smoke(self.root))


class UnityChecks(TreeCase):
    def run_unity(self, xml_attrs, exit_code=0):
        def fake(cmd, timeout=None):
            if xml_attrs is not None:
                out = cmd[cmd.index('-testResults') + 1]
                with open(out, 'w') as f:
                    f.write(f'<test-run {xml_attrs}/>')
            return mock.Mock(returncode=exit_code)
        env = {'UNITY_EDITOR': sys.executable, 'KIN_BATCH_PROJECT': str(self.root)}
        with mock.patch.dict(os.environ, env), mock.patch('tools.ci.unity.subprocess.run', fake), \
                contextlib.redirect_stdout(io.StringIO()):
            return unity.run(self.root)

    def test_a13_full_fails_honestly(self):
        with mock.patch.dict(os.environ, {'UNITY_EDITOR': str(self.root / 'nope.exe')}):
            self.assertTrue(unity.run(self.root))  # no editor
        self.assertTrue(self.run_unity(None))  # exit 0, no XML
        self.assertTrue(self.run_unity('total="0" passed="0" failed="0"'))
        self.assertTrue(self.run_unity('total="2" passed="1" failed="1"'))
        self.assertTrue(self.run_unity('total="1" passed="1" failed="0"', exit_code=3))
        self.assertTrue(self.run_unity('garbage'))

    def test_a13_all_ignored_is_red(self):
        errs = self.run_unity('total="3" passed="0" failed="0" skipped="3"')
        self.assertTrue(any('no passed tests' in e for e in errs), errs)
        self.assertTrue(self.run_unity('total="1" failed="0"'))  # passed attribute missing

    def test_a13_green_only_with_tests_and_no_failures(self):
        self.assertEqual(self.run_unity('total="1" passed="1" failed="0"'), [])


class SensitiveChanges(TreeCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in ('GITHUB_BASE_SHA', 'GITHUB_BASE_REF', 'GITHUB_ACTIONS'):
            os.environ.pop(k, None)
        self.repo({'Assets/Tests/EditMode/A.cs': 'class A {}\n', 'tools/benchmark/tests/test_x.py': 'x = 1\n',
                   'Assets/Acceptance/Rules.cs': 'int Limit = 5;\n', 'src/other.txt': 'o\n'})

    def cats(self):
        return sensitive.scan(self.root, 'HEAD')[1]

    def test_clean(self):
        self.assertEqual(self.cats(), {})

    def test_a8_deleted_protected_test(self):
        (self.root / 'Assets/Tests/EditMode/A.cs').unlink()
        self.assertEqual(self.cats()['Deleted tests'], ['Assets/Tests/EditMode/A.cs'])

    def test_changed_protected_test(self):
        self.write('tools/benchmark/tests/test_x.py', 'x = 2\n')
        self.assertIn('Protected tests changed', self.cats())

    def test_a9_acceptance_path_and_threshold(self):
        self.write('Assets/Acceptance/Rules.cs', 'int Limit = 5;\nfloat Threshold = 0.9f;\n')
        cats = self.cats()
        self.assertIn('Acceptance/regression/simulation/perf paths', cats)
        self.assertIn('Thresholds', cats)

    def test_a10_ignore_and_skip_added(self):
        self.write('Assets/Tests/EditMode/A.cs', 'class A {}\n[Ignore("x")]\n')
        self.write('tools/benchmark/tests/test_x.py', 'x = 1\n@unittest.skip("x")\n')
        self.write('tools/benchmark/tests/test_new.py', 'import unittest\n@unittest.skip("n")\n')  # untracked
        self.assertEqual(len(self.cats()['Ignore/Explicit/skip added']), 3)

    def test_machinery_and_test_asmdef(self):
        self.write('.github/workflows/ci.yml', 'on: push\n')
        self.write('Assets/Tests/EditMode/T.asmdef', '{}')
        cats = self.cats()
        self.assertIn('CI / check machinery', cats)
        self.assertIn('Test assemblies (asmdef)', cats)

    def test_no_base_is_reported_not_crashed(self):
        self.assertEqual(sensitive.scan(self.root, 'no-such-rev'), (None, {}))  # no origin/main, no default sha
        self.assertIn('skipped', sensitive.report(None, {})[1])

    def test_github_warning_annotation(self):
        os.environ['GITHUB_ACTIONS'] = 'true'
        self.write('Assets/Tests/EditMode/A.cs', 'changed\n')
        self.assertTrue(any(x.startswith('::warning::') for x in sensitive.report(*sensitive.scan(self.root, 'HEAD'))))


class RealRepo(unittest.TestCase):
    """The committed tree must pass the cheap checks (heavy ones run via check.py)."""

    def test_cheap_checks_green(self):
        for fn in (static.syntax, static.json_configs, static.asmdef, static.agents_hooks, static.doc_links,
                   static.accidental, static.workflows, static.stdlib_only, assets.integrity,
                   assets.case_conflicts, runs.context, runs.guard_smoke):
            with self.subTest(check=fn.__name__):
                self.assertEqual(fn(ROOT), [])

    def test_a14_ci_yml_contract(self):
        text = (ROOT / '.github/workflows/ci.yml').read_text(encoding='utf-8')
        for needle in ('workflow_dispatch', 'cancel-in-progress: true', 'contents: read', 'ubuntu-latest',
                       "python-version: '3.12'", 'fetch-depth: 0', 'persist-credentials: false', '--quick',
                       'actions/checkout@11d5960a326750d5838078e36cf38b85af677262',
                       'actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065'):
            self.assertIn(needle, text)
        for banned in ('continue-on-error', '|| true', 'pull_request_target', '--full', 'secrets.'):
            self.assertNotIn(banned, text)


class CheckExitCode(TreeCase):
    def main(self, checks):
        with mock.patch.object(check, 'QUICK', checks), contextlib.redirect_stdout(io.StringIO()) as out:
            return check.main(['--quick', '--root', str(self.root)]), out.getvalue()

    def test_broken_check_is_red_clean_is_green(self):
        checks = [('syntax', static.syntax)]
        self.write('ok.py', 'x = 1\n')
        code, out = self.main(checks)
        self.assertEqual(code, 0)
        self.assertIn('checks=1 failed=0', out)
        self.write('bad.py', 'def (:\n')
        code, out = self.main(checks)
        self.assertEqual(code, 1)
        self.assertIn('FAIL syntax', out)

    def test_crashing_or_empty_check_is_red(self):
        def boom(_):
            raise RuntimeError('x')
        self.assertEqual(self.main([('boom', boom)])[0], 1)
        self.assertEqual(self.main([])[0], 1)  # zero checks never counts as green


if __name__ == '__main__':
    unittest.main()
