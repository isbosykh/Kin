"""
M0.0.1 Agent Benchmark — acceptance criteria A1…A12 (prep mode).

Стенд продукта ещё не готов. При отсутствии модуля тест = blocked/skip,
не Red. freeze test_guard — после появления этого набора (см. отчёт QA).

A1  запись события sessionStart → строка sessions
A2  отсутствующие поля → NULL (не падение)
A3  параллельная запись двух subagent → 2 строки, без deadlock
A4  некорректный JSON → fail-open exit 0
A5  повторный import Usage CSV → без двойного подсчёта (UNIQUE hash)
A6  SQLite недоступна → hook exit 0; doctor/CLI сигналит проблему
A7  CLI: sessions|agents|models|context|report --last|doctor → exit 0
A8  нет sensitive data: content/edits/full command не в DB
A9  tokens/cost только из Usage CSV; hook-событие не пишет tokens
A10 KIN_BENCHMARK_OFF=1 → ноль записей
A11 анти-рекурсия KIN_BENCHMARK_COLLECTING=1 → skip записи
A12 redact: path/size (или hash), без content
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _support import (
    BENCHMARK_ROOT,
    FIXTURES,
    HOOKS_COLLECT,
    REPO_ROOT,
    block_if_missing,
    block_if_path_missing,
    read_fixture,
    read_fixture_text,
    temp_db_path,
)

PYTHON = Path(r"C:\Users\isbosykh\AppData\Local\Programs\Python\Python312\python.exe")
CLI = BENCHMARK_ROOT / "cli.py"


def _run_cli(*args: str, env: dict | None = None, timeout: float = 30.0):
    block_if_path_missing(CLI, "cli.py")
    cmd_env = os.environ.copy()
    if env:
        cmd_env.update(env)
    return subprocess.run(
        [str(PYTHON), str(CLI), *args],
        cwd=str(REPO_ROOT),
        env=cmd_env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _ingest_json(payload: bytes | str, db_path: Path, env: dict | None = None):
    """Prefer collector API; fall back to hook collect.py stdin."""
    text = payload.decode("utf-8") if isinstance(payload, (bytes, bytearray)) else payload
    collector = None
    for name in ("tools.benchmark.collector", "collector"):
        try:
            collector = block_if_missing(name)
            break
        except unittest.SkipTest:
            continue

    saved = {}
    if env:
        for key, value in env.items():
            saved[key] = os.environ.get(key)
            os.environ[key] = value
    try:
        if collector is not None and hasattr(collector, "ingest"):
            return collector.ingest(text, db_path=str(db_path))
        if collector is not None and hasattr(collector, "collect"):
            data = json.loads(text) if text.strip().startswith("{") else text
            return collector.collect(data, db_path=str(db_path))

        block_if_path_missing(HOOKS_COLLECT, "hooks/collect.py")
        cmd_env = os.environ.copy()
        cmd_env["KIN_BENCHMARK_DB"] = str(db_path)
        if env:
            cmd_env.update(env)
        return subprocess.run(
            [str(PYTHON), str(HOOKS_COLLECT)],
            input=text,
            cwd=str(REPO_ROOT),
            env=cmd_env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    finally:
        for key, old in saved.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old



def _open_db(db_path: Path) -> sqlite3.Connection:
    if not db_path.exists():
        raise AssertionError(f"expected DB at {db_path}")
    return sqlite3.connect(str(db_path))


class A1EventWrite(unittest.TestCase):
    """A1: вход JSON sessionStart; действие ingest; ожидание: строка в sessions."""

    def test_session_start_writes_row(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        _ingest_json(read_fixture("hook_session_start.json"), db)
        con = _open_db(db)
        try:
            rows = con.execute(
                "SELECT session_id, conversation_id, model FROM sessions WHERE session_id=?",
                ("sess-a1-001",),
            ).fetchall()
        finally:
            con.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "sess-a1-001")


class A2MissingFieldsNull(unittest.TestCase):
    """A2: sparse sessionStart; отсутствующие поля → NULL, не exception."""

    def test_sparse_fields_are_null(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        _ingest_json(read_fixture("hook_session_sparse.json"), db)
        con = _open_db(db)
        try:
            row = con.execute(
                "SELECT session_id, conversation_id, model, model_id FROM sessions WHERE session_id=?",
                ("sess-a2-sparse",),
            ).fetchone()
        finally:
            con.close()
        self.assertIsNotNone(row)
        self.assertEqual(row[0], "sess-a2-sparse")
        self.assertIsNone(row[1])
        self.assertIsNone(row[2])
        self.assertIsNone(row[3])


class A3ParallelWrites(unittest.TestCase):
    """A3: два параллельных subagentStart → две строки, без ошибки."""

    def test_parallel_subagent_inserts(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        payloads = [
            read_fixture("hook_subagent_start_a.json"),
            read_fixture("hook_subagent_start_b.json"),
        ]

        def one(payload: bytes):
            return _ingest_json(payload, db)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(one, payloads))

        con = _open_db(db)
        try:
            ids = sorted(
                r[0]
                for r in con.execute(
                    "SELECT subagent_id FROM subagents WHERE conversation_id=?",
                    ("conv-a3-001",),
                )
            )
        finally:
            con.close()
        self.assertEqual(ids, ["sub-a", "sub-b"])


class A4InvalidJsonFailOpen(unittest.TestCase):
    """A4: битый JSON → exit 0 (fail-open), процесс не падает."""

    def test_invalid_json_exit_zero(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        block_if_path_missing(HOOKS_COLLECT, "hooks/collect.py")
        proc = subprocess.run(
            [str(PYTHON), str(HOOKS_COLLECT)],
            input=read_fixture_text("hook_invalid.json"),
            cwd=str(REPO_ROOT),
            env={**os.environ, "KIN_BENCHMARK_DB": str(db)},
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)


class A5NoDoubleCountImport(unittest.TestCase):
    """A5: повторный import того же CSV → без дублей usage."""

    def test_usage_csv_import_idempotent(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        try:
            mod = block_if_missing("tools.benchmark.import_usage_csv")
        except unittest.SkipTest:
            mod = block_if_missing("import_usage_csv")
        importer = getattr(mod, "import_csv", None) or getattr(mod, "import_usage_csv", None)
        if importer is None:
            raise unittest.SkipTest("blocked: import_usage_csv API not found")
        csv_path = FIXTURES / "usage_sample.csv"
        importer(str(csv_path), db_path=str(db))
        importer(str(csv_path), db_path=str(db))
        con = _open_db(db)
        try:
            n = con.execute("SELECT COUNT(*) FROM usage_csv").fetchone()[0]
        finally:
            con.close()
        self.assertEqual(n, 2, "повторный import не должен дублировать строки")


class A6SqliteUnavailable(unittest.TestCase):
    """A6: недоступная SQLite → hook exit 0; doctor сообщает проблему."""

    def test_hook_fail_open_when_db_unusable(self):
        block_if_path_missing(HOOKS_COLLECT, "hooks/collect.py")
        with tempfile.TemporaryDirectory() as tmp:
            # Point DB at a directory path so sqlite open fails.
            bad_db = Path(tmp) / "not_a_file_dir"
            bad_db.mkdir()
            proc = subprocess.run(
                [str(PYTHON), str(HOOKS_COLLECT)],
                input=read_fixture_text("hook_session_start.json"),
                cwd=str(REPO_ROOT),
                env={**os.environ, "KIN_BENCHMARK_DB": str(bad_db)},
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr)

    def test_doctor_reports_db_problem(self):
        block_if_path_missing(CLI, "cli.py")
        with tempfile.TemporaryDirectory() as tmp:
            bad_db = Path(tmp) / "missing_parent" / "x.sqlite3"
            proc = _run_cli("doctor", env={"KIN_BENCHMARK_DB": str(bad_db)})
            self.assertEqual(proc.returncode, 0)
            combined = (proc.stdout + proc.stderr).lower()
            self.assertTrue(
                any(k in combined for k in ("fail", "error", "unwritable", "db", "sqlite")),
                msg=combined,
            )


class A7CliCommands(unittest.TestCase):
    """A7: обязательный CLI-интерфейс задачи."""

    def test_cli_subcommands_exit_zero(self):
        block_if_path_missing(CLI, "cli.py")
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        # Ensure schema exists if init helper is available.
        try:
            dbmod = block_if_missing("tools.benchmark.db")
            if hasattr(dbmod, "init_db"):
                dbmod.init_db(str(db))
        except unittest.SkipTest:
            pass
        env = {"KIN_BENCHMARK_DB": str(db)}
        for args in (
            ("sessions",),
            ("agents",),
            ("models",),
            ("context",),
            ("report", "--last"),
            ("doctor",),
        ):
            with self.subTest(args=args):
                proc = _run_cli(*args, env=env)
                self.assertEqual(proc.returncode, 0, msg=f"{args}: {proc.stderr}")


class A8NoSensitiveData(unittest.TestCase):
    """A8: content / edits / полный command не попадают в DB."""

    def test_file_and_shell_events_redacted(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        for name in (
            "hook_before_read_file.json",
            "hook_after_file_edit.json",
            "hook_shell.json",
        ):
            _ingest_json(read_fixture(name), db)
        raw = db.read_bytes()
        for secret in (
            b"PASSWORD=hunter2",
            b"sk-live-secret-value",
            b"TOKEN=super-secret-new",
            b"SECRET_SHELL_PAYLOAD",
            b"~/.ssh/id_rsa",
        ):
            self.assertNotIn(secret, raw, msg=f"sensitive leaked: {secret!r}")


class A9TokensOnlyFromUsageCsv(unittest.TestCase):
    """A9: hook session не пишет tokens; CSV import пишет cost/tokens."""

    def test_hook_event_has_no_token_columns_filled(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        _ingest_json(read_fixture("hook_session_start.json"), db)
        con = _open_db(db)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "usage_csv" in tables:
                n = con.execute("SELECT COUNT(*) FROM usage_csv").fetchone()[0]
                self.assertEqual(n, 0)
            # sessions must not invent token totals from hooks
            cols = [r[1] for r in con.execute("PRAGMA table_info(sessions)")]
            for banned in ("total_tokens", "input_tokens", "output_tokens", "cost"):
                if banned in cols:
                    val = con.execute(f"SELECT {banned} FROM sessions WHERE session_id=?", ("sess-a1-001",)).fetchone()
                    self.assertTrue(val is None or val[0] in (None, 0), msg=banned)
        finally:
            con.close()


class A10KillSwitchOff(unittest.TestCase):
    """A10: KIN_BENCHMARK_OFF=1 → ноль записей."""

    def test_env_off_writes_nothing(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        # Create empty file so absence is distinguishable after no-op.
        db.write_bytes(b"")
        try:
            _ingest_json(
                read_fixture("hook_session_start.json"),
                db,
                env={"KIN_BENCHMARK_OFF": "1"},
            )
        except unittest.SkipTest:
            raise
        except Exception:
            # fail-open may swallow; DB must stay without sessions schema rows
            pass
        if db.stat().st_size == 0:
            return
        con = sqlite3.connect(str(db))
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "sessions" in tables:
                n = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
                self.assertEqual(n, 0)
        finally:
            con.close()


class A11AntiRecursion(unittest.TestCase):
    """A11: KIN_BENCHMARK_COLLECTING=1 → skip записи."""

    def test_collecting_flag_skips_write(self):
        db = temp_db_path()
        self.addCleanup(lambda: db.unlink(missing_ok=True))
        db.write_bytes(b"")
        try:
            _ingest_json(
                read_fixture("hook_session_start.json"),
                db,
                env={"KIN_BENCHMARK_COLLECTING": "1"},
            )
        except unittest.SkipTest:
            raise
        except Exception:
            pass
        if db.stat().st_size == 0:
            return
        con = sqlite3.connect(str(db))
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "sessions" in tables:
                n = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
                self.assertEqual(n, 0)
        finally:
            con.close()


class A12RedactPathSizeOnly(unittest.TestCase):
    """A12: redact API хранит path/size (или hash), не content."""

    def test_redact_drops_content(self):
        try:
            mod = block_if_missing("tools.benchmark.redact")
        except unittest.SkipTest:
            mod = block_if_missing("redact")
        fn = getattr(mod, "redact_file_event", None) or getattr(mod, "redact", None)
        if fn is None:
            raise unittest.SkipTest("blocked: redact API not found")
        out = fn(
            {
                "file_path": "C:/Users/isbosykh/Kin/SecretNotes.txt",
                "content": "PASSWORD=hunter2",
                "byte_size": 17,
            }
        )
        blob = json.dumps(out) if not isinstance(out, str) else out
        self.assertNotIn("PASSWORD=hunter2", blob)
        self.assertTrue(
            ("SecretNotes.txt" in blob)
            or ("path_hash" in blob)
            or ("file_path" in blob and "hunter2" not in blob)
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
