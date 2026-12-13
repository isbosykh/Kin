import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools.benchmark import config, doctor  # noqa: E402


class PythonResolveTests(unittest.TestCase):
    def test_default_is_sys_executable(self):
        with mock.patch.object(config, "load_config", return_value={"enabled": True}):
            self.assertEqual(config.resolve_python(), Path(sys.executable))

    def test_missing_python_path_falls_back(self):
        with mock.patch.object(config, "load_config", return_value={"python_path": "nope/python"}):
            self.assertEqual(config.resolve_python(), Path(sys.executable))

    def test_doctor_no_python_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "b.sqlite3"
            with mock.patch.dict(os.environ, {"KIN_BENCHMARK_DB": str(db)}):
                with mock.patch.object(config, "load_config", return_value={"enabled": True}):
                    _, lines = doctor.run_doctor()
            self.assertFalse([l for l in lines if l.startswith("FAIL python_path")], lines)


if __name__ == "__main__":
    unittest.main()
