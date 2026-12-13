"""Context recommendations from compact/file/tool/shell metrics. No auto-optimize."""
from __future__ import annotations

import sqlite3
from typing import Any

LARGE_FILE_BYTES = 200_000
REPEAT_READ_MIN = 3
DOCS_MULTI_CONV_MIN = 2
HEAVY_COMMAND_LEN = 500
TOOL_FAIL_REPEAT_MIN = 3
COMPACT_FREQUENT_MIN = 5


def analyze(con: sqlite3.Connection) -> dict[str, Any]:
    """Return metrics (NULL when missing) and recommendation strings only."""
    out: dict[str, Any] = {
        "compact_count": None,
        "avg_context_usage_percent": None,
        "file_read_count": None,
        "file_edit_count": None,
        "repeat_read_paths": None,
        "docs_multi_conversation": None,
        "large_file_reads": None,
        "unity_noise_paths": None,
        "heavy_shell_commands": None,
        "repeated_tool_failures": None,
        "recommendations": [],
    }
    try:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    except sqlite3.Error:
        out["recommendations"].append("DB unreadable; cannot analyze context.")
        return out

    recs = out["recommendations"]

    if "compact_events" in tables:
        row = con.execute(
            "SELECT COUNT(*), AVG(context_usage_percent) FROM compact_events"
        ).fetchone()
        out["compact_count"] = row[0]
        out["avg_context_usage_percent"] = row[1]
        if row[0] and row[1] is not None and row[1] >= 80:
            recs.append(
                "High average context usage before compact; consider smaller prompts or tighter doc scope."
            )
        if row[0] is not None and row[0] >= COMPACT_FREQUENT_MIN:
            recs.append(
                f"Frequent compact_events ({row[0]}); context may be overloaded — trim repeated reads and large docs."
            )
        elif row[0] == 0:
            # leave metrics as 0 / NULL avg; soft note only if nothing else later
            pass

    if "file_events" in tables:
        reads = con.execute(
            "SELECT COUNT(*) FROM file_events WHERE phase='read'"
        ).fetchone()[0]
        edits = con.execute(
            "SELECT COUNT(*) FROM file_events WHERE phase='edit'"
        ).fetchone()[0]
        out["file_read_count"] = reads
        out["file_edit_count"] = edits

        repeats = con.execute(
            """
            SELECT file_path, COUNT(*) AS n
            FROM file_events
            WHERE phase='read' AND file_path IS NOT NULL
            GROUP BY file_path
            HAVING n >= ?
            ORDER BY n DESC
            """,
            (REPEAT_READ_MIN,),
        ).fetchall()
        out["repeat_read_paths"] = len(repeats) if reads else None
        if repeats:
            top = repeats[0]
            recs.append(
                f"Repeated reads of the same path (e.g. {top[0]} ×{top[1]}); cache or narrow scope."
            )

        docs_multi = con.execute(
            """
            SELECT file_path, COUNT(DISTINCT conversation_id) AS c
            FROM file_events
            WHERE phase='read'
              AND file_path IS NOT NULL
              AND (file_path LIKE '%/docs/%' OR file_path LIKE '%\\docs\\%')
              AND conversation_id IS NOT NULL
            GROUP BY file_path
            HAVING c >= ?
            """,
            (DOCS_MULTI_CONV_MIN,),
        ).fetchall()
        out["docs_multi_conversation"] = len(docs_multi) if reads else None
        if docs_multi:
            recs.append(
                "docs/ paths read across multiple conversation_id; consider a shared index or smaller doc slices."
            )

        large = con.execute(
            """
            SELECT COUNT(*) FROM file_events
            WHERE byte_size IS NOT NULL AND byte_size >= ?
            """,
            (LARGE_FILE_BYTES,),
        ).fetchone()[0]
        out["large_file_reads"] = large if reads or edits else None
        if large:
            recs.append(
                f"Large files recorded (byte_size >= {LARGE_FILE_BYTES}); prefer excerpts over full reads."
            )

        unity = con.execute(
            """
            SELECT COUNT(*) FROM file_events
            WHERE file_path IS NOT NULL AND (
              file_path LIKE '%/Library/%' OR file_path LIKE '%\\Library\\%'
              OR file_path LIKE '%/Temp/%' OR file_path LIKE '%\\Temp\\%'
              OR file_path LIKE '%/Logs/%' OR file_path LIKE '%\\Logs\\%'
              OR file_path LIKE '%/Obj/%' OR file_path LIKE '%\\Obj\\%'
              OR file_path LIKE '%/Build/%' OR file_path LIKE '%\\Build\\%'
            )
            """
        ).fetchone()[0]
        out["unity_noise_paths"] = unity if (reads or edits) else None
        if unity:
            recs.append(
                "Unity generated paths (Library/Temp/Logs/Obj/Build) appear in file events; exclude them from agent context."
            )

    if "shell_events" in tables:
        n_shell = con.execute("SELECT COUNT(*) FROM shell_events").fetchone()[0]
        heavy = con.execute(
            """
            SELECT COUNT(*) FROM shell_events
            WHERE command_len IS NOT NULL AND command_len >= ?
            """,
            (HEAVY_COMMAND_LEN,),
        ).fetchone()[0]
        out["heavy_shell_commands"] = heavy if n_shell else None
        if heavy:
            recs.append(
                f"Shell events with large command_len (>= {HEAVY_COMMAND_LEN}); treat as heavy commands (output not stored)."
            )

    if "tool_events" in tables:
        n_tools = con.execute("SELECT COUNT(*) FROM tool_events").fetchone()[0]
        fails = con.execute(
            """
            SELECT tool_name, COUNT(*) AS n
            FROM tool_events
            WHERE phase='fail' AND tool_name IS NOT NULL
            GROUP BY tool_name
            HAVING n >= ?
            ORDER BY n DESC
            """,
            (TOOL_FAIL_REPEAT_MIN,),
        ).fetchall()
        out["repeated_tool_failures"] = len(fails) if n_tools else None
        if fails:
            name, n = fails[0]
            recs.append(
                f"Repeated tool failures (e.g. {name} ×{n}); fix root cause before retry loops."
            )

    if not recs:
        recs.append("Insufficient data for strong recommendations.")
    return out
