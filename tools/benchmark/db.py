"""SQLite helpers: init, WAL, short busy timeout."""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
_init_lock = threading.Lock()


def connect(db_path: str | Path) -> sqlite3.Connection:
    path = Path(db_path)
    parent = path.parent
    if parent and not parent.exists():
        raise OSError(f"DB parent missing: {parent}")
    con = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=30000")
    return con


def _migrate_subagents(con: sqlite3.Connection) -> None:
    """Drop legacy subagents.task text column (local DBs may be recreated)."""
    rows = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='subagents'"
    ).fetchone()
    if not rows:
        return
    cols = {r[1] for r in con.execute("PRAGMA table_info(subagents)")}
    if "task" in cols or "task_hash" not in cols:
        con.execute("DROP TABLE IF EXISTS subagents")


def init_db(db_path: str | Path) -> Path:
    """Create/migrate schema and close. Returns path (no open handle left)."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _init_lock:
        con = connect(path)
        try:
            _migrate_subagents(con)
            sql = SCHEMA_PATH.read_text(encoding="utf-8")
            con.executescript(sql)
            con.execute(
                "INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)",
                ("schema_version", "2"),
            )
            con.commit()
        finally:
            con.close()
    return path


def open_db(db_path: str | Path) -> sqlite3.Connection:
    """Ensure schema, then return an open connection (caller must close)."""
    path = init_db(db_path)
    return connect(path)
