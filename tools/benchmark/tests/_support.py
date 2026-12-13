"""Helpers for prep-mode tests: blocked skip when product interface is absent."""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
BENCHMARK_ROOT = REPO_ROOT / "tools" / "benchmark"
HOOKS_COLLECT = REPO_ROOT / ".cursor" / "hooks" / "collect.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BENCHMARK_ROOT) not in sys.path:
    sys.path.insert(0, str(BENCHMARK_ROOT))


def block_if_missing(module_name: str, attr: str | None = None):
    """Skip as blocked when the product module/API is not implemented yet."""
    try:
        mod = importlib.import_module(module_name)
    except ImportError as exc:
        raise unittest.SkipTest(f"blocked: missing module {module_name}: {exc}") from exc
    if attr is not None and not hasattr(mod, attr):
        raise unittest.SkipTest(f"blocked: {module_name}.{attr} not found")
    return mod


def block_if_path_missing(path: Path, label: str):
    if not path.exists():
        raise unittest.SkipTest(f"blocked: missing {label}: {path.as_posix()}")


def temp_db_path() -> Path:
    fd, name = tempfile.mkstemp(prefix="kin_bench_", suffix=".sqlite3")
    os.close(fd)
    path = Path(name)
    path.unlink(missing_ok=True)
    return path


def read_fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def read_fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")
