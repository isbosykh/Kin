import os
from pathlib import Path
import subprocess
import sys
import unittest


class ContextEncodingTests(unittest.TestCase):
    def test_redirected_utf8(self):
        for topic, ok in [('bootstrap', True), ('ошибка', False)]:
            with self.subTest(topic=topic):
                result = subprocess.run(
                    [sys.executable, '-B', 'tools/context.py', topic],
                    cwd=Path(__file__).resolve().parents[3],
                    env=dict(os.environ, PYTHONUTF8='0', PYTHONIOENCODING='cp1252'),
                    capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0 if ok else 2)
                if ok:
                    self.assertRegex(result.stdout.decode('utf-8'), '[А-Яа-я]')
                else:
                    self.assertIn(topic, result.stderr.decode('utf-8'))


if __name__ == '__main__':
    unittest.main()
