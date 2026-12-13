"""M0.0.1 portability: executable configs must not hardcode machine absolute paths (B5, B1)."""
import re
import unittest

from helpers import ROOT

# Files that run (or configure running) Python. Fixtures under tools/benchmark/tests/fixtures are not listed.
EXECUTABLE = (
    'tools/benchmark/config.json',
    'tools/benchmark/config.py',
    'tools/benchmark/doctor.py',
    '.cursor/hooks/collect.cmd',
    '.cursor/hooks.json',
    'tools/benchmark/tests/test_criteria_a.py',
)
DRIVE_PATH = re.compile(r'(?<![A-Za-z0-9])[A-Za-z]:[\\/]')
# A8 uses a sample path as redact input, not a launch path.
REDACT_SAMPLE = '"file_path"'


class Portable(unittest.TestCase):

    def test_b5_no_machine_absolute_path(self):
        hits = []
        for rel in EXECUTABLE:
            lines = (ROOT / rel).read_text(encoding='utf-8-sig').splitlines()
            for n, line in enumerate(lines, 1):
                if REDACT_SAMPLE in line:
                    continue
                if DRIVE_PATH.search(line):
                    hits.append(f'{rel}:{n}: {line.strip()}')
        self.assertEqual([], hits, 'machine absolute path in executable file')

    def test_b1_benchmark_tests_spawn_sys_executable(self):
        text = (ROOT / 'tools/benchmark/tests/test_criteria_a.py').read_text(encoding='utf-8')
        self.assertIsNotNone(re.search(r'^PYTHON\s*=\s*.*sys\.executable', text, re.M),
                             'PYTHON in test_criteria_a.py must use sys.executable')


if __name__ == '__main__':
    unittest.main()
